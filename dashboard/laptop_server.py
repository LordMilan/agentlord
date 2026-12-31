#!/usr/bin/env python3
"""
Laptop (WSL) dashboard for the chat bots: http://localhost:8899 from the Windows browser.

The laptop twin of server.py (the phone's dashboard; that file is NOT used here and must stay as it is).
Differences on purpose:
  * services are systemd --user units (bot-*.service, Restart=always); there is NO watchdog here,
    systemd brings crashed units back. Start/stop/restart go through `systemctl --user`.
  * lease state comes from bot-host-cache.json (instant) plus `bot-host.py status` (reads the Chat lease
    message, refreshed in the background at most once a minute). "Make laptop/phone active" runs
    `bot-host.py take|release` in the background (they can take a few minutes).
  * Claude tmux sessions are only listed, never started or killed.
  * reply switches edit chat-orders-replies.json exactly like the phone (bot-host syncs it both ways).

Binds 127.0.0.1 only (WSL forwards localhost to Windows). No token: instead every POST must carry the
header X-Dash: 1 (a cross-site page cannot send it without a CORS preflight, which is never answered) and
the Host header must be localhost/127.0.0.1 (no DNS rebinding). Python standard library only.
Optional (OFF by default, LAPTOP_DASH_REMOTE=1): a second listener on this machine's Tailscale IP, where every request
also needs a login cookie obtained through a one-time link (`laptop_server.py --login-link`); see RemoteHandler.

Routes
  GET  /                      dashboard HTML
  GET  /api/status            JSON: lease, units, run markers, ORDER-* sessions, reply switches
  GET  /api/logs?name=<unit>  last 100 log lines of a unit
  GET  /api/safety            (X-Dash) worker safety profiles; actions safety_set / safety_test / safety_gate
  GET  /api/workdirs          (X-Dash) where workers start (core/workdirs.py); action workdir_remove
  GET  /api/groups            read only (X-Dash): connections, the workspace groups, their rules + worker access
  GET  /api/activity          cheap list: ORDER-* workers, gchat-bridge jobs, instruction bots, alarms
  GET  /api/activity/detail?kind=order|session|log&name=<x>   click-only: full ask + last 60 pane lines
  GET  /api/activity/pane?name=<session>   click-only: last 40 pane lines (Needs-you "Open")
  POST /api/action            {action, name?}: start|stop|restart <unit>, take|release (dry: true = show the
                              command only), reply_set, session_send {name, text|key} (owner's answer
                              typed into a Claude session like bridge.submit; logged to laptop-history.log)
                              needs_clear {name} (Clear on a Needs-you item: dashboard/needs-dismissed.json)
                              push_subscribe {sub, ua} | push_unsubscribe {endpoint} | push_test {endpoint} (2026-12-07)
  GET  /api/stats             (X-Dash) autonomy stats: asks handled by the bots alone vs needed you (dashboard/stats.py)
  GET  /api/push              (X-Dash) VAPID public key, devices subscribed, which host sends now
  GET  /api/update            (X-Dash) cached update check (?check=1 = git fetch now); actions update_claude
                              (worker: update + finish / repair the install), update_now (plain pull + restart)
  2026-12-07: when the phone does not answer, its orders come from the synced copy (orders/sync/peer/phone/) and
  Resume on such an order moves it here (order_sync.adopt) and resumes it locally.
"""

import ast
import json
import shlex
import gzip
import os
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import sys as _sys
_sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "core"))  # reorg 2026-12-07
import config  # noqa: E402  config/*.json + config/local overrides
import pwa  # noqa: E402  dashboard/pwa.py: manifest, service worker, icons (2026-12-07)

import ui  # dashboard/ui.py: the shared page (2026-12-04)
import groups  # dashboard/groups.py: Settings > Connections / Groups, read only (2026-12-05)
import activity  # dashboard/activity.py: Activity panel shared with the phone dashboard (2026-12-02)
import stats  # dashboard/stats.py: autonomy stats, asks the bots handled alone vs needed you
import order_sync  # noqa: E402  core/order_sync.py: order + transcript sync counters, on-demand fetch (2026-12-07)
import perms  # noqa: E402  core/perms.py: teammate permission switches per org (2026-12-07)
import needed  # noqa: E402  core/needed.py: connectors / bots marked "Not needed" (grey, never red)
import lessons  # noqa: E402  core/lessons.py: self-learning knowledge base (2026-12-08)
import pins  # noqa: E402  core/pins.py: pinned messages with titles
import pushsrv  # dashboard/pushsrv.py: Web Push for Needs you (2026-12-07)
import schedules  # noqa: E402  core/schedules.py: scheduled orders, Settings > Scheduled (2026-12-07)
import updates  # noqa: E402  core/updates.py: Settings > About > Updates (check, update with Claude, update now)

HERE = os.path.dirname(os.path.abspath(__file__))
BOT_DIR = os.path.dirname(HERE)
HOST = "127.0.0.1"
PORT = int(os.environ.get("DASH_PORT", "8899"))
BOT_HOST_PY = os.path.join(BOT_DIR, "core", "bot_host.py")
CACHE = os.path.join(BOT_DIR, "bot-host-cache.json")
CONF = config.path("bot-host")  # + config/local/bot-host.json (per host)
RUN = os.path.join(BOT_DIR, "run")  # lease.RUN: <service>.state = "active|idle <epoch> <pid>"
HISTORY = os.path.join(HERE, "laptop-history.log")
ENV = dict(os.environ, BOT_HOST="laptop")
ACT_CFG = {"host": "laptop", "bot_dir": BOT_DIR, "log_dir": BOT_DIR, "tmux": ["tmux"], "history": HISTORY}

# unit -> (description, log file, lease marker name or None, control level)
#   control: "full" = start/stop/restart, "view" = no buttons (stopping it would hurt more than help)
UNITS = [
    ("bot-host", "Lease heartbeat laptop<->phone. Stopping it does NOT hand over (only a machine shutdown does); "
                 "the phone takes over 10 min after the last beat.", "bot-host.log", None, "full"),
    ("bot-telegram", "Telegram <-> Claude sessions (bridge.py)", "bridge.log", "telegram-bridge", "full"),
    ("bot-gchat", "Notes space in Google Chat -> Claude sessions (gchat-bridge.py)", "gchat-bridge.log", "gchat-bridge", "full"),
    ("bot-chat-orders", "Task runner: dashboard New task / Continue (+ Google Chat asks if set up) -> Claude workers (chat-orders.py)", "chat-orders.log",
     "chat-orders", "full"),
    ("bot-alert", "Triages alarm cards posted in a Chat space (alert-watcher.py)", "alert-watcher.log",
     "alert-watcher", "full"),
    ("bot-teams-requests", "Teams asks from teammates -> Claude on the workspace executor -> replies in Teams "
                           "(teams_mediator.py)", "teams-mediator.log", "teams-mediator", "full"),
    ("bot-teams", "Keeps the Teams login (msteams CLI) signed in; asks you to approve when it lapses "
                  "(teams_keeper.py)", "teams-keeper.log", "teams-keeper", "full"),
    ("bot-tmux", "tmux server (KEEPER) for the Claude sessions; every bot unit Requires it, so it is view only",
     None, None, "view"),
    ("bot-dashboard", "This dashboard", "laptop-dash.log", None, "view"),
    ("claude-cred-push", "Login Sync, laptop side: pushes fresh Claude logins to the phone (claude-cred-push.py)",
     None, None, "full"),  # 2026-12-07 ui2: listed so no unit is left out
]
UNIT_MAP = {u[0]: u for u in UNITS}


def record(name, what, source="laptop dashboard"):
    try:
        with open(HISTORY, "a") as f:
            f.write("%s  %-16s %-40s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()), name, what, source))
    except Exception:
        pass


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def run(cmd, timeout=20):
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout, env=ENV)
        return r.returncode, r.stdout, r.stderr
    except Exception as e:
        return 1, "", str(e)


