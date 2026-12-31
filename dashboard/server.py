#!/usr/bin/env python3
"""
Localhost dashboard to monitor/control background scripts on this phone.

Runs INSIDE the Ubuntu proot (as the phone user) — the same context tg-bridge launches
the services in — so `ps`/signals see them directly. Binds to 127.0.0.1 only and
gates every request behind a token. Python standard library only.

Source of truth for the service list is services.json in this directory.

Routes
  GET  /                      dashboard HTML (needs ?t=<token> once, then cookie)
  GET  /api/status            JSON: system stats + one entry per service
  GET  /api/logs?name=<svc>   last 100 log lines for a service
  POST /api/action            {action, name?}  start|stop|restart|toggle_off|
                              start_all|stop_all
  GET  /manifest.webmanifest  PWA manifest (installable from Chrome)
  GET  /sw.js                 service worker (dashboard/pwa.py: shell cache, /api network-only, offline page)
  GET  /icon.svg, /icons/*    app icons (PNG 192/512/maskable, apple-touch-icon)
  GET  /api/activity          cheap Activity list (order board, bot logs, tmux activity; no pane capture)
  GET  /api/activity/detail?kind=order|session|log&name=<x>  click-only: full ask + last 60 tmux pane lines
  GET  /api/activity/pane?name=<session>   click-only: last 40 pane lines (Needs-you "Open")
  POST /api/action {action: session_send, name, text|key}  owner's answer into a Claude session (state-history.log)
  POST /api/action {action: take|release, dry?}  bot-host take/release in the background (lease card)
  POST /api/action {action: needs_clear, name}  Clear on a Needs-you item (dashboard/needs-dismissed.json)
  2026-12-04: while the lease says ACTIVE=laptop, /api/activity is the laptop's (ssh laptop + curl, cached 20 s)
  plus live phone workers; detail/pane/session_send/needs_clear with host=laptop are forwarded to the laptop.
  2026-12-07: laptop unreachable -> its orders from the synced copy (orders/sync/peer/laptop/); Resume on one moves
  it here (order_sync.adopt). GET /api/push + POST push_subscribe|push_unsubscribe|push_test (Web Push).
"""

import hmac
import json
import re
import gzip
import shlex
import os
import signal
import subprocess
import time
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs
import sys as _sys
_sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "core"))  # reorg 2026-12-07
import config  # noqa: E402  config/*.json + config/local overrides
import pwa  # noqa: E402  dashboard/pwa.py: manifest, service worker, icons (2026-12-07)
import threading

import ui  # dashboard/ui.py: the shared page (2026-12-04)
import groups  # Settings > Connections / Groups, read only (2026-12-05)
import stats  # dashboard/stats.py: autonomy stats
import activity  # dashboard/activity.py: Activity panel shared with the laptop dashboard (2026-12-02)
import order_sync  # noqa: E402  core/order_sync.py: sync counters + on-demand fetch (2026-12-07)
import perms  # noqa: E402  core/perms.py: teammate permission switches per org (2026-12-07)
import lessons  # noqa: E402  core/lessons.py: self-learning knowledge base (2026-12-08)
import pins  # noqa: E402  core/pins.py: pinned messages with titles
import schedules  # noqa: E402  core/schedules.py: scheduled orders, Settings > Scheduled (2026-12-07)
import pushsrv  # dashboard/pushsrv.py: Web Push for Needs you (2026-12-07)

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICES_FILE = os.path.join(HERE, "services.json")
LAPTOP_REPO = os.environ.get("LAPTOP_REPO") or "~/agentlord"  # repo path on the laptop (over ssh)
TOKEN_FILE = os.path.join(HERE, ".dash-token")

HOST = "127.0.0.1"
PORT = int(os.environ.get("DASH_PORT", "8899"))
PREFIX = os.environ.get("PREFIX", "/data/data/com.termux/files/usr")
TMUX_SOCKET = os.path.join(PREFIX, "tmp", "tmux-10465", "default")

STOP_GRACE_SECONDS = 5  # SIGTERM, then SIGKILL after this many seconds


# ---------------------------------------------------------------------------
# config
# ---------------------------------------------------------------------------

def _expand(v):
    """services.json paths: "{repo}" = this repo's root, "~" = the user's home."""
    if isinstance(v, str):
        return os.path.expanduser(v.replace("{repo}", os.path.dirname(HERE)))
    if isinstance(v, list):
        return [_expand(x) for x in v]
    if isinstance(v, dict):
        return {k: _expand(x) for k, x in v.items()}
    return v


def load_config():
    with open(SERVICES_FILE) as f:
        cfg = json.load(f)
    cfg["services"] = [_expand({k: v for k, v in s.items() if k not in ("desc", "name")}) | {"name": s.get("name"), "desc": s.get("desc", "")}
                       for s in cfg.get("services", [])]
    cfg.setdefault("termux_home", "/data/data/com.termux/files/home")
    return cfg


def resolve_log(cfg, log):
    """Logs without a path live in the Termux home."""
    if not log:
        return None
    if log.startswith("/"):
        return log
    return os.path.join(cfg["termux_home"], log)


def resolve_off_flag(cfg, flag):
    if not flag:
        return None
    if flag.startswith("/"):
        return flag
    return os.path.join(cfg["termux_home"], flag)


def get_token():
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE) as f:
            tok = f.read().strip()
            if tok:
                return tok
    tok = secrets.token_urlsafe(18)
    with open(TOKEN_FILE, "w") as f:
        f.write(tok + "\n")
    try:
        os.chmod(TOKEN_FILE, 0o600)
    except OSError:
        pass
    return tok


TOKEN = get_token()


# ---------------------------------------------------------------------------
# process inspection
# ---------------------------------------------------------------------------

def is_python_service(svc):
    cmd = svc.get("cmd")
    return bool(cmd) and os.path.basename(cmd[0]).startswith("python")


def snapshot_processes():
    """One ps call -> list of dicts for every process we can see."""
    try:
        out = subprocess.run(
            ["ps", "-eo", "pid=,pcpu=,pmem=,rss=,etime=,args="],
            capture_output=True, text=True, timeout=10,
        ).stdout
    except Exception:
        return []
    procs = []
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split(None, 5)
        if len(parts) < 6:
            continue
        pid, pcpu, pmem, rss, etime, args = parts
        try:
            procs.append({
                "pid": int(pid),
                "pcpu": float(pcpu),
                "pmem": float(pmem),
                "rss_kb": int(rss),
                "etime": etime,
                "args": args,
            })
        except ValueError:
            continue
    return procs


def match_pids(svc, procs):
    """
    Match by EXACT script path (a whitespace-delimited argv token) for python
    services, so stopping one service can never match the dashboard or another
    script. Non-python / protected entries fall back to a substring match.
    """
    match = svc.get("match", "")
    if not match:
        return []
    exact = is_python_service(svc)
    hits = []
    also = svc.get("match_also")  # extra substring, e.g. to tell two copies of one script apart
    names = [match] + list(svc.get("aliases") or [])  # old paths (legacy symlinks) count too (reorg 2026-12-07)
    for p in procs:
        if also and also not in p["args"]:
            continue
        if exact:
            argv = p["args"].split()
            if any(n in argv for n in names):
                hits.append(p)
        else:
            if match in p["args"]:
                hits.append(p)
    return hits


def service_state(svc, procs):
    pids = match_pids(svc, procs)
    running = bool(pids)
    pcpu = round(sum(p["pcpu"] for p in pids), 1)
    rss_kb = sum(p["rss_kb"] for p in pids)
    pmem = round(sum(p["pmem"] for p in pids), 1)
    primary = min(pids, key=lambda p: p["pid"]) if pids else None
    return {
        "running": running,
        "pid": primary["pid"] if primary else None,
        "pids": [p["pid"] for p in pids],
        "uptime": primary["etime"] if primary else None,
        "cpu": pcpu,
        "mem_pct": pmem,
        "mem_mb": round(rss_kb / 1024.0, 1),
    }


# ---------------------------------------------------------------------------
# control
# ---------------------------------------------------------------------------

def svc_flag(cfg, svc):
    """Every controllable service has a flag file; present = the owner stopped it on purpose."""
    return resolve_off_flag(cfg, svc.get("off_flag") or (svc["name"] + ".off"))


