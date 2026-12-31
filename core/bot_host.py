#!/usr/bin/env python3
"""bot-host: which host (laptop | phone) runs the chat bots, and moving them between the two.

  bot-host status            lease (read fresh from Chat), local cache, each service's active/idle marker
  bot-host take [reason]     make THIS host active (asks the other host to hand over properly first)
  bot-host release [reason]  hand over to the other host (cursors copied, then the lease is moved)
  bot-host daemon            heartbeat loop (systemd bot-host.service on the laptop, dashboard on the phone)
  bot-host shutdown [--force] laptop ExecStop: release to the phone if active and the machine is going down
  bot-host poke              read the lease once and refresh the local cache
  bot-host push              copy this host's cursors to the other host now (active host only)
  bot-host init              create the lease message (once)
  bot-host sync [all|live|small|handover]   one order/transcript sync cycle now (the phone drives; the laptop asks it)
  bot-host sync-serve        answer one sync request (stdin -> stdout, gzip); run by the other host over ssh
  bot-host sync-fetch ORDER-x [...]   fetch just these orders (files + transcript) from the other host

Lease = one Chat message in the owner's notes space, edited every heartbeat_s by the active host:
"🤖 ACTIVE=<host> ts=<utc> seq=<n>". Phone takes over when the laptop has been silent failover_s
(600). No automatic failback: the laptop only takes over on /active laptop (Telegram) or bot-host take.
"""
import datetime as dt
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))  # core/ (also when run via ../bot-host.py)
import lease  # noqa: E402
from lease import HOST, OTHER, DIR  # noqa: E402



class _RemoteDir(dict):
    """host -> the repo dir on that host as its ssh shell sees it (lease.peer(host)["dir"], config/bot-host.json)."""

    def __getitem__(self, host):
        return lease.peer(host)["dir"]


REMOTE_DIR = _RemoteDir()
# lease-gated services (scheduler = scheduled orders, core/schedules.py)
SERVICES = ["telegram-bridge", "gchat-bridge", "chat-orders", "alert-watcher",
            "scheduler", "teams-requests", "teams-keeper"]
# cursor/state files copied old host -> new host at every handoff (and every 5 min to the standby host)
STATE_FILES = ["state.json", "gchat-state.json", "chat-orders-state.json", "run/schedules-state.json",
               "run/teams-mediator.json", "run/teams-needs.json",
               "run/lessons.json", "run/schedules-once.json", "run/pins.json"]
# owner switches (dashboard "replies off" etc.): synced BOTH ways by newest mtime, whichever host is active,
# so a switch flipped on the phone reaches the laptop and is never overwritten by the cursor push (2026-12-02)
SETTINGS_FILES = ["chat-orders-replies.json", "chat-orders-paused.json", "chat-orders-perms.json"]
LEASE_RX = re.compile(r"ACTIVE=(\w+)\s+ts=(\S+)\s+seq=(\d+)")


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def tg(text):
    try:
        import bridge
        bridge.send(bridge.load(bridge.CONFIG, {}), text)
        log("telegram sent:", text[:100])
    except BaseException as e:
        log("telegram failed:", repr(e))


def now_iso():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


# ---------- lease message ----------

def msg_name():
    name = lease.conf().get("message")
    if not name:
        raise SystemExit("no lease message yet: run bot-host init")
    return name


def read_lease():
    import gchat
    m = gchat.api("GET", msg_name())
    found = LEASE_RX.search(m.get("text") or "")
    if not found:
        raise RuntimeError("lease message unreadable: " + (m.get("text") or "")[:80])
    updated = parse_ts(m.get("lastUpdateTime") or m["createTime"])  # server clock, not ours
    return {"active": found.group(1), "ts": found.group(2), "seq": int(found.group(3)),
            "age": time.time() - updated}


def write_lease(active, seq):
    import gchat
    text = f"{lease.MARK} ACTIVE={active} ts={now_iso()} seq={seq}"
    gchat.api("PATCH", msg_name(), {"text": text}, params={"updateMask": "text"})
    return text