# ---------------------------------------------------------------------------
# systemd units
# ---------------------------------------------------------------------------

PROPS = ["Id", "LoadState", "ActiveState", "SubState", "ActiveEnterTimestampMonotonic", "MainPID", "NRestarts",
         "UnitFileState", "MemoryCurrent", "CPUUsageNSec", "Result"]


def fmt_age(s):
    if s is None:
        return None
    s = int(s)
    if s < 60:
        return "%ds" % s
    if s < 3600:
        return "%dm %ds" % (s // 60, s % 60)
    if s < 86400:
        return "%dh %dm" % (s // 3600, s % 3600 // 60)
    return "%dd %dh" % (s // 86400, s % 86400 // 3600)


def unit_states():
    names = [u[0] + ".service" for u in UNITS]
    rc, out, _ = run(["systemctl", "--user", "show", "-p", ",".join(PROPS)] + names)
    blocks, cur = [], {}
    for line in out.splitlines() + [""]:
        if not line.strip():
            if cur:
                blocks.append(cur)
                cur = {}
            continue
        k, _, v = line.partition("=")
        cur[k] = v
    res = {}
    for b in blocks:
        res[b.get("Id", "").replace(".service", "")] = b
    for name, b in script_states().items():  # no systemd unit running it: scripts/agentlord.sh may run it
        cur = res.get(name) or {}
        if cur.get("ActiveState") != "active":
            res[name] = dict(cur, **b)
    return res


# scripts/agentlord.sh (no systemd): unit -> its pid file name in run/pids/
SCRIPT_PIDS = {"bot-dashboard": "dashboard", "bot-gchat": "gchat-bridge", "bot-chat-orders": "chat-orders",
               "bot-teams-requests": "teams-requests", "bot-teams": "teams-keeper", "bot-telegram": "telegram"}
SCRIPT_FILES = {"dashboard": "laptop_server.py", "gchat-bridge": "gchat_bridge.py", "chat-orders": "chat_orders.py",
                "teams-requests": "teams_mediator.py", "teams-keeper": "teams_keeper.py",
                "telegram": "telegram_bridge.py"}


def script_states():
    """Bots started by scripts/agentlord.sh, shown like running units (pid file + the pid really runs that script);
    bot-tmux = the KEEPER tmux session that script starts."""
    out = {}
    for unit, pn in SCRIPT_PIDS.items():
        try:
            with open(os.path.join(RUN, "pids", pn + ".pid")) as f:
                pid = int(f.read().strip())
            args = subprocess.run(["ps", "-p", str(pid), "-o", "args="], capture_output=True, text=True,
                                  timeout=5).stdout  # ps, not /proc: macOS has no /proc
            ok = SCRIPT_FILES[pn] in args
        except (OSError, ValueError, subprocess.TimeoutExpired):
            continue
        if ok:
            out[unit] = {"Id": unit + ".service", "ActiveState": "active", "SubState": "running (scripts/agentlord.sh)",
                         "MainPID": str(pid), "LoadState": "loaded", "UnitFileState": "agentlord.sh"}
    if os.path.isdir(os.path.join(RUN, "pids")) and \
            subprocess.run(["tmux", "has-session", "-t", "=KEEPER"], capture_output=True).returncode == 0:
        out["bot-tmux"] = {"Id": "bot-tmux.service", "ActiveState": "active", "SubState": "running (KEEPER session)",
                           "LoadState": "loaded", "UnitFileState": "agentlord.sh"}
    return out


def marker(name):
    if not name:
        return None
    try:
        what, t, pid = open(os.path.join(RUN, name + ".state")).read().split()
        alive = os.path.exists("/proc/%s" % pid)
        age = time.time() - int(t)
        return {"what": what if alive else "dead", "age_s": int(age), "age": fmt_age(age), "pid": int(pid),
                "stale": age > 180}
    except Exception:
        return {"what": "none", "age_s": None, "age": None, "pid": None, "stale": True}


def _conn_states():
    """connector id -> connected | broken | not_set_up | not_needed (dashboard/groups.py, cached 60 s)."""
    try:
        return {c["id"]: c.get("status") for c in groups.cached("laptop").get("connections") or []}
    except Exception:
        return {}


def units_status():
    st = unit_states()
    cs = _conn_states()
    mono = time.monotonic()
    out = []
    for name, desc, log, mk, ctl in UNITS:
        s = st.get(name, {})
        active = s.get("ActiveState", "unknown")
        up = None
        try:
            t = int(s.get("ActiveEnterTimestampMonotonic") or 0)
            if active == "active" and t:
                up = fmt_age(mono - t / 1e6)
        except ValueError:
            pass
        mem = s.get("MemoryCurrent", "")
        mem_mb = round(int(mem) / 1048576.0, 1) if mem.isdigit() else None
        cpu = s.get("CPUUsageNSec", "")
        cpu_s = round(int(cpu) / 1e9) if cpu.isdigit() else None
        m = marker(mk)
        nn = needed.off(name)
        installed = s.get("LoadState", "loaded") != "not-found" if s else False
        if mk is None:
            lease_role = None
        elif active != "active":
            lease_role = "down"
        elif m["what"] in ("active", "idle") and not m["stale"]:
            lease_role = "serving" if m["what"] == "active" else "idling"
        else:
            lease_role = "unknown"
        out.append({"name": name, "desc": desc, "control": ctl, "active": active, "sub": s.get("SubState", ""),
                    "running": active == "active", "enabled": s.get("UnitFileState", ""),
                    "pid": int(s.get("MainPID") or 0) or None, "uptime": up, "restarts": s.get("NRestarts", ""),
                    "mem_mb": mem_mb, "cpu_s": cpu_s, "result": s.get("Result", ""), "lease_role": lease_role,
                    "marker": m, "not_needed": nn, "installed": installed,
                    "quiet": needed.quiet(name, cs, installed) if active != "active" else None})
    return out


def unit_action(action, name):
    u = UNIT_MAP.get(name)
    if not u:
        return False, "unknown unit"
    if u[4] != "full":
        return False, "view only"
    if action not in ("start", "stop", "restart"):
        return False, "unknown action"
    rc, out, err = run(["systemctl", "--user", action, name + ".service"], timeout=150)
    record(name, action + (" ok" if rc == 0 else " FAILED rc=%d" % rc))
    return rc == 0, (action + " done") if rc == 0 else (err.strip() or out.strip() or "rc %d" % rc)[-300:]


def needed_set(body):
    """Mark a connector / bot Not needed (its units are stopped and disabled, so systemd never restarts them) or
    Enable it again (units enabled + started when they are installed). Config: config/local/needed.json."""
    want = bool(body.get("needed"))
    ok, msg, ids = needed.set_needed(str(body.get("id") or body.get("name") or ""), want)
    if not ok:
        return ok, msg
    st = unit_states()
    for i in ids:
        u = needed.unit_of(i)
        if not u or u not in UNIT_MAP or (st.get(u) or {}).get("LoadState", "not-found") == "not-found":
            continue  # never installed as a service here: nothing to start or stop
        rc, _, err = run(["systemctl", "--user", "enable" if want else "disable", "--now", u + ".service"], timeout=90)
        record(u, ("enable --now" if want else "disable --now (not needed)") + ("" if rc == 0 else " FAILED rc=%d" % rc))
    record("dashboard", msg)
    return True, msg


def tail_file(path, n=100):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        data = b""
        while size > 0 and data.count(b"\n") <= n:
            step = min(16384, size)
            size -= step
            f.seek(size)
            data = f.read(step) + data
    return "\n".join(data.decode("utf-8", "replace").splitlines()[-n:])


def unit_logs(name, n=100):
    u = UNIT_MAP.get(name)
    if not u:
        return "unknown unit"
    if u[2]:
        try:
            t = tail_file(os.path.join(BOT_DIR, u[2]), n)
            if t is not None:
                return t
        except Exception as e:
            return "(error reading log: %s)" % e
    rc, out, err = run(["journalctl", "--user", "-u", name + ".service", "-n", str(n), "--no-pager", "-o",
                        "short-iso"])
    return out or err or "(no log lines)"


# ---------------------------------------------------------------------------
# lease
# ---------------------------------------------------------------------------

_lease = {"text": "", "at": 0, "busy": False}
_job = {"what": None, "started": 0, "done": 0, "rc": None, "out": ""}
_job_lock = threading.Lock()


def refresh_lease_status():
    if _lease["busy"]:
        return
    _lease["busy"] = True
    try:
        rc, out, err = run(["python3", BOT_HOST_PY, "status"], timeout=60)
        _lease["text"] = (out or err).strip()
        _lease["at"] = time.time()
    finally:
        _lease["busy"] = False


def set_auto_take(on):
    """Owner switch for the weekday auto-take rule (bot-host.json auto_take_weekdays; the daemon re-reads it)."""
    try:
        config.save_local("bot-host", {"auto_take_weekdays": bool(on)})  # this host only, gitignored
    except Exception as e:
        return False, "could not save: %s" % e
    record("bot-host", "weekday auto-take " + ("ON" if on else "OFF"))
    return True, "weekday auto-take " + ("on" if on else "off")


def lease_status():
    if time.time() - _lease["at"] > 60:
        threading.Thread(target=refresh_lease_status, daemon=True).start()
    c = load_json(CACHE, {})
    conf = {"failover_s": 600}
    conf.update(config.load_json("bot-host", {}))
    now = time.time()
    m = re.search(r"ACTIVE=(\w+) seq=(\d+) last beat (\d+)s ago", _lease["text"])
    chat = None
    if m:
        chat = {"active": m.group(1), "seq": int(m.group(2)),
                "beat_age_s": int(m.group(3)) + int(now - _lease["at"]), "read_ago_s": int(now - _lease["at"])}
    confirmed = c.get("confirmed", 0)
    import lease
    single = lease.single(conf)
    if chat is None and single:  # one computer, no phone: no lease needed, every bot runs here
        chat = {"active": "laptop", "seq": 0, "beat_age_s": 0, "read_ago_s": 0, "local": True, "single": True}
    elif chat is None and not conf.get("message") and confirmed:
        # single machine without a Chat lease message: the local heartbeat (bot-host cache) is the beat
        chat = {"active": c.get("active") or "laptop", "seq": c.get("seq") or 0,
                "beat_age_s": int(now - confirmed), "read_ago_s": 0, "local": True}
    return {
        "cache_active": c.get("active"), "seq": c.get("seq"),
        "confirmed_age_s": int(now - confirmed) if confirmed else None,
        "releasing": c.get("releasing_until", 0) > now,
        "failover_s": conf.get("failover_s", 600), "pins": conf.get("pins") or {},
        "auto_take_weekdays": conf.get("auto_take_weekdays", True),
        "chat": chat, "single": single,
        "status_text": "single machine: no lease needed, every bot runs here" if single else _lease["text"],
        "job": {"what": _job["what"], "running": bool(_job["what"]) and not _job["done"],
                "age_s": int(now - _job["started"]) if _job["started"] else None,
                "rc": _job["rc"], "out": _job["out"][-600:]},
    }


def lease_job(what, dry=False):
    cmd = ["python3", BOT_HOST_PY, what, "laptop dashboard"]
    if dry:
        return True, "dry run, would run in the background: BOT_HOST=laptop " + " ".join(cmd)
    with _job_lock:
        if _job["what"] and not _job["done"]:
            return False, "already running: %s" % _job["what"]
        _job.update(what=what, started=time.time(), done=0, rc=None, out="")

    def work():
        rc, out, err = run(cmd, timeout=400)
        _job.update(rc=rc, out=(out + err).strip(), done=time.time())
        record("bot-host", "%s rc=%s" % (what, rc))
        refresh_lease_status()

    threading.Thread(target=work, daemon=True).start()
    return True, ("taking the lease (laptop active) ..." if what == "take" else "releasing to the phone ...") + \
        " this can take a few minutes; watch the lease card"


# ---------------------------------------------------------------------------
# tmux sessions (read only)
# ---------------------------------------------------------------------------

def tmux_sessions():
    rc, out, _ = run(["tmux", "ls", "-F", "#{session_name}|#{session_created}|#{session_activity}|#{session_attached}"],
                     timeout=10)
    now = time.time()
    orders, others = [], []
    for line in out.splitlines():
        p = line.split("|")
        if len(p) < 4:
            continue
        try:
            e = {"name": p[0], "age": fmt_age(now - int(p[1])), "idle": fmt_age(max(0, now - int(p[2]))),
                 "idle_s": int(max(0, now - int(p[2]))), "attached": p[3] not in ("0", "")}
        except ValueError:
            continue
        (orders if p[0].startswith("ORDER-") else others).append(e)
    return {"orders": sorted(orders, key=lambda x: x["name"]), "others": [o["name"] for o in others]}


# ---------------------------------------------------------------------------
# chat-orders reply switches (same file + format as server.py on the phone)
# ---------------------------------------------------------------------------

CO_PAUSED = os.path.join(BOT_DIR, "chat-orders-paused.json")
CO_REPLIES = os.path.join(BOT_DIR, "chat-orders-replies.json")
OTHERS = "Other teammates"


def co_config():
    out = {"SENDERS": {}, "DMS": {}, "SPACES": {}}
    try:  # teammate IDs live in people.json since 2026-12-02 (chat-orders.py no longer has literals)
        p = json.load(open(os.path.join(BOT_DIR, "config", "people.json")))
        ppl, co = p.get("people", {}), p.get("chat_orders", {})
        out["SPACES"] = dict(co.get("spaces", {}))
        out["SENDERS"] = {ppl[k]["user"]: ppl[k]["name"] for k in co.get("senders", []) if k in ppl}
        out["DMS"] = {ppl[k]["dm"]: ppl[k]["user"] for k in co.get("dms", []) if k in ppl}
    except Exception:
        pass
    return out


def co_settings():
    try:
        return json.load(open(CO_REPLIES))
    except Exception:
        paused = load_json(CO_PAUSED, [])
        return {"people": {n: {"dm": n not in paused, "group": n not in paused}
                           for n in co_config()["SENDERS"].values()},
                "groups": {}, "others_group": OTHERS not in paused}


def co_save(r):
    tmp = CO_REPLIES + ".tmp"
    with open(tmp, "w") as f:
        json.dump(r, f, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CO_REPLIES)


def co_status():
    c, r = co_config(), co_settings()
    dm_users = set(c["DMS"].values())
    people = []
    for uid, name in c["SENDERS"].items():
        p = r.get("people", {}).get(name, {})
        dm = p.get("dm", True)
        people.append({"name": name, "has_dm": uid in dm_users, "dm": dm,
                       "group": dm or p.get("group", True), "locked": dm})
    groups = [{"id": sp, "name": nm, "on": r.get("groups", {}).get(sp, True)} for sp, nm in c["SPACES"].items()]
    return {"people": people, "groups": groups, "others_group": r.get("others_group", True)}


def reply_set(body):
    kind, who, on = str(body.get("kind", "")), str(body.get("who", "")), bool(body.get("on"))
    c, r = co_config(), co_settings()
    if kind in ("dm", "group") and who in c["SENDERS"].values():
        p = r.setdefault("people", {}).setdefault(who, {"dm": True, "group": True})
        if kind == "group" and p.get("dm", True):
            return False, "DM reply is on, so group @mentions stay on"
        p[kind] = on
        label = who + (" DM" if kind == "dm" else " group @mentions")
    elif kind == "space" and who in c["SPACES"]:
        r.setdefault("groups", {})[who] = on
        label = "group " + c["SPACES"][who]
    elif kind == "others":
        r["others_group"] = on
        label = "other teammates (group @mentions)"
    else:
        return False, "unknown switch"
    co_save(r)
    record("chat-orders", ("replies ON: " if on else "replies OFF: ") + label)
    return True, ("on: " if on else "off: ") + label


def build_status():
    q = load_json(os.path.join(HERE, "quiet.json"), {})
    try:
        la = "%.2f %.2f %.2f" % os.getloadavg()
    except OSError:
        la = "n/a"
    return {"lease": lease_status(), "units": units_status(), "tmux": tmux_sessions(), "replies": co_status(),
            "quiet_phone": {"enabled": bool(q.get("enabled")), "start": q.get("start"), "end": q.get("end")},
            "load": la, "host_uptime_s": host_uptime(), "sync": _sync_summary(), "needed": needed.summary(),
            "ts": int(time.time())}


def _sync_summary():
    try:
        return order_sync.summary()
    except Exception as e:
        return {"error": str(e)[:120]}


def host_uptime():
    """Seconds since this machine booted, for the Home view; None when unreadable. sysinfo(2) first: inside the
    phone's proot /proc/uptime is faked (it counts from the proot start)."""
    try:
        import ctypes
        buf = ctypes.create_string_buffer(256)
        if ctypes.CDLL(None, use_errno=True).sysinfo(buf) == 0:
            return int(ctypes.c_long.from_buffer(buf).value)
    except Exception:
        pass
    try:
        with open("/proc/uptime") as f:
            return int(float(f.read().split()[0]))
    except (OSError, ValueError, IndexError):
        return None


# ---------------------------------------------------------------------------
# page: dashboard/ui.py, the same template/CSS/JS as the phone dashboard (2026-12-04 revamp)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# 2026-12-04: the SAME list on both dashboards. The phone's part comes from its dashboard (local-only build,
# /api/activity?local=1) over phone-ssh + curl in Termux; the token is read ON the phone, never sent from here.
# Page refresh only, cached PHONE_TTL s (laptop->phone is slow), gzip back. Actions on phone cards go there too.
# ---------------------------------------------------------------------------
PHONE_TTL = 60


def _phone_peer():
    """ssh argv + repo dir of the phone (config/bot-host.json "peers", see core/lease.py peer())."""
    import lease
    return lease.peer("phone")


_phone = {"ts": 0, "data": None, "ok_ts": 0, "err": None}
_phone_lock = threading.Lock()


def phone_call(path, body=None, timeout=40):
    url = shlex.quote("http://127.0.0.1:8899" + path)
    pp = _phone_peer()
    ck = '-b "dash_token=$(cat %s/dashboard/.dash-token)"' % pp["dir"]
    if body is None:
        rcmd = "curl -s -m 25 %s %s | gzip -c" % (ck, url)
    else:
        rcmd = "curl -s -m 25 -X POST %s -H Content-Type:application/json --data-binary @- %s | gzip -c" % (ck, url)
    try:
        r = subprocess.run(pp["argv"] + [rcmd], input=json.dumps(body).encode() if body is not None else b"",
                           capture_output=True, timeout=timeout)
    except Exception as e:
        return None, "ssh: %s" % str(e)[:120]
    try:
        out = gzip.decompress(r.stdout).decode("utf-8", "replace") if r.stdout else ""
    except Exception:
        out = ""
    if r.returncode != 0 or not out.strip():
        return None, "ssh rc=%s %s" % (r.returncode, r.stderr.decode("utf-8", "replace").strip()[-120:])
    try:
        return json.loads(out), None
    except ValueError:
        return None, "bad reply: " + out[:120]


_peer_groups = {"t": 0, "v": None, "lock": threading.Lock()}


def peer_groups():
    """The phone's /api/groups (one ssh call, cached 60 s; failures cached 30 s)."""
    with _peer_groups["lock"]:
        if _peer_groups["v"] is None or time.time() - _peer_groups["t"] > 60:
            d, err = phone_call("/api/groups")
            _peer_groups["v"] = d if d is not None else {"error": err or "phone unreachable"}
            _peer_groups["t"] = time.time() if d is not None else time.time() - 30
        return _peer_groups["v"]


def _phone_fetch():
    try:
        d, err = phone_call("/api/activity?local=1")
        if d is not None and not d.get("error"):
            _phone.update(data=d, ok_ts=time.time(), err=None)
        else:
            _phone["err"] = err or (d or {}).get("error") or "?"
    finally:
        _phone["busy"] = False


def combined_activity():
    now = time.time()
    import lease
    if not lease.has_peer("phone"):  # single machine: no second host to ask, no "unreachable" banner
        return activity.combine(activity.build(ACT_CFG), None, {"remote": None, "remote_role": None, "remote_ts": None})
    with _phone_lock:
        stale = now - _phone["ts"] >= PHONE_TTL
        if stale and not _phone.get("busy"):
            _phone.update(ts=now, busy=True)
            if _phone["data"] is None and not _phone["ok_ts"]:
                _phone_fetch()  # first call: wait for it
            else:  # later: refresh in the background (only because a page asked); serve the cached copy now
                threading.Thread(target=_phone_fetch, daemon=True).start()
        d, err, ok_ts = _phone["data"], _phone["err"], _phone["ok_ts"]
    loc = activity.build(ACT_CFG)
    pa = (lease_status().get("cache_active") or "laptop") == "phone"
    meta = {"remote": "phone", "remote_role": "active" if pa else "standby", "remote_ts": int(ok_ts) if ok_ts else None}
    if err:
        meta["remote_error"] = "phone unreachable (last data %s)" % (
            time.strftime("%H:%M", time.localtime(ok_ts)) if ok_ts else "none")
    if d is None:  # 2026-12-07: the phone never answered: its orders from the synced copy
        d = activity.peer_cards(ACT_CFG, "phone")
        meta["remote_synced"] = True
    if pa:
        return activity.combine(d, loc, meta)
    return activity.combine(loc, d, meta)


def phone_reset():
    _phone["ts"] = 0


PAGE = ui.page("laptop", pwa.HEAD)  # 2026-12-07: installable PWA (dashboard/pwa.py)
ALLOWED_HOSTS = {"localhost", "127.0.0.1"}


class Handler(BaseHTTPRequestHandler):
    server_version = "LaptopDash/1.0"

    def log_message(self, *a):
        pass

    def _host_ok(self):
        h = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        return h in ALLOWED_HOSTS

    def _send(self, code, ctype, body):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")  # 2026-12-07 multiview panes are same-origin iframes; other sites still cannot frame it
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode("utf-8")
        # gzip big JSON for clients that ask (the phone's tunnel over a slow link: the activity list shrinks ~4x)
        if len(body) > 2048 and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            body = gzip.compress(body, 5)
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "SAMEORIGIN")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
            return
        self._send(code, "application/json; charset=utf-8", body)

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, "text/plain", "bad host\n")
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        try:
            if u.path == "/":
                return self._send(200, "text/html; charset=utf-8", PAGE)
            if u.path == "/manifest.webmanifest":  # 2026-12-07 PWA (localhost: no token)
                return self._send(200, "application/manifest+json", pwa.manifest(None))
            asset = pwa.static(u.path)
            if asset:
                return self._send(200, asset[0], asset[1])
            if u.path == "/api/status":
                return self._json(build_status())
            if u.path.startswith("/shots/"):  # 2026-12-07: screenshots a worker shows in its chat (orders/shots/)
                f = u.path[len("/shots/"):]
                fp = os.path.join(BOT_DIR, "orders", "shots", f)
                import media  # 2026-12-29: also audio, video and JSON (dashboard/media.py)
                if not media.ok_name(f):
                    return self._send(404, "text/plain", "not found\n")
                if not os.path.isfile(fp):  # a phone worker's screenshot: fetch it once over ssh and keep a copy
                    try:
                        pp = _phone_peer()
                        r = subprocess.run(pp["argv"] + ["cat %s/orders/shots/%s" % (pp["dir"], f)],
                                           capture_output=True, timeout=media.fetch_timeout(f))
                        if r.returncode == 0 and r.stdout:
                            os.makedirs(os.path.dirname(fp), exist_ok=True)
                            open(fp, "wb").write(r.stdout)
                    except Exception:
                        pass
                if not os.path.isfile(fp):
                    return self._send(404, "text/plain", "not found\n")
                return media.respond(self, fp, f, {"X-Frame-Options": "SAMEORIGIN"})
            if u.path == "/api/schedules":  # 2026-12-07: scheduled orders (core/schedules.py), X-Dash
                if self.headers.get("X-Dash") != "1":
                    return self._send(403, "text/plain", "denied\n")
                return self._json(schedules.view())
            if u.path == "/api/workdirs":  # where workers start (core/workdirs.py), X-Dash
                if self.headers.get("X-Dash") != "1":
                    return self._send(403, "text/plain", "denied\n")
                import workdirs
                return self._json(workdirs.view())
            if u.path == "/api/safety":  # worker safety profiles (core/safety.py), X-Dash
                if self.headers.get("X-Dash") != "1":
                    return self._send(403, "text/plain", "denied\n")
                import safety
                return self._json(safety.view())
            if u.path == "/api/perms":  # 2026-12-07: teammate permission switches per org (core/perms.py)
                if self.headers.get("X-Dash") != "1":
                    return self._send(403, "text/plain", "denied\n")
                return self._json(perms.view())
            if u.path == "/api/stats":  # autonomy stats (dashboard/stats.py), cached 90 s, X-Dash
                if self.headers.get("X-Dash") != "1":
                    return self._send(403, "text/plain", "denied\n")
                return self._json(stats.cached(ACT_CFG, force=bool(qs.get("force"))))
            if u.path == "/api/lessons":  # 2026-12-08: self-learning knowledge base (core/lessons.py)
                if self.headers.get("X-Dash") != "1":
                    return self._send(403, "text/plain", "denied\n")
                return self._json(lessons.view())
            if u.path == "/api/pins":  # pinned messages (core/pins.py), this host's copy, X-Dash
                if self.headers.get("X-Dash") != "1":
                    return self._send(403, "text/plain", "denied\n")
                return self._json(pins.view())
            if u.path == "/api/update":  # Settings > About: cached update check; ?check=1 fetches now (X-Dash)
                if self.headers.get("X-Dash") != "1":
                    return self._send(403, "text/plain", "denied\n")
                d = dict(updates.get(force=qs.get("check", [""])[0] == "1"))
                d.pop("repo", None)
                return self._json(d)
            if u.path == "/api/groups":  # 2026-12-05: read only; X-Dash like the POSTs (names + emails inside)
                if self.headers.get("X-Dash") != "1":
                    return self._send(403, "text/plain", "denied\n")
                if qs.get("peer"):  # 2026-12-07 ui2: the phone's view (radar = the active host's logins), cached 60 s
                    return self._json(peer_groups())
                return self._json(groups.cached("laptop"))
            if u.path == "/api/activity":
                return self._json(activity.slim(activity.build(ACT_CFG) if qs.get("local") else combined_activity()))
            if u.path in ("/api/activity/detail", "/api/activity/pane") and qs.get("host", [""])[0] == "phone":
                nm, kd = qs.get("name", [""])[0], qs.get("kind", [""])[0]
                if not activity.SAFE.match(nm) or (kd and not activity.SAFE.match(kd)):
                    return self._json({"error": "bad name"})
                q = "/api/activity/pane?name=" + nm if u.path.endswith("/pane") else \
                    "/api/activity/detail?kind=%s&name=%s" % (kd, nm)
                d, err = phone_call(q, timeout=60)
                return self._json(d if d is not None else {"error": "phone unreachable: " + err})
            if u.path == "/api/person":
                # 2026-12-04: one call for a person's chats (+ threads); the phone's part in ONE forwarded call
                items = activity.parse_person_items(qs.get("items", [""])[0])
                thr = qs.get("thread", ["0"])[0] == "1"
                mine = [i for i in items if i[1] != "phone"]
                other = [i for i in items if i[1] == "phone"]
                res = activity.person(ACT_CFG, mine, thr)["items"] if mine else {}
                if other:  # 2026-12-07 ui2: ENDED orders from the synced copy at once; ssh only for live ones / missing copies
                    syn, other = activity.person_split(ACT_CFG, "phone", other, _phone["data"])
                    if syn:
                        sres = activity.person(activity.peer_cfg(ACT_CFG, "phone"), syn, thr)["items"]
                        for n, _, _ in syn:
                            res[n + "@phone"] = sres.get(n) or {"chat": {"error": "not in the synced copy"}}
                if other:
                    q = "/api/person?thread=%s&items=%s" % ("1" if thr else "0", ",".join("%s@:%s" % (n, a) for n, _, a in other))
                    d, err = phone_call(q, timeout=60)
                    if d is None:  # 2026-12-07: the synced copy of the phone's orders
                        try:
                            sy = activity.person(activity.peer_cfg(ACT_CFG, "phone"), other, thr)["items"]
                        except Exception:
                            sy = {}
                    for n, _, _ in other:
                        res[n + "@phone"] = (d or {}).get("items", {}).get(n) or (sy.get(n) if d is None else None) or \
                            {"chat": {"error": "phone unreachable: " + str(err)}}
                return self._json({"items": res})
            if u.path in ("/api/chat", "/api/chat/thread"):
                # 2026-12-04 chat panel: transcript deltas (after=<id>) / the order's Chat thread (since=<epoch>)
                nm, after, since = qs.get("name", [""])[0], qs.get("after", [""])[0], qs.get("since", ["0"])[0]
                if not activity.SAFE.match(nm) or not re.match(r"^[A-Za-z0-9.-]{0,80}$", after) or not since.isdigit():
                    return self._json({"error": "bad request"})
                if qs.get("host", [""])[0] == "phone":
                    q = "%s?name=%s&after=%s&since=%s&limit=%s" % (u.path, nm, after, since, re.sub(r"\D", "", (qs.get("limit") or ["80"])[0])[:4] or "80")
                    d, err = phone_call(q, timeout=60)
                    if d is None and u.path == "/api/chat":  # 2026-12-07: the synced copy
                        return self._json(activity.chat_synced(ACT_CFG, "phone", nm, after or None))
                    if d is not None and u.path == "/api/chat":  # 2026-12-10: no stale stuck card in the cached list
                        with _phone_lock:
                            activity.patch_stuck(_phone["data"], nm, d)
                    return self._json(d if d is not None else {"error": "phone unreachable: " + err})
                if u.path == "/api/chat":
                    return self._json(activity.chat(ACT_CFG, nm, after or None, limit=max(20, min(3000, int(re.sub(r"\D", "", (qs.get("limit") or ["80"])[0])[:4] or 80)))))
                return self._json(activity.chat_thread_cached(ACT_CFG, nm, int(since)))
            if u.path == "/api/push":  # 2026-12-07 Web Push: public key + state (X-Dash like /api/groups)
                if self.headers.get("X-Dash") != "1":
                    return self._send(403, "text/plain", "denied\n")
                return self._json(pushsrv.info("laptop"))
            if u.path == "/api/activity/detail":
                return self._json(activity.detail(ACT_CFG, qs.get("kind", [""])[0], qs.get("name", [""])[0]))
            if u.path == "/api/activity/pane":
                return self._json(activity.pane(ACT_CFG, qs.get("name", [""])[0]))
            if u.path == "/api/logs":
                return self._send(200, "text/plain; charset=utf-8", unit_logs(qs.get("name", [""])[0]))
        except Exception as e:
            return self._json({"error": str(e)}, 500)
        self._send(404, "text/plain", "not found\n")

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Dash") != "1":
            return self._send(403, "text/plain", "denied\n")
        if urlparse(self.path).path != "/api/action":
            return self._send(404, "text/plain", "not found\n")
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0") or "0")) or b"{}")
        except Exception:
            return self._json({"ok": False, "msg": "bad json"}, 400)
        action = body.get("action", "")
        if action in ("session_send", "needs_clear", "chat_post", "session_resume", "order_rename", "msg_delete", "order_archive", "order_delete") and body.get("host") == "phone":
            # 2026-12-04: a phone card: the phone types it / keeps the dismissal (and logs it)
            fb = {k: body[k] for k in ("action", "name", "text", "key", "title", "id", "msg", "bypass", "stuck", "on", "transcript",
                                                    "force", "again") if k in body}
            d, err = phone_call("/api/action", fb, timeout=90)
            if d is None and action == "session_resume":
                # 2026-12-07: the phone is unreachable: move the order here from the synced copy and resume it
                sname = str(body.get("name", ""))
                ok, msg = activity.resume_synced(ACT_CFG, "phone", sname, str(body.get("text") or "")[:8000] or None)
                record(sname, ("resumed here from the synced copy" if ok else "synced resume FAILED (" + msg[:80] + ")"))
                return self._json({"ok": ok, "msg": msg, "host": "laptop" if ok else "phone"})
            if action == "needs_clear" and d and d.get("ok"):
                with _phone_lock:  # 2026-12-07: gone at once, not after the 60 s phone cache
                    activity.drop_need(_phone["data"], str(body.get("name", "")))
            if action == "order_rename" and d and d.get("ok"):
                with _phone_lock:  # names2: shown at once, not after the 60 s phone cache
                    activity.set_label_cached(_phone["data"], str(body.get("name", "")), "phone", d.get("label") or "")
                record(str(body.get("name", "")), "order_rename -> phone ok")
                return self._json(d)
            phone_reset()
            record(str(body.get("name", "")), "%s -> phone %s" % (action, "ok" if d and d.get("ok") else "FAILED"))
            return self._json(d if d is not None else {"ok": False, "msg": "phone unreachable: " + err})
        try:
            handled, ok, msg = pushsrv.action("laptop", body)
            if handled:
                return self._json({"ok": ok, "msg": msg})
            if action in ("remote_set", "remote_test"):  # remote machine settings (core/remote.py)
                import remote
                if action == "remote_test":
                    ok, msg = remote.test({k: v for k, v in body.items() if k != "action"})
                else:
                    ok, msg = remote.save(body)
                    if ok:
                        groups.invalidate()
                        record("dashboard", msg)
                        if not body.get("mirror"):
                            threading.Thread(target=phone_call, args=("/api/action", dict(body, mirror=1)), daemon=True).start()
            elif action == "workdir_remove":  # Settings > Projects (core/workdirs.py), this computer only
                import workdirs
                ok, msg = workdirs.remove(body.get("index"))
                if ok:
                    record("dashboard", "workdirs: " + msg[:160])
            elif action in ("safety_set", "safety_test", "safety_gate"):  # Settings > Safety (core/safety.py)
                import safety
                if action == "safety_test":
                    ok, msg = safety.test_sandbox(str(body.get("profile") or "teammate"), body.get("data"))
                elif action == "safety_gate":  # owner opens / closes the hard limits of one session (this host only)
                    sname = str(body.get("name", ""))
                    ok, msg = safety.gate_close(sname) if body.get("close") else safety.gate_open(sname)
                    record(sname, "safety gate: " + msg)
                else:
                    ok, msg = safety.save(body)
                    if ok:
                        groups.invalidate()
                        record("dashboard", "safety " + msg[:160])
                        if not body.get("mirror"):
                            threading.Thread(target=phone_call, args=("/api/action", dict(body, mirror=1)), daemon=True).start()
            elif action == "conn_set":  # connection alias + poll interval, mirrored to the phone
                import conns
                ok, msg = conns.save(body)
                if ok:
                    groups.invalidate()
                    record("dashboard", "connection " + msg)
                    if not body.get("mirror"):
                        threading.Thread(target=phone_call, args=("/api/action", dict(body, mirror=1)), daemon=True).start()
            elif action == "brand_set":  # 2026-12-10: customisable title, mirrored to the phone
                import brand
                ok, msg = brand.save(body)
                if ok:
                    global PAGE
                    PAGE = ui.page("laptop", pwa.HEAD)
                if ok and not body.get("mirror"):
                    threading.Thread(target=phone_call, args=("/api/action", dict(body, mirror=1)), daemon=True).start()
            elif action == "needed_set":  # "Not needed" / "Enable" on a connector or bot card
                ok, msg = needed_set(body)
                if ok:
                    groups.invalidate()
                    PAGE = ui.page("laptop", pwa.HEAD)  # the phone marked Not needed / enabled: single-computer page or not
            elif action == "teams_person_add":  # add a Teams person by name/email: resolved to MRI + email + full name
                import teams_id
                ok, msg, res = teams_id.add_person(str(body.get("query") or "")[:200],
                                                   level=body.get("level") if body.get("level") in ("read-only", "changes", "full") else None)
                if not ok and res:
                    msg += ": " + "; ".join("%s <%s>" % (r.get("name", ""), r.get("email", "")) for r in res[:5])
                if ok:
                    groups.invalidate()
            elif action == "reply_set":
                ok, msg = reply_set(body)
            elif action == "perm_set":  # 2026-12-07: written here, mirrored to the phone at once (bot-host also syncs it)
                ok, msg = perms.apply(body)
                if ok:
                    record("chat-orders", "permissions: " + msg)
                    if not body.get("mirror"):
                        threading.Thread(target=phone_call, args=("/api/action", dict(body, mirror=1)), daemon=True).start()
            elif action == "schedule_set":  # 2026-12-07: pause / resume a scheduled order on this host
                ok, msg = schedules.set_enabled(str(body.get("id", "")), bool(body.get("on")))
                record("scheduler", msg)
                if ok and not body.get("mirror"):  # pause/resume applies on both hosts
                    threading.Thread(target=phone_call, args=("/api/action", dict(body, mirror=1)), daemon=True).start()
            elif action == "schedule_run":  # 2026-12-07: "Run now" = queue the scheduled order at once
                ok, msg, nm = schedules.fire(str(body.get("id", "")), "run now from the dashboard")
                record("scheduler", "run now %s: %s" % (body.get("id"), msg))
            elif action in ("take", "release"):
                ok, msg = lease_job(action, bool(body.get("dry")))
            elif action == "auto_take":
                ok, msg = set_auto_take(bool(body.get("on")))
            elif action == "session_send":
                # 2026-12-02 attn: the owner's answer from the Needs-you card, typed into that Claude session
                sname, key = str(body.get("name", "")), body.get("key")
                ok, msg = activity.send_to_session(ACT_CFG, sname, text=body.get("text"), key=key, ask=body.get("ask"),
                                                   stuck_choice=body.get("stuck") if isinstance(body.get("stuck"), dict) else None)
                what = "answered a question" if body.get("ask") else ("stuck screen: " + str((body.get("stuck") or {}).get("label") or "typed answer")[:60]) if isinstance(body.get("stuck"), dict) else ("key " + str(key)) if key is not None else \
                    ("text: " + " ".join(str(body.get("text") or "").split())[:100])
                record(sname, ("sent " if ok else "send FAILED ") + what + ("" if ok else " (" + msg[:80] + ")"),
                       "laptop dashboard reply")
            elif action == "worker_request":
                # 2026-12-04: "Continue" / "New task": a request file chat-orders picks up (phone forwards here too)
                if (lease_status().get("cache_active") or "laptop") != "laptop":
                    ok, msg = False, "the phone is the active host: start it from the phone dashboard"
                else:
                    ok, msg, wname = activity.worker_request(ACT_CFG, body, trust_context=True)
                    if ok:
                        record(str(body.get("from") or "new-task"), "worker request " + msg[:60] + " | " +
                               " ".join(str(body.get("text") or "").split())[:80], "laptop dashboard")
                        return self._json({"ok": True, "msg": msg, "name": wname, "host": "laptop"})
                record(str(body.get("from") or "new-task"), ("worker request " if ok else "worker request FAILED ") +
                       msg[:60] + " | " + " ".join(str(body.get("text") or "").split())[:80], "laptop dashboard")
            elif action == "update_claude":  # Settings > About: a worker that updates AND finishes / repairs the install
                if (lease_status().get("cache_active") or "laptop") != "laptop":
                    ok, msg = False, "the phone is the active host: start it from the phone dashboard"
                else:
                    org = str(body.get("origin") or "")
                    org = org if re.fullmatch(r"https?://(localhost|127\.0\.0\.1)(:\d+)?", org) else "http://localhost:%d" % PORT
                    ok, msg, wname = activity.worker_request(ACT_CFG, {"label": "Update / install AgentLord", "cwd": "app",
                                                                      "text": 'My request: "Update / install AgentLord"\n\n'
                                                                              + updates.prompt(org)})
                    record("dashboard", ("update with Claude: " if ok else "update with Claude FAILED: ") + msg[:80],
                           "laptop dashboard")
                    if ok:
                        return self._json({"ok": True, "msg": msg, "name": wname, "host": "laptop"})
            elif action == "update_now":  # Settings > About: plain pull + restart (confirmed in the browser)
                ok, msg = updates.update_now()
                record("dashboard", ("update now: " if ok else "update now FAILED: ") + msg[:120], "laptop dashboard")
            elif action == "session_resume":
                # 2026-12-04: recreate a crashed/ended session with the same Claude conversation (never automatic)
                sname = str(body.get("name", ""))
                byp = body.get("bypass") is True  # 2026-12-10: "Allow everything for this chat" (owner's own chats)
                ok, msg = activity.resume(ACT_CFG, sname, str(body.get("text") or "")[:8000] or None, bypass=byp)
                record(sname, (("restarted in bypass mode (same conversation)" if byp else "resumed (same conversation)") if ok
                               else "resume FAILED (" + msg[:80] + ")"), "laptop dashboard")
            elif action == "msg_delete":  # the owner deletes one of their messages (Chat: really deleted)
                sname = str(body.get("name", ""))
                ok, msg = activity.delete_message(ACT_CFG, sname, body)
                record(sname, ("deleted msg: " if ok else "delete FAILED: ") + msg[:80], "laptop dashboard")
            elif action == "chat_post":
                # 2026-12-04: the owner's own message into the order's Chat thread (confirmed in the browser)
                sname = str(body.get("name", ""))
                ok, msg = activity.post_to_chat(ACT_CFG, sname, body.get("text"))
                record(sname, ("chat post " if ok else "chat post FAILED ") + " ".join(str(body.get("text") or "").split())[:80],
                       "laptop dashboard")
            elif action == "lesson":  # 2026-12-08: knowledge base edit, mirrored to the phone (upsert by id)
                ok, msg, x = lessons.handle(body)
                if ok and x and not body.get("mirror"):
                    threading.Thread(target=phone_call, args=("/api/action", {"action": "lesson", "op": "put", "lesson": x,
                                                                           "mirror": 1}), daemon=True).start()
                record("lessons", "%s %s: %s" % (body.get("op"), "ok" if ok else "FAILED " + msg, ((x or {}).get("text") or "")[:60]),
                       "laptop dashboard")
                return self._json({"ok": ok, "msg": msg, "lesson": x})
            elif action == "pin":  # pin / retitle / unpin a chat message, mirrored to the phone (put / unpin by id)
                ok, msg, x, mb = pins.handle(body)
                if ok and mb and not body.get("mirror"):
                    threading.Thread(target=phone_call, args=("/api/action", dict(mb, mirror=1)), daemon=True).start()
                record("pins", "%s %s: %s" % (body.get("op"), "ok" if ok else "FAILED " + msg, (x or {}).get("id") or ""),
                       "laptop dashboard")
                return self._json({"ok": ok, "msg": msg, "pin": x})
            elif action == "seen_mark":  # 2026-12-07 ui2: chat list read state, mirrored to the phone (best effort)
                ok, msg = activity.seen_mark(ACT_CFG, body.get("items"))
                if ok and not body.get("mirror"):
                    threading.Thread(target=phone_call, args=("/api/action", {"action": "seen_mark", "items": body.get("items"),
                                                                           "mirror": 1}), daemon=True).start()
            elif action == "order_archive":  # 2026-12-10: Archive / Unarchive a chat (hidden, everything kept)
                sname = str(body.get("name", ""))
                ok, msg = activity.archive_order(ACT_CFG, sname, body.get("on") is not False)
                record(sname, msg if ok else "archive FAILED (" + msg[:60] + ")", "laptop dashboard")
                return self._json({"ok": ok, "msg": msg, "host": "laptop"})
            elif action == "order_delete":  # 2026-12-10: Delete a chat (confirmed twice in the browser when it works)
                sname = str(body.get("name", ""))
                ok, msg, ex = activity.delete_order(ACT_CFG, sname, transcript=body.get("transcript") is True,
                                                    force=body.get("force") is True)
                record(sname, msg if ok else "delete FAILED (" + msg[:60] + ")", "laptop dashboard")
                return self._json(dict(ex, ok=ok, msg=msg, host="laptop"))
            elif action == "order_rename":
                # names2: "<owner> (Name)": name / rename / un-name an order or session of this host
                sname = str(body.get("name", ""))
                ok, msg, lab = activity.set_label(ACT_CFG, sname, body.get("title"))
                record(sname, ("renamed: " + (lab or "(name removed)")) if ok else "rename FAILED (" + msg[:60] + ")",
                       "laptop dashboard")
                return self._json({"ok": ok, "msg": msg, "label": lab, "host": "laptop"})
            elif action == "needs_clear":
                # 2026-12-04: Clear (✓) on a Needs-you item (also forwarded here by the phone dashboard)
                sname = str(body.get("name", ""))
                ok, msg = activity.dismiss(ACT_CFG, sname)
                record(sname, "needs-you cleared" if ok else "clear FAILED (" + msg[:60] + ")", "laptop dashboard")
            elif action in ("start", "stop", "restart"):
                ok, msg = unit_action(action, str(body.get("name", "")))
            else:
                ok, msg = False, "unknown action"
            self._json({"ok": ok, "msg": msg})
        except Exception as e:
            self._json({"ok": False, "msg": str(e)}, 500)


def _push_collect():
    """Needs-you items for the push notifier: this host's build + the phone's cached part (no extra ssh)."""
    loc = activity.build(ACT_CFG)
    with _phone_lock:
        d = _phone["data"] if time.time() - (_phone["ok_ts"] or 0) < 180 else None
    return activity.combine(loc, d, {})


def _push_down():
    return [u["name"] for u in units_status() if u["active"] == "failed" and not u["quiet"]]


# Optional second listener on this machine's Tailscale IP, to open the laptop dashboard straight from a phone (OFF by
# default; LAPTOP_DASH_REMOTE=1 in the dashboard's environment turns it on). A tailnet can be shared with other people,
# so every request there needs the login cookie. A link carries only a ONE-TIME code (15 min, single use;
# `python3 dashboard/laptop_server.py --login-link`), exchanged for the cookie; the lasting secret never appears in a
# URL. It also works behind `tailscale serve` (HTTPS, tailnet only), so the PWA can cache the page.
REMOTE_SECRET_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".laptop-remote-token")
LOGIN_CODES = os.path.join(BOT_DIR, "run", "laptop-login-codes.json")
REMOTE_COOKIE = "ldash"