HISTORY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state-history.log")


def record(name, what, source):
    """Append-only audit trail of on/off changes (who/when), so a stopped service is explainable."""
    try:
        with open(HISTORY, "a") as f:
            f.write("%s  %-16s %-22s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()), name, what, source))
    except Exception:
        pass


def start_service(cfg, svc, user=True):
    if svc.get("protected"):
        return False, "protected"
    if user:
        try:
            os.remove(svc_flag(cfg, svc))
            record(svc["name"], "ON (flag removed)", "dashboard Start")
        except FileNotFoundError:
            pass
    cmd = svc.get("cmd")
    if not cmd:
        return False, "no cmd configured"
    procs = snapshot_processes()
    if match_pids(svc, procs):
        return True, "already running"
    log = resolve_log(cfg, svc.get("log"))
    env = dict(os.environ)
    env.update(svc.get("env") or {})
    cwd = svc.get("cwd") or cfg["termux_home"]
    try:
        logf = open(log, "ab") if log else subprocess.DEVNULL
        subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=logf,
            stderr=logf,
            start_new_session=True,   # detach: setsid-equivalent
            close_fds=True,
        )
        if log:
            logf.close()
    except Exception as e:
        return False, str(e)
    return True, "started"


def stop_service(cfg, svc, user=True):
    if svc.get("protected"):
        return False, "protected"
    if user:
        if not os.path.exists(svc_flag(cfg, svc)):
            record(svc["name"], "OFF (flag set)", "dashboard Stop")
        open(svc_flag(cfg, svc), "a").close()  # watchdog leaves it down
    procs = snapshot_processes()
    pids = [p["pid"] for p in match_pids(svc, procs)]
    if not pids:
        return True, "not running"
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except Exception as e:
            return False, str(e)
    deadline = time.time() + STOP_GRACE_SECONDS
    while time.time() < deadline:
        alive = [p["pid"] for p in match_pids(svc, snapshot_processes())]
        if not alive:
            return True, "stopped"
        time.sleep(0.3)
    # hard kill survivors
    for pid in [p["pid"] for p in match_pids(svc, snapshot_processes())]:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    return True, "killed"


def restart_service(cfg, svc):
    stop_service(cfg, svc, user=False)
    return start_service(cfg, svc)


def toggle_off_flag(cfg, svc):
    path = resolve_off_flag(cfg, svc.get("off_flag"))
    if not path:
        return False, "no off_flag"
    if os.path.exists(path):
        try:
            os.remove(path)
        except Exception as e:
            return False, str(e)
        record(svc["name"], "ON (flag removed)", "dashboard toggle")
        return True, "removed (will start at boot)"
    try:
        open(path, "a").close()
    except Exception as e:
        return False, str(e)
    record(svc["name"], "OFF (flag set)", "dashboard toggle")
    return True, "created (kept off at boot)"


# ---------------------------------------------------------------------------
# Claude tmux sessions + watchdog
# Services come back unless stopped here (flag file). Sessions are remembered in
# sessions.json; if the tmux server itself died (Termux killed), the remembered
# sessions are recreated from their run-<name>.sh. A session ended from here is forgotten.
# ---------------------------------------------------------------------------

SESSIONS_FILE = os.path.join(HERE, "sessions.json")
RUN_DIR = os.path.dirname(HERE)
WATCHDOG_SECONDS = 30
_wd = {"tmux_pid": None}


