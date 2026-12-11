"""Scheduled orders: "every 9 am ..." as a scheduled order, shown in Settings > Scheduled.

A schedule is a dashboard "New task" that queues itself at a fixed local time (owner timezone): at fire time it writes the same request
file the dashboard's New task box writes (orders/requests/<ts>-ORDER-HHMM.json, via activity.worker_request), so
chat-orders starts a normal ORDER-* worker: it shows in Chats, its questions land in Needs you and on Telegram.

  config/schedules.json          the schedules (tracked): id, title, label, time "HH:MM" (owner timezone), days ["mon".."sun"],
                                 host ("active" = whichever host holds the lease, or "laptop"/"phone"), enabled, text (the task text the worker gets)
  config/local/schedules.json    per-host overrides (gitignored): {"<id>": {"enabled": false}} (dashboard toggle)
  run/schedules-state.json       {"<id>": {"last_fire": epoch, "last_day": "YYYY-MM-DD", "last_order": "ORDER-x",
                                 "last_result": "..."}}

bots/scheduler.py (laptop unit bot-scheduler) calls tick() every 30 s. A run missed while the host was off fires once
when it comes back, if still within CATCHUP_S of the scheduled time that day. "Run now" (dashboard) fires at once.
"""
import datetime
import json
import os
import sys
import time

import config
import paths

CFG = os.path.join(paths.CONFIG, "schedules.json")
LOCAL = os.path.join(paths.LOCAL, "schedules.json")
STATE = paths.p("run", "schedules-state.json")
# One-time schedules made by workers or the owner (they survive restarts). Runtime data (a
# handover file, moves with the lease): [{id, title, date "YYYY-MM-DD", time "HH:MM" local, text, teams (ask id, optional),
# source, created}]. teams = send the text into that Teams ask's WorkSpace session (revived if it ended) instead of
# starting a new ORDER worker. Fired once; kept 14 days for the dashboard, then dropped.
ONCE = paths.p("run", "schedules-once.json")


def _tz():
    """The owner's timezone (config/owner.json; default UTC). Schedule times are wall-clock times in it."""
    return config.tz()


DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
CATCHUP_S = 6 * 3600


def _load(p, d):
    try:
        with open(p) as f:
            return json.load(f)
    except Exception:
        return d