def remote_enabled():
    return os.environ.get("LAPTOP_DASH_REMOTE", "0") == "1"


def _remote_secret():
    try:
        v = open(REMOTE_SECRET_FILE).read().strip()
        if len(v) >= 32:
            return v
    except OSError:
        pass
    import secrets as _sec
    v = _sec.token_urlsafe(32)
    fd = os.open(REMOTE_SECRET_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(v + "\n")
    return v


def _tailscale_ip():
    try:
        r = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=10)
        ip = (r.stdout or "").split()[0] if (r.stdout or "").strip() else ""
        return ip if re.match(r"^100\.\d+\.\d+\.\d+$", ip) else ""
    except Exception:
        return ""


def _tailscale_names():
    """MagicDNS short + full names of this machine (the full one is what `tailscale serve` HTTPS uses)."""
    try:
        d = json.loads(subprocess.run(["tailscale", "status", "--json"], capture_output=True, text=True, timeout=10).stdout)
        full = [x.lower() for x in (d.get("CertDomains") or [])]
        host = (d.get("Self") or {}).get("HostName", "").lower()
        return set(full) | {f.split(".")[0] for f in full} | ({host} if host else set())
    except Exception:
        return set()


def _codes_save(d):
    os.makedirs(os.path.dirname(LOGIN_CODES), exist_ok=True)
    tmp = LOGIN_CODES + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(d, f)
    os.replace(tmp, LOGIN_CODES)