def tmux_cmd(*args):
    try:
        r = subprocess.run(["tmux", "-S", TMUX_SOCKET] + list(args),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
        return r.returncode, r.stdout
    except Exception as e:
        return 1, str(e)


def live_session_names():
    rc, out = tmux_cmd("list-sessions", "-F", "#S")
    return [l for l in out.splitlines() if l.strip()] if rc == 0 else []


def load_sessions():
    try:
        with open(SESSIONS_FILE) as f:
            return list(json.load(f))
    except Exception:
        return []


def save_sessions(names):
    tmp = SESSIONS_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(sorted(set(names)), f)
    os.replace(tmp, SESSIONS_FILE)


def start_session(name):
    script = os.path.join(RUN_DIR, "run-%s.sh" % name)
    if not os.path.exists(script):
        return False, "no run-%s.sh" % name
    if name not in live_session_names():
        rc, out = tmux_cmd("new-session", "-d", "-s", name, "-x", "200", "-y", "50", script)
        if rc:
            return False, out.strip() or "tmux failed"
    save_sessions(load_sessions() + [name])
    return True, "started"


def stop_session(name):
    tmux_cmd("kill-session", "-t", "=" + name)
    save_sessions([n for n in load_sessions() if n != name])
    return True, "ended"


def tmux_server_pid():
    rc, out = tmux_cmd("display-message", "-p", "#{pid}")
    return out.strip() if rc == 0 and out.strip() else None


# ---------------------------------------------------------------------------
# Night pause: stop services + Claude sessions in a nightly window (owner's timezone,
# config/owner.json),
# bring them back after. quiet.json = {"enabled", "start", "end", "paused_sessions"}.
# While active, <termux home>/quiet.active exists so tg-bridge/phone-up don't restart things.
# ---------------------------------------------------------------------------

QUIET_FILE = os.path.join(HERE, "quiet.json")
# --- chat-orders reply control: who the Google Chat bot answers (paused names in chat-orders-paused.json)
CO_DIR = os.path.dirname(HERE)
CO_PAUSED = os.path.join(CO_DIR, "chat-orders-paused.json")
OTHERS = "Other teammates"


CO_REPLIES = os.path.join(CO_DIR, "chat-orders-replies.json")


def co_config():
    """SENDERS, DMS, SPACES from chat-orders.py (parsed, not imported)."""
    out = {"SENDERS": {}, "DMS": {}, "SPACES": {}}
    try:  # teammate IDs live in people.json since 2026-12-02 (chat-orders.py no longer has literals)
        p = json.load(open(os.path.join(CO_DIR, "config", "people.json")))
        ppl, co = p.get("people", {}), p.get("chat_orders", {})
        out["SPACES"] = dict(co.get("spaces", {}))
        out["SENDERS"] = {ppl[k]["user"]: ppl[k]["name"] for k in co.get("senders", []) if k in ppl}
        out["DMS"] = {ppl[k]["dm"]: ppl[k]["user"] for k in co.get("dms", []) if k in ppl}
    except Exception:
        pass
    return out


def co_senders():
    return list(co_config()["SENDERS"].values()) + [OTHERS]


def co_paused():
    try:
        return list(json.load(open(CO_PAUSED)))
    except Exception:
        return []


def co_settings():
    try:
        return json.load(open(CO_REPLIES))
    except Exception:
        paused = co_paused()
        return {"people": {n: {"dm": n not in paused, "group": n not in paused}
                           for n in co_config()["SENDERS"].values()},
                "groups": {}, "others_group": OTHERS not in paused}


def co_save(r):
    tmp = CO_REPLIES + ".tmp"
    with open(tmp, "w") as f:
        json.dump(r, f, indent=1)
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


QUIET_TZ = config.tz_name()
QUIET_DEFAULT = {"enabled": True, "start": "00:00", "end": "05:30", "paused_sessions": []}


def load_quiet():
    q = dict(QUIET_DEFAULT)
    try:
        with open(QUIET_FILE) as f:
            q.update(json.load(f))
    except Exception:
        pass
    return q


def save_quiet(q):
    tmp = QUIET_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(q, f, indent=2)
    os.replace(tmp, QUIET_FILE)


def _mins(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def quiet_now(q=None):
    q = q or load_quiet()
    if not q.get("enabled"):
        return False
    from datetime import datetime
    from zoneinfo import ZoneInfo
    t = datetime.now(ZoneInfo(QUIET_TZ))
    now = t.hour * 60 + t.minute
    a, b = _mins(q["start"]), _mins(q["end"])
    return a <= now < b if a < b else (now >= a or now < b)


def quiet_marker(cfg):
    return os.path.join(cfg["termux_home"], "quiet.active")


def session_busy(name):
    _, out = tmux_cmd("capture-pane", "-p", "-t", "=" + name)
    return "esc to int" in out


def enter_quiet(cfg, procs):
    """Stop services (no user flag, so they return after) and idle sessions."""
    open(quiet_marker(cfg), "a").close()
    for svc in cfg["services"]:
        if svc.get("protected") or not svc.get("cmd"):
            continue
        if match_pids(svc, procs):
            stop_service(cfg, svc, user=False)
            print("night pause: stopped %s" % svc["name"], flush=True)
    q = load_quiet()
    paused = set(q.get("paused_sessions") or [])
    for n in live_session_names():
        if n in load_sessions() and not session_busy(n):   # a working session finishes first
            tmux_cmd("kill-session", "-t", "=" + n)
            paused.add(n)
            print("night pause: ended session %s" % n, flush=True)
    q["paused_sessions"] = sorted(paused)
    save_quiet(q)


def leave_quiet(cfg):
    try:
        os.remove(quiet_marker(cfg))
    except FileNotFoundError:
        pass
    q = load_quiet()
    for n in q.get("paused_sessions") or []:
        ok, msg = start_session(n)
        print("night pause over: restored session %s (%s)" % (n, msg), flush=True)
    q["paused_sessions"] = []
    save_quiet(q)


def watchdog_once():
    cfg = load_config()
    procs = snapshot_processes()
    if quiet_now():
        enter_quiet(cfg, procs)
        _wd["tmux_pid"] = tmux_server_pid()
        return
    if os.path.exists(quiet_marker(cfg)) or load_quiet().get("paused_sessions"):
        leave_quiet(cfg)
    for svc in cfg["services"]:
        if svc.get("protected") or not svc.get("cmd"):
            continue
        want_off = os.path.exists(svc_flag(cfg, svc)) or _not_needed(svc["name"])  # Not needed: never restarted
        running = bool(match_pids(svc, procs))
        if want_off and running:
            # desired state is OFF (owner stopped it): enforce it
            ok, msg = stop_service(cfg, svc, user=False)
            record(svc["name"], "enforced OFF", "watchdog (%s)" % msg)
            print("watchdog: stopped %s, flagged off (%s)" % (svc["name"], msg), flush=True)
        elif not want_off and not running:
            # desired state is ON: bring it back (crash, Termux kill, phone restart)
            ok, msg = start_service(cfg, svc, user=False)
            record(svc["name"], "enforced ON", "watchdog (%s)" % msg)
            print("watchdog: started %s (%s)" % (svc["name"], msg), flush=True)

    pid = tmux_server_pid()
    live = live_session_names()
    known = load_sessions()
    if pid and pid == _wd["tmux_pid"]:
        # same tmux server: adopt new sessions; ones that vanished were ended on purpose
        paused = set(load_quiet().get("paused_sessions") or [])
        save_sessions([n for n in known if n in live or n in paused] + live)
    elif pid:
        # tmux server is new (first pass, or Termux was killed): bring back remembered sessions
        # ORDER-* workers are never restored (2026-12-01): a restored one is an empty Claude without its
        # order, and chat-orders would send teammates' follow-ups into it. The order board marks it "ended".
        known = [n for n in known if not n.startswith("ORDER-") or n in live]
        for n in known:
            if n not in live:
                ok, msg = start_session(n)
                print("watchdog: restored session %s (%s)" % (n, msg), flush=True)
        save_sessions(known + live_session_names())
    _wd["tmux_pid"] = pid


def watchdog_loop():
    while True:
        try:
            watchdog_once()
        except Exception as e:
            print("watchdog error: %s" % e, flush=True)
        time.sleep(WATCHDOG_SECONDS)


def session_entries():
    live = set(live_session_names())
    out = []
    for n in sorted(set(load_sessions()) | live):
        out.append({"name": "session:" + n, "desc": "Claude session (tmux)", "protected": False,
                    "running": n in live, "pid": None, "pids": [], "uptime": None, "cpu": 0,
                    "mem_pct": 0, "mem_mb": 0, "has_log": False, "has_off_flag": False,
                    "off_at_boot": False, "is_session": True})
    return out


def tail_log(cfg, svc, n=100):
    log = resolve_log(cfg, svc.get("log"))
    if not log:
        return "(no log configured)"
    if not os.path.exists(log):
        return "(log file not found: %s)" % log
    try:
        with open(log, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            block = 8192
            data = b""
            while size > 0 and data.count(b"\n") <= n:
                step = min(block, size)
                size -= step
                f.seek(size)
                data = f.read(step) + data
        text = data.decode("utf-8", "replace")
        lines = text.splitlines()
        return "\n".join(lines[-n:])
    except Exception as e:
        return "(error reading log: %s)" % e


# ---------------------------------------------------------------------------
# system stats
# ---------------------------------------------------------------------------

def system_stats():
    stats = {}
    try:
        la = os.getloadavg()
        stats["load"] = "%.2f %.2f %.2f" % la
    except OSError:
        stats["load"] = "n/a"
    # memory
    try:
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, _, rest = line.partition(":")
                mem[k] = int(rest.split()[0])  # kB
        total = mem.get("MemTotal", 0)
        avail = mem.get("MemAvailable", 0)
        used = total - avail
        stats["mem"] = {
            "used_mb": round(used / 1024.0),
            "total_mb": round(total / 1024.0),
            "pct": round(used * 100.0 / total) if total else 0,
        }
    except Exception:
        stats["mem"] = {"used_mb": 0, "total_mb": 0, "pct": 0}
    # disk
    try:
        import shutil
        du = shutil.disk_usage("/")
        stats["disk"] = {
            "free_gb": round(du.free / 1024.0**3, 1),
            "total_gb": round(du.total / 1024.0**3, 1),
            "pct": round((du.total - du.free) * 100.0 / du.total) if du.total else 0,
        }
    except Exception:
        stats["disk"] = {"free_gb": 0, "total_gb": 0, "pct": 0}
    # tmux sessions (read-only)
    try:
        out = subprocess.run(
            ["tmux", "-S", TMUX_SOCKET, "list-sessions",
             "-F", "#{session_name}|#{session_windows}w|#{?session_attached,attached,detached}"],
            capture_output=True, text=True, timeout=5,
        )
        sess = [l for l in out.stdout.splitlines() if l.strip()]
        stats["tmux"] = sess
    except Exception:
        stats["tmux"] = []
    return stats


def _not_needed(name):
    try:
        import needed
        return needed.off(name)
    except Exception:
        return False


def _quiet(name):
    try:
        import needed
        import groups as _g
        cs = {c["id"]: c.get("status") for c in _g.cached("phone").get("connections") or []}
        return needed.quiet(name, cs)
    except Exception:
        return None


def _needed_summary():
    try:
        import needed
        return needed.summary()
    except Exception:
        return {"connectors": [], "bots": []}


def build_status(cfg):
    procs = snapshot_processes()
    services = []
    for svc in cfg["services"]:
        st = service_state(svc, procs)
        off_path = resolve_off_flag(cfg, svc.get("off_flag"))
        services.append({
            "name": svc["name"],
            "desc": svc.get("desc", ""),
            "protected": bool(svc.get("protected")),
            "has_off_flag": False,  # Stop now keeps it off; Start brings it back
            "off_at_boot": bool(off_path and os.path.exists(off_path)),
            "not_needed": _not_needed(svc["name"]),
            "quiet": _quiet(svc["name"]) if not st.get("running") else None,
            "has_log": bool(svc.get("log")),
            **st,
        })
    services += session_entries()
    q = load_quiet()
    quiet = {"enabled": bool(q.get("enabled")), "start": q["start"], "end": q["end"], "active": quiet_now(q)}
    return {"system": system_stats(), "services": services, "quiet": quiet, "replies": co_status(),
            "lease": lease_status(), "host_uptime_s": host_uptime(), "sync": _sync_summary(), "needed": _needed_summary(),
            "ts": int(time.time())}


def _sync_summary():
    try:
        d = order_sync.summary()
        d["net"] = order_sync.net_type("phone")
        return d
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


def find_service(cfg, name):
    for svc in cfg["services"]:
        if svc["name"] == name:
            return svc
    return None


# ---------------------------------------------------------------------------
# Lease card + Activity (2026-12-02). Lease data comes from the local bot-host cache only (the phone's
# bot-host daemon reads the Chat lease every standby_poll_s), so the card costs no network call.
# take/release run bot-host exactly like services.json starts the bot-host daemon, in the background.
# ---------------------------------------------------------------------------

BOT_DIR = os.path.dirname(HERE)
_job = {"what": None, "started": 0, "done": 0, "rc": None, "out": ""}
_job_lock = threading.Lock()


def _load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def lease_status():
    c = _load_json(os.path.join(BOT_DIR, "bot-host-cache.json"), {})
    conf = {"failover_s": 600, "standby_poll_s": 120}
    conf.update(config.load_json("bot-host", {}))
    now = time.time()
    confirmed = c.get("confirmed") or 0
    beat = None
    if confirmed:
        # standby: "age" = lease age when the daemon last read it; active: confirmed = our own last beat
        beat = int((c.get("age") or 0) + now - confirmed) if c.get("active") != "phone" else int(now - confirmed)
    return {"active": c.get("active"), "seq": c.get("seq"), "read_ago_s": int(now - confirmed) if confirmed else None,
            "beat_age_s": beat, "releasing": (c.get("releasing_until") or 0) > now,
            "failover_s": conf.get("failover_s"), "poll_s": conf.get("standby_poll_s"),
            "auto_take_weekdays": conf.get("auto_take_weekdays", True),
            "job": {"what": _job["what"], "running": bool(_job["what"]) and not _job["done"],
                    "age_s": int(now - _job["started"]) if _job["started"] else None,
                    "rc": _job["rc"], "out": _job["out"][-600:]}}


def lease_cmd(cfg, what):
    svc = find_service(cfg, "bot-host") or {}
    base = list(svc.get("cmd") or ["python3", os.path.join(BOT_DIR, "core", "bot_host.py"), "daemon"])
    cmd = base[:-1] + [what, "phone dashboard"]  # same interpreter + script as the daemon, other command
    env = dict(os.environ)
    env.update(svc.get("env") or {"BOT_HOST": "phone"})
    env["BOT_HOST"] = "phone"
    return cmd, env, svc.get("cwd") or BOT_DIR


def lease_job(cfg, what, dry=False):
    cmd, env, cwd = lease_cmd(cfg, what)
    if dry:
        return True, "dry run, would run in the background: cd %s && BOT_HOST=%s %s" % (cwd, env["BOT_HOST"],
                                                                                         " ".join(cmd))
    with _job_lock:
        if _job["what"] and not _job["done"]:
            return False, "already running: %s" % _job["what"]
        _job.update(what=what, started=time.time(), done=0, rc=None, out="")

    def work():
        try:
            r = subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                               timeout=400)
            rc, out = r.returncode, (r.stdout + r.stderr).strip()
        except Exception as e:
            rc, out = 1, str(e)
        _job.update(rc=rc, out=out, done=time.time())
        record("bot-host", "%s rc=%s" % (what, rc), "dashboard lease card")

    threading.Thread(target=work, daemon=True).start()
    return True, ("making the PHONE active ..." if what == "take" else "handing over to the LAPTOP ...") + \
        " this can take a few minutes; watch the lease card"


def act_cfg():
    return {"host": "phone", "bot_dir": BOT_DIR, "log_dir": load_config()["termux_home"],
            "tmux": ["tmux", "-S", TMUX_SOCKET], "history": HISTORY}


# ---------------------------------------------------------------------------
# 2026-12-04: while the LAPTOP holds the lease, Needs you / Conversations / Activity show the laptop's data.
# One ssh+curl to the laptop dashboard per browser refresh (only when the page asks; no polling, no daemon),
# cached REMOTE_TTL s so two tabs share it. Actions on laptop cards are forwarded the same way, the JSON body
# on stdin (never in the shell string). Replies come back gzipped: laptop->phone is slow (25 KB plain 16 s, gzip 3.5 s). Ssh alias `laptop` (proot ~/.ssh/config), 10 s connect, 20 s total.
# ---------------------------------------------------------------------------
REMOTE_TTL = 20
REMOTE_SWR = 120  # serve a laptop copy younger than this while it refreshes in the background
_remote = {"ts": 0, "data": None, "ok_ts": 0, "busy": False}
_remote_lock = threading.Lock()


# Phone -> laptop over a slow link (e.g. a relayed VPN path): a fresh ssh per call costs seconds of handshake. Keep ONE
# `ssh -N -L <TUNNEL_PORT>:127.0.0.1:8899 laptop` open and send plain HTTP (gzip) through it. The per-call ssh below
# stays as the fallback. LAPTOP_TUNNEL=0 turns the tunnel off; LAPTOP_TUNNEL_PORT picks the local port.
TUNNEL_PORT = int(os.environ.get("LAPTOP_TUNNEL_PORT", "18899"))
_tun = {"proc": None, "last_try": 0.0}
_tun_lock = threading.Lock()


def _tunnel_up():
    """True when the local tunnel port answers; otherwise (re)start the tunnel in the background (max 1 try / 30 s)."""
    import socket
    try:
        socket.create_connection(("127.0.0.1", TUNNEL_PORT), 0.5).close()
        return True
    except OSError:
        pass
    with _tun_lock:
        p = _tun["proc"]
        if (p is None or p.poll() is not None) and time.time() - _tun["last_try"] > 30:
            _tun["last_try"] = time.time()
            try:
                _tun["proc"] = subprocess.Popen(
                    ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "ExitOnForwardFailure=yes",
                     "-o", "ServerAliveInterval=20", "-o", "ServerAliveCountMax=3", "-N",
                     "-L", "127.0.0.1:%d:127.0.0.1:8899" % TUNNEL_PORT, "laptop"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True)
            except Exception:
                pass
    return False


def _tunnel_call(path, body, timeout=20):
    """(obj, error, sent). sent=False means the request never reached the laptop, so the ssh fallback is safe."""
    import urllib.request
    import urllib.error
    hdr = {"X-Dash": "1", "Accept-Encoding": "gzip"}
    data = None
    if body is not None:
        hdr["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (TUNNEL_PORT, path), data=data, headers=hdr,
                                 method="POST" if body is not None else "GET")
    try:
        r = urllib.request.urlopen(req, timeout=min(timeout, 15))
    except urllib.error.HTTPError as e:
        r = e
    except urllib.error.URLError as e:
        refused = isinstance(getattr(e, "reason", None), (ConnectionRefusedError, ConnectionResetError))
        return None, "tunnel: %s" % str(e)[:120], not refused
    except Exception as e:
        return None, "tunnel: %s" % str(e)[:120], True
    try:
        raw = r.read()
        if (r.headers.get("Content-Encoding") or "") == "gzip":
            raw = gzip.decompress(raw)
        out = raw.decode("utf-8", "replace")
    except Exception as e:
        return None, "tunnel read: %s" % str(e)[:120], True
    if not out.strip():
        return None, "tunnel: empty reply", True
    try:
        return json.loads(out), None, True
    except ValueError:
        return None, "bad reply: " + out[:120], True


def laptop_call(path, body=None):
    """GET (body None) or POST /api/action on the laptop dashboard. Returns (obj, error)."""
    if os.environ.get("LAPTOP_TUNNEL", "1") != "0" and _tunnel_up():
        obj, err, sent = _tunnel_call(path, body)
        if obj is not None or (sent and body is not None):
            return obj, err  # a POST that reached the laptop is never repeated over ssh
    url = shlex.quote("http://127.0.0.1:8899" + path)
    if body is None:
        rcmd = "curl -s -m 15 -H X-Dash:1 " + url + " | gzip -c"
        data = None
    else:
        rcmd = "curl -s -m 15 -X POST -H X-Dash:1 -H Content-Type:application/json --data-binary @- " + url + " | gzip -c"
        data = json.dumps(body)
    try:
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "laptop", rcmd],
                           input=(data or "").encode(), capture_output=True, timeout=20)
    except Exception as e:
        return None, "ssh: %s" % str(e)[:120]
    err = r.stderr.decode("utf-8", "replace").strip()[-120:]
    try:
        out = gzip.decompress(r.stdout).decode("utf-8", "replace") if r.stdout else ""
    except Exception:
        out = ""
    if r.returncode != 0 or not out.strip():
        return None, "ssh rc=%s %s" % (r.returncode, err)
    try:
        return json.loads(out), None
    except ValueError:
        return None, "bad reply: " + out[:120]