def _save(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w") as f:
        json.dump(d, f, indent=1)
    os.replace(p + ".tmp", p)


def load():
    loc = _load(LOCAL, {})
    out = []
    for s in _load(CFG, {}).get("schedules", []):
        s = dict(s, **(loc.get(s.get("id"), {}) if isinstance(loc.get(s.get("id")), dict) else {}))
        s.setdefault("days", DAYS)
        s.setdefault("enabled", True)
        s.setdefault("host", "active")
        out.append(s)
    for s in _load(ONCE, []):
        if isinstance(s, dict) and s.get("id") and s.get("date") and s.get("text"):
            s = dict(s, once=True, days=DAYS, host="active", **(loc.get(s["id"], {}) if isinstance(loc.get(s["id"]), dict) else {}))
            s.setdefault("enabled", True)
            out.append(s)
    return out


def add_once(date, hhmm, text, title="", teams=None, source="", sid=None):
    """Add a one-time schedule (owner timezone). -> the entry. Refuses a time in the past or > 60 days ahead."""
    t = datetime.datetime.strptime(date + " " + hhmm, "%Y-%m-%d %H:%M").replace(tzinfo=_tz())
    now = datetime.datetime.now(_tz())
    if t < now - datetime.timedelta(minutes=1) or t > now + datetime.timedelta(days=60):
        raise ValueError("time must be in the next 60 days")
    L = [x for x in _load(ONCE, []) if isinstance(x, dict)]
    sid = sid or "once-%d" % int(time.time())
    e = {"id": sid, "title": (title or text.split("\n")[0])[:120], "date": date, "time": hhmm, "text": text[:8000],
         "teams": teams, "source": source, "created": int(time.time()), "enabled": True}
    L = [x for x in L if x.get("id") != sid] + [e]
    cut = time.time() - 14 * 86400
    L = [x for x in L if datetime.datetime.strptime(x["date"], "%Y-%m-%d").timestamp() > cut]
    _save(ONCE, L)
    return e


def _slot(s, day):
    """The scheduled datetime (owner timezone) of schedule s on date `day`, or None if it does not run that weekday."""
    if s.get("date"):  # one-time: only that day
        if day.isoformat() != s["date"]:
            return None
    elif DAYS[day.weekday()] not in [d.lower()[:3] for d in s["days"]]:
        return None
    hh, mm = [int(x) for x in str(s.get("time", "09:00")).split(":")]
    return datetime.datetime(day.year, day.month, day.day, hh, mm, tzinfo=_tz())


def next_run(s, now=None):
    now = now or datetime.datetime.now(_tz())
    for i in range(8):
        d = (now + datetime.timedelta(days=i)).date()
        t = _slot(s, d)
        if t and t > now:
            return t
    return None


def due(s, st, now=None):
    """The slot that should fire now (today's, once it passed, not yet fired, within the catch-up window)."""
    now = now or datetime.datetime.now(_tz())
    t = _slot(s, now.date())
    if not t or now < t or (now - t).total_seconds() > CATCHUP_S:
        return None
    if st.get("last_day") == now.date().isoformat() or (s.get("once") and st.get("last_fire")):
        return None
    return t


def _queue(s, why):
    """Write the request file through the dashboard's own validator (same path as the New task box)."""
    sys.path.insert(0, paths.DASHBOARD)
    if s.get("teams"):  # one-time schedule for a Teams ask: into its WorkSpace session (revived if it ended)
        import teams_view
        nm = "TEAMS-" + s["teams"]
        ok, msg = teams_view.send(nm, "(Scheduled task '%s', %s %s %s; %s.)\n%s" % (
            s.get("title") or s["id"], s["date"], s["time"], config.tz_abbr(), why, s["text"]))
        return ok, msg, nm
    import activity
    import lease
    h = lease.HOST
    cfg = {"host": h, "bot_dir": paths.ROOT, "log_dir": paths.ROOT, "tmux": ["tmux"],
           "history": paths.p("dashboard", "laptop-history.log" if h == "laptop" else "state-history.log")}
    text = s["text"].rstrip() + "\n\n(Scheduled order '%s', %s at %s %s; %s.)" % (
        s.get("title") or s["id"], ", ".join(s["days"]) if len(s["days"]) < 7 else "daily", s.get("time"), config.tz_abbr(), why)
    if not s.get("once") and s.get("same_chat", True):
        ok, msg, name = _to_home(s, why, text)
        if ok:
            return ok, msg, name
    return activity.worker_request(cfg, {"text": text, "chat_reply": False, "label": s.get("label") or s["id"],
                                         "sched": s["id"]})


# A recurring schedule keeps ONE chat (results arrive in the same conversation, whichever host is active). Every run is typed into that conversation
# (resumed with claude --resume when it is not running) on the host that owns it, through the local dashboard's own
# /api/action (session_resume / session_send; a peer that is unreachable is handled there: its synced copy is adopted
# here and resumed). Only when the home chat cannot be reached at all does a run start a new worker, which then
# becomes the home chat. Home = run/schedules-state.json <id>.home {name, host}, seeded from config "chat" ("ORDER-x@host").
# Its name is reserved (reserved()), so chat-orders / New task never give that ORDER name to another worker.
def _home(s, st=None):
    st = _load(STATE, {}) if st is None else st
    h = (st.get(s["id"]) or {}).get("home")
    if isinstance(h, dict) and h.get("name"):
        return h
    c = str(s.get("chat") or "")
    if "@" in c:
        n, hh = c.split("@", 1)
        return {"name": n, "host": hh}
    return None


def reserved(skip=None):
    """ORDER names that belong to a schedule's home chat (never handed to another worker). skip = a schedule id whose
    own home is not counted: its first run starts the worker that fire() has just made the home (2026-12-11: that
    worker got an "x" name, and the home pointed at a chat that never existed)."""
    out, st = set(), _load(STATE, {})
    for s in load():
        if not s.get("once") and s.get("id") != skip:
            h = _home(s, st)
            if h:
                out.add(h["name"])
    return out


def _dash(body, timeout=150):
    """POST the local dashboard's /api/action (phone: token; laptop: X-Dash header). -> dict or None."""
    import urllib.request
    url = "http://127.0.0.1:%s/api/action" % os.environ.get("DASH_PORT", "8899")
    tok = paths.p("dashboard", ".dash-token")
    if os.path.exists(tok):
        url += "?t=" + open(tok).read().strip()
    rq = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                headers={"Content-Type": "application/json", "X-Dash": "1"})
    try:
        with urllib.request.urlopen(rq, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except Exception as e:
        return {"ok": False, "msg": "dashboard: %s" % e}


def _to_home(s, why, text):
    """Deliver this run into the schedule's home chat. -> (ok, msg, name); name "busy" = the home chat is in the
    middle of a turn (the run is skipped for now and retried at the next tick)."""
    h = _home(s)
    if not h:
        return False, "no home chat yet", None
    day = datetime.datetime.now(_tz()).strftime("%a %d %b %Y")
    msg = ("NEW DAILY RUN (%s, %s): run the whole task below again from step 1 with fresh results; do not reuse "
           "earlier runs' output. Report in this chat as before.\n\n%s" % (day, why, text))
    body = {"action": "session_resume", "name": h["name"], "host": h["host"], "text": msg}
    d = _dash(body) or {}
    if not d.get("ok") and "already running" in str(d.get("msg", "")):
        body["action"] = "session_send"
        d = _dash(body) or {}
    if not d.get("ok"):
        return False, "home chat %s@%s: %s" % (h["name"], h["host"], str(d.get("msg"))[:160]), None
    st = _load(STATE, {})
    st.setdefault(s["id"], {})["home"] = {"name": h["name"], "host": d.get("host") or h["host"]}
    _save(STATE, st)
    return True, "sent into %s@%s (same chat): %s" % (h["name"], d.get("host") or h["host"], str(d.get("msg"))[:120]), h["name"]


def fire(sid, why="scheduled"):
    st = _load(STATE, {})
    s = next((x for x in load() if x.get("id") == sid), None)
    if not s:
        return False, "no schedule " + str(sid), None
    ok, msg, name = _queue(s, why)
    st = _load(STATE, {})  # _queue may have moved the home chat (2026-12-09)
    e = st.setdefault(sid, {})
    e.update(last_try=int(time.time()), last_result=msg)
    if ok:
        e.update(last_fire=int(time.time()), last_order=name, last_day=datetime.datetime.now(_tz()).date().isoformat())
        if s.get("teams"):
            _save(STATE, st)
            return ok, msg, name
        if str(msg).startswith("sent into"):
            e.setdefault("history", []).append([int(time.time()), name, why + " (same chat)"])
            e["history"] = e["history"][-30:]
            _save(STATE, st)
            return ok, msg, name
        try:  # marker for the dashboard's "scheduled" clock icon on this chat (activity.py reads it)
            _save(os.path.join(paths.ORDERS, name + "-scheduled.json"),
                  {"id": sid, "title": s.get("title") or sid, "t": int(time.time()), "why": why})
        except OSError:
            pass
        if not s.get("once") and s.get("same_chat", True) and not str(msg).startswith("sent into"):
            import lease
            e["home"] = {"name": name, "host": lease.HOST}  # first run / home unreachable: this worker is the home now
        e.setdefault("history", []).append([int(time.time()), name, why])
        e["history"] = e["history"][-30:]
    _save(STATE, st)
    return ok, msg, name


def tick(host):
    """Fire every enabled schedule of this host that is due. Returns [(id, ok, msg)]."""
    st, out = _load(STATE, {}), []
    for s in load():
        if not s["enabled"] or s["host"] not in ("active", host):
            continue
        if due(s, st.get(s["id"], {})):
            ok, msg, _ = fire(s["id"], "scheduled")
            out.append((s["id"], ok, msg))
    return out


def marker(name):
    """The schedule that started ORDER `name` (chat-orders may have added x's to the name), or None."""
    n = name
    while n.startswith("ORDER-"):
        d = _load(os.path.join(paths.ORDERS, n + "-scheduled.json"), None)
        if d:
            return d
        if not n.endswith("x"):
            return None
        n = n[:-1]
    return None


def set_enabled(sid, on):
    if not any(x.get("id") == sid for x in load()):
        return False, "no schedule " + str(sid)
    loc = _load(LOCAL, {})
    loc.setdefault(sid, {})["enabled"] = bool(on)
    _save(LOCAL, loc)
    return True, "%s %s" % (sid, "enabled" if on else "paused")


def for_chat(name):
    """2026-12-08: one-time schedules set for this chat (Teams ask chain or ORDER), as CronCreate-like tool items so the
    chat shows them with the same scheduled / completed row."""
    out = []
    for v in load():
        if not v.get("once"):
            continue
        tgt = ("TEAMS-" + v["teams"]) if v.get("teams") else v.get("source")
        if tgt != name and v.get("source") != name:
            continue
        y, mo, d = v["date"].split("-")
        hh, mm = v["time"].split(":")
        out.append({"id": "%s.sched-%s" % (name, v["id"]), "t": v.get("created") or time.time(), "role": "tool", "party": "tool",
                    "src": "schedule", "name": "CronCreate", "summary": "durable one-time schedule " + v["id"],
                    "input": json.dumps({"cron": "%d %d %d %d *" % (int(mm), int(hh), int(d), int(mo)), "recurring": False,
                                         "prompt": v.get("title", "") + "\n" + v["text"]}),
                    "output": "Durable one-time schedule %s (survives restarts)%s" % (v["id"], "" if v.get("enabled", True) else ", PAUSED")})
    return out


def view():
    """For GET /api/schedules: schedules + next/last run (epoch), read only."""
    st, out = _load(STATE, {}), []
    for s in load():
        e = st.get(s["id"], {})
        n = next_run(s)
        out.append({"id": s["id"], "title": s.get("title") or s["id"], "label": s.get("label"), "time": s.get("time"),
                    "days": s["days"], "host": s["host"], "enabled": s["enabled"], "group": s.get("group", ""),
                    "desc": s.get("desc", ""), "text": s.get("text", ""), "next": int(n.timestamp()) if n else None,
                    "last_fire": e.get("last_fire"), "last_order": e.get("last_order"),
                    "last_result": e.get("last_result"), "history": e.get("history", [])[-10:],
                    "once": bool(s.get("once")), "date": s.get("date"), "teams": s.get("teams"),
                    "source": s.get("source"), "done": bool(s.get("once") and e.get("last_fire"))})
    return {"tz": "%s (%s)" % (config.tz_abbr(), config.tz_name()), "schedules": out, "ts": int(time.time())}


if __name__ == "__main__":  # 2026-12-08: workers add a one-time schedule that survives restarts (CronCreate does not)
    import argparse
    ap = argparse.ArgumentParser(description="one-time schedule (owner timezone); fires on the active host, survives restarts")
    sp = ap.add_subparsers(dest="cmd")
    a = sp.add_parser("once")
    a.add_argument("--date", required=True, help="YYYY-MM-DD (owner timezone)")
    a.add_argument("--time", required=True, help="HH:MM (owner timezone)")
    a.add_argument("--title", default="")
    a.add_argument("--text", required=True, help="the task text the new worker gets")
    a.add_argument("--source", default="", help="ORDER-x that set it")
    sp.add_parser("list")
    args = ap.parse_args()
    if args.cmd == "once":
        e = add_once(args.date, args.time, args.text, args.title, None, args.source)
        print("scheduled", e["id"], e["date"], e["time"], config.tz_abbr() + ":", e["title"])
    else:
        for v in view()["schedules"]:
            print(v["id"], v.get("date") or ",".join(v["days"]), v["time"], "done" if v.get("done") else "next %s" % v["next"], "|", v["title"])