def set_cache(**kw):
    c = lease.cache()
    c.update(kw)
    lease.save(lease.CACHE, c)
    return c


# ---------- remote host ----------

def ssh_cmd(host):
    """ssh argv prefix to the other host (config/bot-host.json "peers", see lease.peer)."""
    return lease.peer(host)["argv"]


def remote(host, args, timeout=60):
    """Run bot-host on the other host. Args are url-quoted words, so no shell quoting survives proot."""
    words = " ".join(urllib.parse.quote(a, safe="") for a in args)
    cmd = lease.peer_run(host, "python3 {root}/bot-host.py --q " + words)
    try:
        r = subprocess.run(ssh_cmd(host) + [cmd], capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        return 255, "ssh timed out"


def staged_state(to):
    """Copy of this host's cursor files as the other host must see them."""
    d = tempfile.mkdtemp(prefix="bot-host-")
    for rel in STATE_FILES:
        src = os.path.join(DIR, rel)
        if not os.path.exists(src):
            continue
        os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
        data = lease.load(src, None)
        if data is None:
            continue
        if rel == "chat-orders-state.json":
            # tmux workers live on THIS host: on the other host a follow-up must start a fresh worker
            # that reads the thread history (chat-orders.py resolves "foreign:<host>:<session>").
            th = {}
            for k, v in (data.get("threads") or {}).items():
                if isinstance(v, str) and v.startswith(f"foreign:{to}:"):
                    v = v.split(":", 2)[2]  # it is the other host's own worker again
                elif isinstance(v, str) and not v.startswith("foreign:"):
                    v = f"foreign:{HOST}:{v}"
                th[k] = v
            data["threads"] = th
        lease.save(os.path.join(d, rel), data)
    a = lease.load(os.path.join(DIR, "alerts", f"state-{HOST}.json"), None)
    if a is not None:  # alert-watcher keeps one state file per host name
        os.makedirs(os.path.join(d, "alerts"), exist_ok=True)
        lease.save(os.path.join(d, "alerts", f"state-{to}.json"), a)
    cp = os.path.join(DIR, f"chat-posted-{HOST}.jsonl")  # our Chat posts (dashboard labels bot vs owner by id)
    if os.path.exists(cp):
        import shutil
        shutil.copy(cp, os.path.join(d, os.path.basename(cp)))
    return d


def push_state(to, timeout=90):
    d = staged_state(to)
    try:
        tar = subprocess.run(["tar", "czf", "-", "-C", d, "."], capture_output=True, timeout=30).stdout
        if to == "phone":
            # uploads laptop -> phone stall over the tailnet path (2026-12-02); the phone pulls instead
            out = os.path.join(lease.RUN, "push-phone.tgz")
            os.makedirs(lease.RUN, exist_ok=True)
            with open(out, "wb") as f:
                f.write(tar)
            os.chmod(out, 0o600)
            rc, msg = remote("phone", ["pull", out], timeout=timeout)
            if rc:
                log("push to phone failed:", msg[-200:])
            return rc == 0
        r = subprocess.run(ssh_cmd(to) + [f"tar xzf - -C {REMOTE_DIR[to]}"], input=tar, capture_output=True,
                           timeout=timeout)
        ok = r.returncode == 0
        if not ok:
            log("push to", to, "failed:", r.stderr.decode()[-200:])
        return ok
    except subprocess.TimeoutExpired:
        log("push to", to, "timed out")
        return False
    finally:
        subprocess.run(["rm", "-rf", d])


def wait_idle(timeout):
    """Wait until every running service on this host has gone standby (its marker says idle)."""
    end = time.time() + timeout
    while time.time() < end:
        busy = []
        for s in SERVICES:
            try:
                what, t, pid = open(os.path.join(lease.RUN, s + ".state")).read().split()
            except (OSError, ValueError):
                continue
            alive = os.path.exists(f"/proc/{pid}")
            if alive and what == "active":
                busy.append(s)
        if not busy:
            return []
        time.sleep(2)
    return busy


# ---------- commands ----------

MANUAL_DAY = os.path.join(DIR, "bot-host-manual-day")  # local date of a manual laptop->phone handover


def local_day():
    """YYYY-MM-DD in the owner's timezone (config/owner.json)."""
    import config
    return config.local_day()


def cmd_release(reason, idle_timeout=120, force=False):
    to = OTHER
    if HOST == "laptop" and "shutting down" not in reason:
        # a manual handover to the phone (laptop CLI, dashboard, or the phone's /active phone): the weekday
        # auto-take must not grab it back the same day (2026-12-04: it did, 6 s after a release)
        try:
            with open(MANUAL_DAY, "w") as f:
                f.write(local_day() + "\n")
        except OSError:
            pass
    with lease.locked():
        cur = read_lease()
        if cur["active"] != HOST and not force:
            print(f"{HOST} is not active ({cur['active']} is); nothing to release")
            return 1
        set_cache(active=to, releasing_until=time.time() + 600)  # local services idle from now on
    busy = wait_idle(idle_timeout)
    if busy:
        log("still busy after", idle_timeout, "s:", busy, "(copying anyway; the duplicate guard covers it)")
    if "shutting down" not in reason or HOST == "phone":  # 2026-12-07: live workers' missing bytes go first
        try:
            import order_sync
            order_sync.handover(log=log, remote=remote)
        except Exception as e:
            log("handover sync skipped:", e)
    pushed = push_state(to)
    with lease.locked():
        cur = read_lease()
        write_lease(to, cur["seq"] + 1)
        set_cache(active=to, seq=cur["seq"] + 1, confirmed=time.time(), releasing_until=0)
    phone_services()  # phone released: idle services get their .off flags now, busy ones at the next tick
    rc, out = remote(to, ["poke"], timeout=60)  # so the new host starts within seconds, not a minute
    note = "cursors copied" if pushed else f"cursors NOT copied ({to} unreachable), it resumes from its last copy"
    tg(f"[HANDOFF] {to} is now active ({reason}; {note})")
    print(f"released to {to}: {note}; poke rc={rc}")
    return 0


BUSY_PROCS = ("terraform", "terragrunt", "tofu")


def busy_work(window_s=600):
    """Work on THIS host that must not be cut off or duplicated by a handoff (2026-12-02, owner: "what if the phone
    is in the middle of applying terraform"): running terraform/terragrunt, or a Claude worker session (ORDER-*)
    with tmux activity in the last window_s. Returns a short list of what is busy."""
    out = []
    try:
        r = subprocess.run(["ps", "-eo", "comm="], capture_output=True, text=True, timeout=10)
        procs = {p.strip() for p in r.stdout.split()}
        out += [p for p in BUSY_PROCS if p in procs]
    except Exception:
        pass
    try:
        r = subprocess.run(["tmux", "ls", "-F", "#{session_name} #{session_activity}"], capture_output=True,
                           text=True, timeout=10)
        for line in r.stdout.splitlines():
            name, _, act = line.partition(" ")
            if name.startswith("ORDER-") and act.isdigit() and time.time() - int(act) < window_s:
                out.append(name)
    except Exception:
        pass
    return out


def cmd_take(reason):
    cur = read_lease()
    if cur["active"] == HOST:
        set_cache(active=HOST, seq=cur["seq"], confirmed=time.time())
        print(f"{HOST} is already active")
        return 0
    rc, out = remote(OTHER, ["release", reason], timeout=240)
    log("remote release rc", rc, out[-300:])
    if rc == 0:
        cmd_poke()
        return 0
    with lease.locked():
        cur = read_lease()
        write_lease(HOST, cur["seq"] + 1)
        set_cache(active=HOST, seq=cur["seq"] + 1, confirmed=time.time(), releasing_until=0)
    phone_services()
    tg(f"[HANDOFF] {HOST} is now active ({reason}; {OTHER} not reachable, resuming from the last copied cursors)")
    print(f"took over; {OTHER} unreachable (rc {rc})")
    return 0


def cmd_poke():
    with lease.locked():
        cur = read_lease()
        c = lease.cache()
        if c.get("releasing_until", 0) > time.time():
            return 0
        if cur["active"] == HOST:
            set_cache(active=HOST, seq=cur["seq"], confirmed=time.time() - cur["age"])
        else:
            set_cache(active=cur["active"], seq=cur["seq"], confirmed=time.time())
    print("lease:", cur["active"], "seq", cur["seq"], f"age {cur['age']:.0f}s")
    return 0


def cmd_status():
    c = lease.conf()
    try:
        cur = read_lease()
        print(f"lease: ACTIVE={cur['active']} seq={cur['seq']} last beat {cur['age']:.0f}s ago "
              f"(failover after {c['failover_s']}s)")
    except Exception as e:
        print("lease: unreadable:", e)
    k = lease.cache()
    print(f"this host: {HOST}; cache says {k.get('active')} (confirmed {time.time() - k.get('confirmed', 0):.0f}s ago)")
    if c.get("pins"):
        print("pins:", c["pins"])
    print("handover files:", ", ".join(STATE_FILES + ["alerts/state-<host>.json"]))
    if HOST == "phone":
        print("phone .off flags:", ", ".join(PHONE_FLAGS.values()))
    try:  # 2026-12-07: order + transcript sync counters
        import order_sync
        for line in order_sync.status_lines():
            print(line)
        if HOST == "phone":
            print("  network now:", order_sync.net_type("phone"))
    except Exception as e:
        print("order sync: status unreadable:", e)
    for s in SERVICES:
        try:
            what, t, pid = open(os.path.join(lease.RUN, s + ".state")).read().split()
            alive = os.path.exists(f"/proc/{pid}")
            print(f"  {s:16} {what if alive else 'not running'} ({time.time() - int(t):.0f}s ago)")
        except (OSError, ValueError):
            print(f"  {s:16} no marker (not running here)")
    return 0


def cmd_init():
    import gchat
    c = lease.load(lease.CONF, {})
    if c.get("message"):
        print("already:", c["message"])
        return 0
    m = gchat.api("POST", f"{gchat.SPACE}/messages", {"text": f"{lease.MARK} ACTIVE={HOST} ts={now_iso()} seq=1"})
    c["message"] = m["name"]
    lease.save(lease.CONF, c)
    set_cache(active=HOST, seq=1, confirmed=time.time())
    print("lease message:", m["name"])
    return 0


BACK_NOTE = os.path.join(DIR, "run", "back-note")
TERMUX_HOME = "/data/data/com.termux/files/home"
# Phone battery (owner, 2026-12-02): while the laptop holds the lease the phone services are STOPPED, not
# idling. The dashboard watchdog (dashboard/server.py) keeps a service down while <termux home>/<name>.off
# exists and starts it within 30 s once the flag is gone; this daemon only flips the flags.
PHONE_FLAGS = {s: s + ".off" for s in SERVICES}


def phone_services():
    if HOST != "phone":
        return
    for svc, flag in PHONE_FLAGS.items():
        path = os.path.join(TERMUX_HOME, flag)
        want = lease.is_active(svc)
        if want and os.path.exists(path):
            os.remove(path)
            log("phone: starting", svc)
        elif not want and not os.path.exists(path):
            # never stop a service in the middle of an action (2026-12-02: chat-orders was killed between the
            # "Checking" ack and submitting the worker's prompt): wait until it reports idle at its gate
            try:
                what, _, pid = open(os.path.join(lease.RUN, svc + ".state")).read().split()
                if what == "active" and os.path.exists(f"/proc/{pid}"):
                    log("phone: waiting for", svc, "to go idle before stopping it")
                    continue
            except (OSError, ValueError):
                pass
            open(path, "a").close()
            log("phone: stopping", svc)


def sync_settings():
    """Laptop only: copy each owner-switch file to the side where it is older (by mtime)."""
    if HOST != "laptop":
        return
    rd = REMOTE_DIR["phone"]
    paths = " ".join(f"{rd}/{f}" for f in SETTINGS_FILES)
    r = subprocess.run(ssh_cmd("phone") + [f"stat -c '%Y %n' {paths} 2>/dev/null"], capture_output=True,
                       text=True, timeout=40, stdin=subprocess.DEVNULL)
    if r.returncode not in (0, 1):
        return
    remote_mt = {os.path.basename(l.split(" ", 1)[1]): int(l.split(" ", 1)[0]) for l in r.stdout.splitlines() if " " in l}
    for f in SETTINGS_FILES:
        local = os.path.join(lease.DIR, f)
        lmt = int(os.path.getmtime(local)) if os.path.exists(local) else 0
        rmt = remote_mt.get(f, 0)
        if rmt > lmt + 1:
            data = subprocess.run(ssh_cmd("phone") + [f"cat {rd}/{f}"], capture_output=True, timeout=40,
                                  stdin=subprocess.DEVNULL).stdout
            json.loads(data)  # never copy a half-written file
            tmp = local + ".sync"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.chmod(tmp, 0o600)
            os.utime(tmp, (rmt, rmt))
            os.replace(tmp, local)
            log("settings: phone -> laptop", f)
        elif lmt > rmt + 1:
            data = open(local, "rb").read()
            json.loads(data)
            r2 = subprocess.run(ssh_cmd("phone") + [f"cat > {rd}/{f}.sync && chmod 600 {rd}/{f}.sync && "
                                                    f"touch -d @{lmt} {rd}/{f}.sync && mv {rd}/{f}.sync {rd}/{f}"],
                                input=data, capture_output=True, timeout=40)
            if r2.returncode == 0:
                log("settings: laptop -> phone", f)


def tick(state):
    c = lease.conf()
    with lease.locked():
        k = lease.cache()
        if k.get("releasing_until", 0) > time.time():
            return
        cur = read_lease()
        if cur["active"] == HOST:
            write_lease(HOST, cur["seq"] + 1)
            set_cache(active=HOST, seq=cur["seq"] + 1, confirmed=time.time())
        else:
            if k.get("active") == HOST:
                log(f"lease moved to {cur['active']}: going standby")
            set_cache(active=cur["active"], seq=cur["seq"], confirmed=time.time(), age=cur["age"])
            if HOST == "phone" and cur["age"] > c["failover_s"]:
                write_lease(HOST, cur["seq"] + 1)
                set_cache(active=HOST, seq=cur["seq"] + 1, confirmed=time.time())
                log(f"FAILOVER: {cur['active']} silent {cur['age'] / 60:.0f} min")
                tg(f"[HANDOFF] phone is now active ({cur['active']} heartbeat silent {cur['age'] / 60:.0f} min; "
                   f"no automatic failback: /active laptop when the laptop is back)")
                return
    if cur["active"] == HOST and time.time() - state.get("pushed", 0) > 300:
        state["pushed"] = time.time()  # standby copy of the cursors, so a failover resumes close to here
        threading.Thread(target=push_state, args=(OTHER, 60), daemon=True).start()
    # 2026-12-02 (owner): on weekdays the laptop takes control by default once it is back. Once per day per
    # laptop start, after 3 min up, so a manual "/active phone" later the same day is respected.
    if (HOST == "laptop" and cur["active"] != HOST and c.get("auto_take_weekdays", True)
            and __import__("config").local_dt().weekday() < 5
            and time.time() - state.setdefault("started", time.time()) > 180
            and state.get("auto_taken_day") != local_day()
            and (open(MANUAL_DAY).read().strip() if os.path.exists(MANUAL_DAY) else "") != local_day()):
        if time.time() - state.get("busy_checked", 0) < 300:
            return
        state["busy_checked"] = time.time()
        rc, out = remote(OTHER, ["busy"], timeout=90)
        if rc == 3:  # the phone is mid-change (terraform apply, a working ORDER worker): wait, check again in 5 min
            if not state.get("busy_noted"):
                state["busy_noted"] = True
                tg(f"[HANDOFF] laptop is back but the phone is busy ({out[-120:]}); switching when it is idle")
            log("weekday default deferred, phone busy:", out[-200:])
            return
        state["auto_taken_day"] = local_day()
        state["noted"] = True
        log("weekday default: laptop takes control")
        threading.Thread(target=cmd_take, args=("weekday default: laptop is back",), daemon=True).start()
        return
    if HOST == "laptop" and cur["active"] != HOST and not state.get("noted"):
        state["noted"] = True
        try:
            recent = time.time() - os.path.getmtime(BACK_NOTE) < 1800
        except OSError:
            recent = False
        if not recent:
            os.makedirs(os.path.dirname(BACK_NOTE), exist_ok=True)
            open(BACK_NOTE, "w").close()
            tg(f"[HANDOFF] laptop is back online; {cur['active']} is still active. /active laptop to switch.")


CLEAN_IDLE_S = 1800
CLEAN_EVERY_S = 3600


def cleanup_standby(reason):
    """Stale workers must not linger on the STANDBY host (a finished one would stay in Needs you for hours). Close ORDER-* tmux sessions whose order-board status is done/ended, idle
    > 30 min and not running a tool. Never any other session (the owner's named sessions)."""
    try:
        brd = json.load(open(os.path.join(DIR, "orders", "board.json")))
    except Exception:
        brd = {}
    r = subprocess.run(["tmux", "ls", "-F", "#{session_name} #{session_activity}"], capture_output=True, text=True,
                       timeout=10)
    closed = []
    for line in r.stdout.splitlines():
        name, _, act = line.partition(" ")
        if not re.match(r"^ORDER-\d{4}x*$", name) or not act.isdigit():
            continue
        st = (brd.get(name) or {}).get("status")
        idle = time.time() - int(act)
        if st not in ("done", "ended") or idle < CLEAN_IDLE_S:
            continue
        pane = subprocess.run(["tmux", "capture-pane", "-p", "-t", "=" + name + ":"], capture_output=True, text=True,
                              timeout=10).stdout
        if "esc to int" in pane:  # a tool is still running
            continue
        try:  # 2026-12-04: keep the worker's last reply for the dashboard card (orders/<S>-last-reply.md)
            sys.path.insert(0, os.path.join(DIR, "dashboard"))
            import activity
            activity.last_reply({"host": HOST, "bot_dir": DIR, "tmux": ["tmux"]}, name, {name: int(act)})
        except Exception as e:
            log(f"cleanup: last reply of {name} not saved: {e}")
        if subprocess.run(["tmux", "kill-session", "-t", "=" + name], capture_output=True, timeout=10).returncode == 0:
            closed.append(name)
            log(f"cleanup ({reason}): closed {name} ({st}, idle {idle / 60:.0f} min)")
            tg(f"[cleanup] closed {name} on {HOST} ({st})")
    return closed


def cmd_daemon():
    log(f"bot-host daemon on {HOST}")
    state = {"started": time.time()}
    if HOST == "phone":  # 2026-12-07: order + transcript sync; the phone drives it (laptop -> phone uploads stall)
        import order_sync

        def _sync():
            while True:
                try:
                    order_sync.loop(tg=tg, log=log)
                except Exception as e:
                    log("sync loop crashed, restarting in 60 s:", e)
                    time.sleep(60)
        threading.Thread(target=_sync, daemon=True, name="order-sync").start()
    while True:
        try:
            tick(state)
        except Exception as e:
            log("tick error:", e)
        try:
            if HOST == "laptop" and time.time() - state.get("settings_synced", 0) > 120:
                state["settings_synced"] = time.time()
                sync_settings()
        except Exception as e:
            log("settings sync error:", e)
        try:
            phone_services()
        except Exception as e:
            log("flag error:", e)
        c = lease.conf()
        active = lease.cache().get("active") == HOST
        try:  # standby: close finished ORDER workers right after the handover, then hourly
            if not active and (state.get("was_active", True) or time.time() - state.get("cleaned", 0) > CLEAN_EVERY_S):
                state["cleaned"] = time.time()
                cleanup_standby("handover" if state.get("was_active", True) else "hourly")
        except Exception as e:
            log("cleanup error:", e)
        state["was_active"] = active
        # the standby phone reads the lease only every standby_poll_s (one GET, nothing else running)
        time.sleep(c["heartbeat_s"] if active or HOST == "laptop" else c.get("standby_poll_s", 120))


def cmd_shutdown():
    """Laptop going down (systemd ExecStop): hand over now instead of making the phone wait 10 min."""
    k = lease.cache()
    if k.get("active") != HOST:
        print("standby here; nothing to hand over")
        return 0
    states = set()
    for c in (["systemctl", "is-system-running"], ["systemctl", "--user", "is-system-running"]):
        try:
            states.add(subprocess.run(c, capture_output=True, text=True, timeout=10).stdout.strip())
        except Exception:
            pass
    if "stopping" not in states and "--force" not in sys.argv:
        print("unit stopped but the machine is not shutting down (restart?): keeping the lease", states)
        return 0
    b = busy_work()
    if b:
        tg(f"[HANDOFF] WARNING laptop shutting down while busy: {', '.join(b)}. A cut terraform run can leave a "
           f"state lock; check it (terraform force-unlock only after confirming nothing else holds it).")
    try:
        return cmd_release("laptop shutting down", idle_timeout=15)
    except Exception as e:
        log("graceful release failed:", e)
        return 1


def main():
    args = sys.argv[1:]
    if args and args[0] == "--q":  # url-quoted words from remote()
        args = [urllib.parse.unquote(a) for a in args[1:]]
    cmd = args[0] if args else "status"
    reason = " ".join(args[1:]) or f"bot-host {cmd} on {HOST}"
    if cmd == "status":
        return cmd_status()
    if cmd == "busy":
        b = busy_work()
        print(", ".join(b) or "idle")
        return 3 if b else 0
    if cmd == "take":
        return cmd_take(reason)
    if cmd == "release":
        return cmd_release(reason)
    if cmd == "daemon":
        return cmd_daemon()
    if cmd == "shutdown":
        return cmd_shutdown()
    if cmd == "poke":
        r = cmd_poke()
        phone_services()  # graceful handoff to the phone: start its services now, not at the next poll
        return r
    if cmd == "push":
        return 0 if lease.cache().get("active") == HOST and push_state(OTHER) else 1
    if cmd == "init":
        return cmd_init()
    if cmd == "sync-serve":  # the other host's sync request on stdin, the answer on stdout (binary, gzip)
        import order_sync
        data = sys.stdin.buffer.read()
        out = order_sync.serve(order_sync.Ctx(), data)
        sys.stdout.buffer.write(out)
        sys.stdout.buffer.flush()
        return 0
    if cmd == "sync":
        import order_sync
        mode = args[1] if len(args) > 1 else "all"
        if mode not in ("all", "live", "small", "handover"):
            print("usage: bot-host sync [all|live|small|handover]")
            return 2
        if HOST != "phone":  # the phone drives every cycle
            rc, out = remote("phone", ["sync", mode], timeout=600)
            print(out)
            return rc
        r = order_sync.cycle(order_sync.Ctx(), reason="cli" if mode != "handover" else "handover",
                             tx_mode="live" if mode == "handover" else mode)
        print(json.dumps(r))
        return 0
    if cmd == "sync-fetch" and len(args) > 1:
        import order_sync
        ok, msg = order_sync.fetch(args[1:])
        print(msg)
        return 0 if ok else 1
    if cmd == "pull" and len(args) > 1:  # phone: fetch a cursor tarball the laptop staged, unpack it here
        tmp = os.path.join(lease.RUN, "pulled.tgz")
        os.makedirs(lease.RUN, exist_ok=True)
        r = subprocess.run(["scp", "-q", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", f"laptop:{args[1]}", tmp],
                           capture_output=True, text=True, timeout=120)
        if r.returncode:
            print(r.stderr[-300:])
            return 1
        return subprocess.run(["tar", "xzf", tmp, "-C", DIR]).returncode
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