_peer_groups = {"t": 0, "v": None, "lock": threading.Lock()}


def peer_groups():
    """The laptop's /api/groups (one ssh call, cached 60 s; failures cached 30 s)."""
    with _peer_groups["lock"]:
        if _peer_groups["v"] is None or time.time() - _peer_groups["t"] > 60:
            d, err = laptop_call("/api/groups")
            _peer_groups["v"] = d if d is not None else {"error": err or "laptop unreachable"}
            _peer_groups["t"] = time.time() if d is not None else time.time() - 30
        return _peer_groups["v"]


def laptop_active():
    try:
        return lease_status().get("active") == "laptop"
    except Exception:
        return False


# activity.build() can take seconds on a small host (e.g. a phone), and it ran on every refresh, after the laptop
# fetch. Now the last build is served at once and rebuilt in the background (stale-while-revalidate): fresh
# < LOCAL_FRESH s, reused up to LOCAL_MAX s while a rebuild runs, built synchronously only when older or missing.
# Any POST marks it stale so a button press shows on the next refresh.
LOCAL_FRESH, LOCAL_MAX = 6, 90
_loc = {"data": None, "ts": 0.0, "busy": False, "dirty": False}
_loc_lock = threading.Lock()


def _loc_rebuild():
    try:
        d = activity.build(act_cfg())
        with _loc_lock:
            _loc.update(data=json.dumps(d), ts=time.time())
    finally:
        with _loc_lock:
            _loc["busy"] = False