def new_login_code(minutes=15):
    import secrets as _sec
    code = _sec.token_urlsafe(18)
    try:
        d = json.load(open(LOGIN_CODES))
    except Exception:
        d = {}
    now = time.time()
    d = {k: v for k, v in d.items() if v > now}
    d[code] = now + minutes * 60
    _codes_save(d)
    return code


def use_login_code(code):
    """True once per valid code; the code is removed either way."""
    import hmac as _h
    try:
        d = json.load(open(LOGIN_CODES))
    except Exception:
        return False
    now, ok = time.time(), False
    for k in list(d):
        if d[k] <= now:
            d.pop(k)
        elif code and _h.compare_digest(k, code):
            d.pop(k)
            ok = True
    _codes_save(d)
    return ok


class RemoteHandler(Handler):
    """Handler on the Tailscale IP: same pages and API, plus the login cookie, gzip and an ETag on the page."""
    hosts = set()

    def _host_ok(self):
        h = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        return h in self.hosts

    def _cookie_ok(self):
        import hmac as _h
        from http.cookies import SimpleCookie
        try:
            c = SimpleCookie(self.headers.get("Cookie", ""))
        except Exception:
            return False
        return REMOTE_COOKIE in c and _h.compare_digest(c[REMOTE_COOKIE].value, _remote_secret())

    def _send(self, code, ctype, body):
        if isinstance(body, str):
            body = body.encode("utf-8")
        etag = None
        if code == 200 and ctype.startswith("text/html"):
            import hashlib
            etag = '"%s"' % hashlib.sha1(body).hexdigest()[:20]
            if self.headers.get("If-None-Match") == etag:
                self.send_response(304)
                self.send_header("ETag", etag)
                self.end_headers()
                return
        gz = len(body) > 2048 and "gzip" in (self.headers.get("Accept-Encoding") or "") and \
            (ctype.startswith("text/") or "json" in ctype or "javascript" in ctype or "svg" in ctype)
        if gz:
            body = gzip.compress(body, 6)
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if gz:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        if etag:
            self.send_header("ETag", etag)
            self.send_header("Cache-Control", "no-cache")
        else:
            self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, "application/json; charset=utf-8", json.dumps(obj))

    def _https(self):
        """Behind `tailscale serve` HTTPS: forwarded proto, or a full MagicDNS name without a port (443)."""
        h = self.headers.get("Host") or ""
        return self.headers.get("X-Forwarded-Proto") == "https" or ("." in h and ":" not in h
                                                                      and not re.match(r"^[\d.]+$", h))

    def do_GET(self):
        if not self._host_ok():
            return Handler._send(self, 403, "text/plain", "bad host\n")
        u = urlparse(self.path)
        if u.path == "/login":
            # chat apps can glue markdown (**) or punctuation onto a pasted link: keep only code characters
            code = re.sub(r"[^A-Za-z0-9_-]", "", (parse_qs(u.query).get("c") or [""])[0])[:24]
            if use_login_code(code):
                # SameSite=Lax + a same-site page hop (not Strict + 303): a link opened from another app/site makes the
                # redirect cross-site, and a Strict cookie would be held back. POSTs stay safe: they need the X-Dash
                # header, which a cross-site page cannot send.
                body = (b'<!doctype html><meta name="viewport" content="width=device-width">'
                        b'<meta http-equiv="refresh" content="0;url=/"><p>Logged in. <a href="/">Open the dashboard</a></p>')
                self.send_response(200)
                self.send_header("Set-Cookie", "%s=%s; Path=/; HttpOnly;%s SameSite=Lax; Max-Age=31536000"
                                 % (REMOTE_COOKIE, _remote_secret(), " Secure;" if self._https() else ""))
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            return Handler._send(self, 403, "text/plain", "This login link is used or expired. Ask Claude for a new one.\n")
        if not self._cookie_ok():
            return Handler._send(self, 403, "text/plain", "Not logged in. Ask Claude for a login link.\n")
        return Handler.do_GET(self)

    def do_POST(self):
        if not self._host_ok() or not self._cookie_ok():
            return Handler._send(self, 403, "text/plain", "denied\n")
        return Handler.do_POST(self)