def _loc_kick():
    """Start a background rebuild unless one runs or the copy is fresh."""
    with _loc_lock:
        if _loc["busy"] or (_loc["data"] and not _loc["dirty"] and time.time() - _loc["ts"] < LOCAL_FRESH):
            return
        _loc["busy"], _loc["dirty"] = True, False
    threading.Thread(target=_loc_rebuild, daemon=True).start()


def local_activity():
    """This host's activity list, from the cache when possible (a fresh copy for the caller to change)."""
    with _loc_lock:
        dirty = _loc["dirty"]  # read before the kick clears it: after a button press, wait for the new build
    _loc_kick()
    with _loc_lock:
        raw, age = _loc["data"], time.time() - _loc["ts"]
    if raw is None or age > LOCAL_MAX or dirty:
        raw = None
        deadline = time.time() + 20
        while time.time() < deadline:  # wait for the running build
            with _loc_lock:
                if not _loc["busy"] and _loc["data"] is not None:
                    raw = _loc["data"]
                    break
            time.sleep(0.1)
        if raw is None:
            return activity.build(act_cfg())
    return json.loads(raw)


def local_reset():
    with _loc_lock:
        _loc["dirty"] = True


def _remote_fetch():
    """Fetch the laptop's local list into _remote (callers hold no lock; one fetch at a time via _remote["busy"])."""
    try:
        d, err = laptop_call("/api/activity?local=1")
        now = time.time()
        with _remote_lock:
            _remote["ts"] = now
            if d is not None and not d.get("error"):
                _remote.update(data=d, ok_ts=now, err=None)
            else:
                _remote["err"] = err or (d or {}).get("error") or "?"
    finally:
        with _remote_lock:
            _remote["busy"] = False


def remote_activity():
    """2026-12-04: the SAME list on both dashboards: the active host's items + the standby host's still-live
    sessions. The laptop's part is its local-only build (/api/activity?local=1, so nothing loops back), fetched on
    page refresh only and cached REMOTE_TTL s. With a laptop copy younger than REMOTE_SWR s it is served at once and
    refreshed in the background (the page polls); the request waits only after a button press (remote_reset) or
    with no recent copy. The local build runs in parallel."""
    _loc_kick()
    now = time.time()
    wait = False
    with _remote_lock:
        if (_remote["data"] is None or now - _remote["ts"] >= REMOTE_TTL) and not _remote.get("busy"):
            have = _remote["data"] is not None and _remote["ts"] != 0 and now - (_remote["ok_ts"] or 0) < REMOTE_SWR
            _remote["busy"] = True
            wait = not have
            if have:
                threading.Thread(target=_remote_fetch, daemon=True).start()
        elif _remote.get("busy") and (_remote["data"] is None or _remote["ts"] == 0):
            wait = None  # another request is fetching and we have nothing usable: wait for it below
    if wait:
        _remote_fetch()
    elif wait is None:
        deadline = time.time() + 20
        while time.time() < deadline:
            with _remote_lock:
                if not _remote.get("busy"):
                    break
            time.sleep(0.1)
    with _remote_lock:
        d, err, ok_ts = _remote["data"], _remote.get("err"), _remote["ok_ts"]
    loc = local_activity()
    la = laptop_active()
    meta = {"remote": "laptop", "remote_role": "active" if la else "standby", "remote_ts": int(ok_ts) if ok_ts else None}
    if err:
        meta["remote_error"] = "laptop unreachable (last data %s)" % (
            time.strftime("%H:%M", time.localtime(ok_ts)) if ok_ts else "none")
    if d is None:  # 2026-12-07: the laptop never answered: its orders from the synced copy
        d = activity.peer_cards(act_cfg(), "laptop")
        meta["remote_synced"] = True
    if la:
        return activity.combine(d, loc, meta)
    return activity.combine(loc, d, meta)


def remote_reset():
    with _remote_lock:
        _remote["ts"] = 0


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

# 2026-12-04: the page is dashboard/ui.py, shared with the laptop dashboard (same template/CSS/JS)
PAGE = ui.page("phone", pwa.HEAD)  # 2026-12-07: installable PWA (dashboard/pwa.py)


def manifest_json(token):
    return pwa.manifest(token)


class Handler(BaseHTTPRequestHandler):
    server_version = "PhoneDash/1.0"

    def log_message(self, *a):
        pass  # quiet

    # -- auth -------------------------------------------------------------
    def _token_from_request(self, qs):
        t = qs.get("t", [None])[0]
        if t:
            return t, True
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        if "dash_token" in cookie:
            return cookie["dash_token"].value, False
        return None, False

    def _authed(self, qs):
        tok, from_query = self._token_from_request(qs)
        return bool(tok) and hmac.compare_digest(str(tok), TOKEN), from_query

    def _deny(self):
        self._send(403, "text/plain; charset=utf-8", b"403 denied\n")

    # -- send helpers -----------------------------------------------------
    def _send(self, code, ctype, body, extra_headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, "application/json; charset=utf-8",
                   json.dumps(obj).encode("utf-8"))

    # -- routing ----------------------------------------------------------
    def do_GET(self):
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        path = u.path
        ok, from_query = self._authed(qs)

        if path == "/":
            if not ok:
                self._deny()
                return
            extra = {}
            if from_query:
                extra["Set-Cookie"] = ("dash_token=%s; Path=/; SameSite=Strict; Max-Age=31536000"
                                       % TOKEN)
            self._send(200, "text/html; charset=utf-8", PAGE, extra)
            return

        asset = pwa.static(path)  # sw.js, offline page, icons: public, no token inside
        if asset:
            self._send(200, asset[0], asset[1])
            return

        if path == "/manifest.webmanifest":
            if not ok:
                self._deny()
                return
            self._send(200, "application/manifest+json", manifest_json(TOKEN))
            return


        if path == "/api/status":
            if not ok:
                self._deny()
                return
            try:
                self._json(build_status(load_config()))
            except Exception as e:
                self._json({"error": str(e)}, 500)
            return

        if path == "/api/push":  # 2026-12-07 Web Push: public key + state
            if not ok:
                self._deny()
                return
            self._json(pushsrv.info("phone"))
            return

        if path.startswith("/shots/"):  # 2026-12-07: screenshots a worker shows in its chat (orders/shots/)
            f = path[len("/shots/"):]
            fp = os.path.join(BOT_DIR, "orders", "shots", f)
            if not ok:
                self._deny()
                return
            import media  # 2026-12-29: also audio, video and JSON (dashboard/media.py)
            if not media.ok_name(f):
                self._send(404, "text/plain", b"not found\n")
                return
            if not os.path.isfile(fp):  # a laptop worker's screenshot: fetch it once over ssh and keep a copy
                try:
                    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", "laptop",
                                        "cat " + LAPTOP_REPO + "/orders/shots/" + f], capture_output=True,
                                       timeout=media.fetch_timeout(f))
                    if r.returncode == 0 and r.stdout:
                        os.makedirs(os.path.dirname(fp), exist_ok=True)
                        open(fp, "wb").write(r.stdout)
                except Exception:
                    pass
            if not os.path.isfile(fp):
                self._send(404, "text/plain", b"not found\n")
                return
            media.respond(self, fp, f)
            return

        if path == "/api/schedules":  # 2026-12-07: scheduled orders (core/schedules.py)
            if not ok:
                self._deny()
                return
            self._json(schedules.view())
            return

        if path == "/api/workdirs":  # where workers start (core/workdirs.py)
            if not ok:
                self._deny()
                return
            import workdirs
            self._json(workdirs.view())
            return

        if path == "/api/stats":  # autonomy stats of this host + the other computer's synced copy (dashboard/stats.py)
            if not ok:
                self._deny()
                return
            try:
                self._json(stats.cached(act_cfg(), force=bool(qs.get("force"))))
            except Exception as e:
                self._json({"error": str(e)}, 500)
            return
        if path == "/api/safety":  # worker safety profiles (core/safety.py)
            if not ok:
                self._deny()
                return
            import safety
            self._json(safety.view())
            return

        if path == "/api/perms":  # 2026-12-07: teammate permission switches per org (core/perms.py)
            if not ok:
                self._deny()
                return
            self._json(perms.view())
            return

        if path == "/api/lessons":  # 2026-12-08: self-learning knowledge base (core/lessons.py)
            if not ok:
                self._deny()
                return
            self._json(lessons.view())
            return

        if path == "/api/pins":  # pinned messages (core/pins.py), this host's copy
            if not ok:
                self._deny()
                return
            self._json(pins.view())
            return

        if path == "/api/groups":  # 2026-12-05: read only, this host's own view
            if not ok:
                self._deny()
                return
            if qs.get("peer"):  # 2026-12-07 ui2: the OTHER host's view (the radar shows the active host's logins); cached 60 s
                self._json(peer_groups())
                return
            try:
                self._json(groups.cached("phone"))
            except Exception as e:
                self._json({"error": str(e)}, 500)
            return

        if path == "/api/person":
            if not ok:
                self._deny()
                return
            try:
                items = activity.parse_person_items(qs.get("items", [""])[0])
                thr = qs.get("thread", ["0"])[0] == "1"
                mine = [i for i in items if i[1] != "laptop"]
                other = [i for i in items if i[1] == "laptop"]
                res = activity.person(act_cfg(), mine, thr)["items"] if mine else {}
                if other:  # 2026-12-07 ui2: ENDED orders from the synced copy at once; ssh only for live ones / missing copies
                    syn, other = activity.person_split(act_cfg(), "laptop", other, _remote["data"])
                    if syn:
                        sres = activity.person(activity.peer_cfg(act_cfg(), "laptop"), syn, thr)["items"]
                        for n, _, _ in syn:
                            res[n + "@laptop"] = sres.get(n) or {"chat": {"error": "not in the synced copy"}}
                if other:
                    q = "/api/person?thread=%s&items=%s" % ("1" if thr else "0", ",".join("%s@:%s" % (n, a) for n, _, a in other))
                    d, err = laptop_call(q)
                    if d is None:  # 2026-12-07: the synced copy of the laptop's orders
                        try:
                            sy = activity.person(activity.peer_cfg(act_cfg(), "laptop"), other, thr)["items"]
                        except Exception:
                            sy = {}
                    for n, _, _ in other:
                        res[n + "@laptop"] = (d or {}).get("items", {}).get(n) or (sy.get(n) if d is None else None) or \
                            {"chat": {"error": "laptop unreachable: " + str(err)}}
                self._json({"items": res})
            except Exception as e:
                self._json({"error": str(e)}, 500)
            return

        if path in ("/api/chat", "/api/chat/thread"):
            if not ok:
                self._deny()
                return
            try:
                nm, after, since = qs.get("name", [""])[0], qs.get("after", [""])[0], qs.get("since", ["0"])[0]
                if not activity.SAFE.match(nm) or not re.match(r"^[A-Za-z0-9.-]{0,80}$", after) or not since.isdigit():
                    self._json({"error": "bad request"})
                elif qs.get("host", [""])[0] == "laptop":
                    d, err = laptop_call("%s?name=%s&after=%s&since=%s&limit=%s" % (path, nm, after, since, re.sub(r"\D", "", (qs.get("limit") or ["80"])[0])[:4] or "80"))
                    if d is None and path == "/api/chat":  # 2026-12-07: the synced copy
                        self._json(activity.chat_synced(act_cfg(), "laptop", nm, after or None))
                    else:
                        if d is not None and path == "/api/chat":  # 2026-12-10: no stale stuck card in the cached list
                            activity.patch_stuck(_remote["data"], nm, d)
                        self._json(d if d is not None else {"error": "laptop unreachable: " + err})
                elif path == "/api/chat":
                    self._json(activity.chat(act_cfg(), nm, after or None, limit=max(20, min(3000, int(re.sub(r"\D", "", (qs.get("limit") or ["80"])[0])[:4] or 80)))))
                else:
                    self._json(activity.chat_thread_cached(act_cfg(), nm, int(since)))
            except Exception as e:
                self._json({"error": str(e)}, 500)
            return

        if path in ("/api/activity", "/api/activity/detail", "/api/activity/pane"):
            if not ok:
                self._deny()
                return
            try:
                fwd = qs.get("host", [""])[0] == "laptop"
                if path == "/api/activity":
                    self._json(activity.slim(local_activity() if qs.get("local") else remote_activity()))
                elif fwd:  # a laptop card: detail / pane from the laptop (click-only)
                    nm, kd = qs.get("name", [""])[0], qs.get("kind", [""])[0]
                    if not activity.SAFE.match(nm) or (kd and not activity.SAFE.match(kd)):
                        self._json({"error": "bad name"})
                    else:
                        q = "/api/activity/pane?name=" + nm if path.endswith("/pane") else \
                            "/api/activity/detail?kind=%s&name=%s" % (kd, nm)
                        d, err = laptop_call(q)
                        self._json(d if d is not None else {"error": "laptop unreachable: " + err})
                elif path == "/api/activity/pane":
                    self._json(activity.pane(act_cfg(), qs.get("name", [""])[0]))
                else:
                    self._json(activity.detail(act_cfg(), qs.get("kind", [""])[0], qs.get("name", [""])[0]))
            except Exception as e:
                self._json({"error": str(e)}, 500)
            return

        if path == "/api/logs":
            if not ok:
                self._deny()
                return
            cfg = load_config()
            name = qs.get("name", [""])[0]
            if name and name.startswith("session:"):
                sname = name.split(":", 1)[1]
                if action == "start":
                    ok2, msg = start_session(sname)
                elif action == "stop":
                    ok2, msg = stop_session(sname)
                elif action == "restart":
                    stop_session(sname)
                    ok2, msg = start_session(sname)
                else:
                    ok2, msg = False, "unknown action"
                self._json({"ok": ok2, "msg": msg})
                return

            svc = find_service(cfg, name)
            if not svc:
                self._send(404, "text/plain; charset=utf-8", b"unknown service")
                return
            self._send(200, "text/plain; charset=utf-8", tail_log(cfg, svc))
            return

        self._send(404, "text/plain; charset=utf-8", b"not found")

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        local_reset()  # a button press shows on the next list refresh
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        ok, _ = self._authed(qs)
        if not ok:
            self._deny()
            return
        if u.path != "/api/action":
            self._send(404, "text/plain; charset=utf-8", b"not found")
            return
        length = int(self.headers.get("Content-Length", "0") or "0")
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            self._json({"ok": False, "msg": "bad json"}, 400)
            return

        cfg = load_config()
        action = body.get("action", "")
        name = body.get("name")

        try:
            handled, ok2, msg = pushsrv.action("phone", body)
            if handled:
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "schedule_set":  # 2026-12-07: pause/resume, mirrored to the laptop
                ok2, msg = schedules.set_enabled(str(body.get("id", "")), bool(body.get("on")))
                if ok2 and not body.get("mirror"):
                    threading.Thread(target=laptop_call, args=("/api/action", dict(body, mirror=1)), daemon=True).start()
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "schedule_run":  # 2026-12-07: "Run now" on this host
                ok2, msg, _ = schedules.fire(str(body.get("id", "")), "run now from the phone dashboard")
                self._json({"ok": ok2, "msg": msg})
                return
            if action in ("remote_set", "remote_test"):  # remote machine settings (core/remote.py)
                import remote
                if action == "remote_test":
                    ok2, msg = remote.test({k: v for k, v in body.items() if k != "action"})
                else:
                    ok2, msg = remote.save(body)
                    if ok2 and not body.get("mirror"):
                        threading.Thread(target=laptop_call, args=("/api/action", dict(body, mirror=1)), daemon=True).start()
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "needed_set":  # "Not needed" / "Enable": this host's config + .off flags, no mirror
                import needed
                want = bool(body.get("needed"))
                ok2, msg, ids = needed.set_needed(str(body.get("id") or body.get("name") or ""), want)
                if ok2:
                    for i in ids:
                        for svc in cfg["services"]:
                            if needed.canon(svc["name"]) != i or svc.get("protected"):
                                continue
                            flag = svc_flag(cfg, svc)
                            if not want and flag and not os.path.exists(flag):
                                stop_service(cfg, svc)  # keeps it off: the watchdog never restarts a flagged one
                            elif want and flag and os.path.exists(flag):
                                start_service(cfg, svc)
                    try:
                        import groups as _g
                        _g.invalidate()
                    except Exception:
                        pass
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "workdir_remove":  # Settings > Projects (core/workdirs.py), this computer only
                import workdirs
                ok2, msg = workdirs.remove(body.get("index"))
                self._json({"ok": ok2, "msg": msg})
                return
            if action in ("safety_set", "safety_test", "safety_gate", "conn_set"):
                if action == "conn_set":  # connection alias + poll interval, mirrored to the laptop
                    import conns
                    ok2, msg = conns.save(body)
                elif action == "safety_test":  # Settings > Safety (core/safety.py)
                    import safety
                    ok2, msg = safety.test_sandbox(str(body.get("profile") or "teammate"), body.get("data"))
                elif action == "safety_gate":  # this host's sessions only
                    import safety
                    sname = str(body.get("name", ""))
                    ok2, msg = safety.gate_close(sname) if body.get("close") else safety.gate_open(sname)
                else:
                    import safety
                    ok2, msg = safety.save(body)
                if ok2 and action in ("safety_set", "conn_set"):
                    try:
                        import groups as _g
                        _g.invalidate()
                    except Exception:
                        pass
                    if not body.get("mirror"):
                        threading.Thread(target=laptop_call, args=("/api/action", dict(body, mirror=1)), daemon=True).start()
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "brand_set":  # 2026-12-10: customisable title, mirrored to the laptop
                import brand
                ok2, msg = brand.save(body)
                if ok2:
                    global PAGE
                    PAGE = ui.page("phone", pwa.HEAD)
                if ok2 and not body.get("mirror"):
                    threading.Thread(target=laptop_call, args=("/api/action", dict(body, mirror=1)), daemon=True).start()
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "perm_set":  # 2026-12-07: written here, mirrored to the laptop at once
                ok2, msg = perms.apply(body)
                if ok2 and not body.get("mirror"):
                    threading.Thread(target=laptop_call, args=("/api/action", dict(body, mirror=1)), daemon=True).start()
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "reply_set":
                kind, who, on = str(body.get("kind", "")), str(body.get("who", "")), bool(body.get("on"))
                c, r = co_config(), co_settings()
                if kind in ("dm", "group") and who in c["SENDERS"].values():
                    p = r.setdefault("people", {}).setdefault(who, {"dm": True, "group": True})
                    if kind == "group" and p.get("dm", True):
                        self._json({"ok": False, "msg": "DM reply is on, so group @mentions stay on"})
                        return
                    p[kind] = on
                    label = who + (" DM" if kind == "dm" else " group @mentions")
                elif kind == "space" and who in c["SPACES"]:
                    r.setdefault("groups", {})[who] = on
                    label = "group " + c["SPACES"][who]
                elif kind == "others":
                    r["others_group"] = on
                    label = "other teammates (group @mentions)"
                else:
                    self._json({"ok": False, "msg": "unknown switch"})
                    return
                co_save(r)
                record("chat-orders", ("replies ON: " if on else "replies OFF: ") + label, "dashboard")
                self._json({"ok": True, "msg": ("on: " if on else "off: ") + label})
                return
            if action == "worker_request":
                # 2026-12-04: "Continue" / "New task". Runs on the active host: while the laptop is active the
                # request goes to the laptop (a phone card's context is built here and sent along).
                what = " ".join(str(body.get("text") or "").split())[:80]
                if laptop_active():
                    fb = {k: body[k] for k in ("action", "text", "from", "chat_reply", "label", "cwd") if k in body}
                    if body.get("from") and body.get("host") != "laptop":
                        ctx = activity.worker_context(act_cfg(), str(body["from"]))
                        if not ctx:
                            self._json({"ok": False, "msg": "%s is not on the phone's order board" % body["from"]})
                            return
                        fb["context"] = ctx
                    d, err = laptop_call("/api/action", fb)
                    remote_reset()
                    d = d if d is not None else {"ok": False, "msg": "laptop unreachable: " + err}
                else:
                    ok2, msg, wname = activity.worker_request(act_cfg(), body)
                    d = {"ok": ok2, "msg": msg, "name": wname, "host": "phone"}
                record(str(body.get("from") or "new-task"), "worker request %s %s | %s" % (
                    "ok" if d.get("ok") else "FAILED", str(d.get("msg"))[:50], what), "dashboard")
                self._json(d)
                return
            if action in ("session_send", "needs_clear", "chat_post", "session_resume", "order_rename", "msg_delete", "order_archive", "order_delete") and body.get("host") == "laptop":
                # 2026-12-04: a laptop card: the laptop types it / stores the dismissal (and logs it there)
                fb = {k: body[k] for k in ("action", "name", "text", "key", "title", "id", "msg", "bypass", "stuck", "on", "transcript",
                                                    "force", "again") if k in body}
                d, err = laptop_call("/api/action", fb)
                if d is None and action == "session_resume":
                    # 2026-12-07: the laptop is unreachable: move the order here from the synced copy and resume it
                    sname = str(body.get("name", ""))
                    ok2, msg = activity.resume_synced(act_cfg(), "laptop", sname, str(body.get("text") or "")[:8000] or None)
                    record(sname, "resumed here from the synced copy" if ok2 else "synced resume FAILED (" + msg[:80] + ")",
                           "dashboard")
                    self._json({"ok": ok2, "msg": msg, "host": "phone" if ok2 else "laptop"})
                    return
                if action == "needs_clear" and d and d.get("ok"):
                    with _remote_lock:  # 2026-12-07: gone at once, not after the 20 s laptop cache
                        activity.drop_need(_remote["data"], str(body.get("name", "")))
                if action == "order_rename" and d and d.get("ok"):
                    with _remote_lock:  # names2: shown at once, not after the 20 s laptop cache
                        activity.set_label_cached(_remote["data"], str(body.get("name", "")), "laptop", d.get("label") or "")
                    record(str(body.get("name", "")), "order_rename -> laptop ok", "dashboard")
                    self._json(d)
                    return
                remote_reset()
                record(str(body.get("name", "")), "%s -> laptop %s" % (action, "ok" if d and d.get("ok") else "FAILED"),
                       "dashboard")
                self._json(d if d is not None else {"ok": False, "msg": "laptop unreachable: " + err})
                return
            if action == "session_resume":
                sname = str(body.get("name", ""))
                byp = body.get("bypass") is True  # 2026-12-10: "Allow everything for this chat" (owner's own chats)
                ok2, msg = activity.resume(act_cfg(), sname, str(body.get("text") or "")[:8000] or None, bypass=byp)
                record(sname, ("restarted in bypass mode (same conversation)" if byp else "resumed (same conversation)") if ok2
                       else "resume FAILED (" + msg[:80] + ")", "dashboard")
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "chat_post":
                sname = str(body.get("name", ""))
                ok2, msg = activity.post_to_chat(act_cfg(), sname, body.get("text"))
                record(sname, ("chat post " if ok2 else "chat post FAILED ") + " ".join(str(body.get("text") or "").split())[:60],
                       "dashboard")
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "lesson":  # 2026-12-08: knowledge base edit, mirrored to the laptop (upsert by id)
                ok2, msg, x = lessons.handle(body)
                if ok2 and x and not body.get("mirror"):
                    threading.Thread(target=laptop_call, args=("/api/action", {"action": "lesson", "op": "put", "lesson": x,
                                                                            "mirror": 1}), daemon=True).start()
                record("lessons", "%s %s: %s" % (body.get("op"), "ok" if ok2 else "FAILED " + msg, ((x or {}).get("text") or "")[:60]),
                       "dashboard")
                self._json({"ok": ok2, "msg": msg, "lesson": x})
                return
            if action == "pin":  # pin / retitle / unpin a chat message, mirrored to the laptop (put / unpin by id)
                ok2, msg, x, mb = pins.handle(body)
                if ok2 and mb and not body.get("mirror"):
                    threading.Thread(target=laptop_call, args=("/api/action", dict(mb, mirror=1)), daemon=True).start()
                record("pins", "%s %s: %s" % (body.get("op"), "ok" if ok2 else "FAILED " + msg, (x or {}).get("id") or ""),
                       "dashboard")
                self._json({"ok": ok2, "msg": msg, "pin": x})
                return
            if action == "seen_mark":  # 2026-12-07 ui2: chat list read state, mirrored to the laptop (best effort)
                ok2, msg = activity.seen_mark(act_cfg(), body.get("items"))
                if ok2 and not body.get("mirror"):
                    threading.Thread(target=laptop_call, args=("/api/action", {"action": "seen_mark", "items": body.get("items"),
                                                                            "mirror": 1}), daemon=True).start()
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "order_archive":  # 2026-12-10: Archive / Unarchive a chat (hidden, everything kept)
                sname = str(body.get("name", ""))
                ok2, msg = activity.archive_order(act_cfg(), sname, body.get("on") is not False)
                record(sname, msg if ok2 else "archive FAILED (" + msg[:60] + ")", "dashboard")
                self._json({"ok": ok2, "msg": msg, "host": "phone"})
                return
            if action == "order_delete":  # 2026-12-10: Delete a chat
                sname = str(body.get("name", ""))
                ok2, msg, ex = activity.delete_order(act_cfg(), sname, transcript=body.get("transcript") is True,
                                                     force=body.get("force") is True)
                record(sname, msg if ok2 else "delete FAILED (" + msg[:60] + ")", "dashboard")
                self._json(dict(ex, ok=ok2, msg=msg, host="phone"))
                return
            if action == "order_rename":
                # names2: "Owner (Name)": name / rename / un-name an order or session of this host
                sname = str(body.get("name", ""))
                ok2, msg, lab = activity.set_label(act_cfg(), sname, body.get("title"))
                record(sname, ("renamed: " + (lab or "(name removed)")) if ok2 else "rename FAILED (" + msg[:60] + ")", "dashboard")
                self._json({"ok": ok2, "msg": msg, "label": lab, "host": "phone"})
                return
            if action == "msg_delete":  # the owner deletes one of their own messages (Chat: really deleted)
                sname = str(body.get("name", ""))
                ok2, msg = activity.delete_message(act_cfg(), sname, body)
                record(sname, ("deleted msg: " if ok2 else "delete FAILED: ") + msg[:80], "dashboard")
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "needs_clear":
                sname = str(body.get("name", ""))
                ok2, msg = activity.dismiss(act_cfg(), sname)
                record(sname, "needs-you cleared" if ok2 else "clear FAILED", "dashboard")
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "session_send":
                # 2026-12-02 attn: the owner's answer from the Needs-you card, typed into that Claude session
                sname = str(body.get("name", ""))
                key = body.get("key")
                ok2, msg = activity.send_to_session(act_cfg(), sname, text=body.get("text"), key=key, ask=body.get("ask"),
                                                   stuck_choice=body.get("stuck") if isinstance(body.get("stuck"), dict) else None)
                what = "answered a question" if body.get("ask") else ("stuck screen: " + str((body.get("stuck") or {}).get("label") or "typed answer")[:60]) if isinstance(body.get("stuck"), dict) else ("key " + str(key)) if key is not None else ("text: " + " ".join(str(body.get("text") or "").split())[:100])
                record(sname, ("sent " if ok2 else "send FAILED ") + what + ("" if ok2 else " (" + msg[:80] + ")"),
                       "dashboard reply")
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "quiet_set":
                q = load_quiet()
                if "enabled" in body:
                    q["enabled"] = bool(body["enabled"])
                for k in ("start", "end"):
                    if k in body:
                        v = str(body[k])
                        _mins(v)  # validates HH:MM
                        q[k] = v
                save_quiet(q)
                self._json({"ok": True, "msg": "night pause saved"})
                return
            if action == "auto_take":
                on = bool(body.get("on"))
                d, err = laptop_call("/api/action", {"action": "auto_take", "on": on})
                if d and d.get("ok"):
                    try:
                        config.save_local("bot-host", {"auto_take_weekdays": on})  # phone copy, gitignored
                    except Exception:
                        pass
                self._json(d if d is not None else {"ok": False, "msg": "laptop unreachable (the rule runs there): " + err})
                return
            if action in ("take", "release"):
                ok2, msg = lease_job(cfg, action, bool(body.get("dry")))
                self._json({"ok": ok2, "msg": msg})
                return
            if action == "start_all":
                results = []
                for svc in cfg["services"]:
                    if svc.get("protected"):
                        continue
                    ok2, msg = start_service(cfg, svc)
                    results.append([svc["name"], ok2, msg])
                self._json({"ok": True, "msg": "start all", "results": results})
                return
            if action == "stop_all":
                results = []
                for svc in cfg["services"]:
                    if svc.get("protected"):
                        continue
                    ok2, msg = stop_service(cfg, svc)
                    results.append([svc["name"], ok2, msg])
                self._json({"ok": True, "msg": "stop all", "results": results})
                return

            svc = find_service(cfg, name)
            if not svc:
                self._json({"ok": False, "msg": "unknown service"}, 404)
                return
            if svc.get("protected"):
                self._json({"ok": False, "msg": "protected (view only)"}, 403)
                return

            if action == "start":
                ok2, msg = start_service(cfg, svc)
            elif action == "stop":
                ok2, msg = stop_service(cfg, svc)
            elif action == "restart":
                ok2, msg = restart_service(cfg, svc)
            elif action == "toggle_off":
                ok2, msg = toggle_off_flag(cfg, svc)
            else:
                ok2, msg = False, "unknown action"
            self._json({"ok": ok2, "msg": msg})
        except Exception as e:
            self._json({"ok": False, "msg": str(e)}, 500)


def _push_collect():
    """Needs-you items for the push notifier: this host's build + the laptop's cached part (no extra ssh)."""
    loc = local_activity()  # shares the cached build
    with _remote_lock:
        d = _remote["data"] if time.time() - (_remote["ok_ts"] or 0) < 180 else None
    return activity.combine(loc, d, {})


def _push_down():
    cfg = load_config()
    procs = snapshot_processes()
    out = []
    for svc in cfg["services"]:
        if svc.get("protected") or not svc.get("cmd") or os.path.exists(svc_flag(cfg, svc)) or _quiet(svc["name"]):
            continue
        if not match_pids(svc, procs):
            out.append(svc["name"])
    return out


def main():
    import threading
    threading.Thread(target=watchdog_loop, daemon=True).start()
    pushsrv.start("phone", _push_collect, _push_down, log=lambda *a: print(*a, flush=True))
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    print("Phone Services dashboard on http://%s:%d/?t=%s" % (HOST, PORT, TOKEN),
          flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