def start_remote():
    if not remote_enabled():
        return

    def run():
        while True:
            ip = _tailscale_ip()
            if ip:
                try:
                    _remote_secret()
                    RemoteHandler.hosts = {ip} | _tailscale_names()
                    srv = ThreadingHTTPServer((ip, PORT), RemoteHandler)
                    print(time.strftime("%Y-%m-%d %H:%M:%S"), "Tailscale dashboard on http://%s:%d/ (login cookie)" % (ip, PORT), flush=True)
                    srv.serve_forever()
                except Exception as e:
                    print(time.strftime("%Y-%m-%d %H:%M:%S"), "Tailscale listener:", str(e)[:120], flush=True)
            time.sleep(60)
    threading.Thread(target=run, daemon=True).start()


def login_link():
    """A one-time login link for the Tailscale listener (15 min, single use), or an explanation why there is none."""
    full = sorted(n for n in _tailscale_names() if "." in n)
    ip = _tailscale_ip()
    if not full and not ip:
        return None, "Tailscale is not running on this machine (tailscale ip -4 gave nothing)"
    base = ("https://" + full[0]) if full else "http://%s:%d" % (ip, PORT)
    note = "" if remote_enabled() else " (the listener is OFF: set LAPTOP_DASH_REMOTE=1 for the dashboard and restart it)"
    return "%s/login?c=%s" % (base, new_login_code()), note


def main():
    start_remote()
    threading.Thread(target=refresh_lease_status, daemon=True).start()
    updates.start_daily(log=lambda *a: print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True))
    pushsrv.start("laptop", _push_collect, _push_down,
                  log=lambda *a: print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True))
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "Laptop bots dashboard on http://localhost:%d/" % PORT, flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    if "--login-link" in _sys.argv:  # one-time login link for the Tailscale listener (15 min, single use)
        link, note = login_link()
        print(link + note if link else note)
        _sys.exit(0 if link else 1)
    main()
