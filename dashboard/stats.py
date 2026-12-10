"""Autonomy stats: how many asks the bots handled alone, and how many needed you.

One record per ask (ORDER worker or Teams ask), classified as:
  alone    finished, and the owner was never needed (no "waiting on <owner>" note, no question to them, never in Needs
           you, no answer / reply / Chat post / resume from them)
  needed   the worker waited on the owner, asked him, sat in Needs you, or he answered / replied / posted / resumed
  stopped  ended without finishing and without the owner being involved
  open     still running (board status "active" / a live Teams ask)
Owner-started tasks (New task, schedules, "dashboard") count the owner's plain follow-up messages as information only:
writing to your own worker is not "it needed you"; a question / waiting note / Needs-you item still is.

Read only, from files that already exist (nothing new is written):
  orders/board.json (+ notes, 24 h), orders/archive.json (30 days, core/order_archive.py), the other computer's synced
  copy orders/sync/peer/<host>/orders/board.json (its board + archive records), orders/<ORDER>-session.json -> the
  worker transcript (ORDER workers only, scanned incrementally: only new bytes are read), orders/<ORDER>-scheduled.json,
  the dashboard history log (owner's dashboard actions), run/push-sent.json (Needs-you pushes, synced between hosts),
  dashboard/needs-dismissed.json, run/teams-mediator.json + run/teams-needs.json (Teams asks).
The owner's name and timezone come from config/owner.json (core/config.py); days and "today" are the owner's days.
build() is cached (CACHE_S); a stale cache is returned at once and refreshed in a background thread.
classify() / reasons() are pure: dashboard/tests/test_stats.py.
"""
import calendar
import datetime
import json
import os
import re
import statistics
import sys
import threading
import time

_CORE = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "core")
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)
import config  # noqa: E402  core/config.py: owner name + timezone

CACHE_S = 90
WINDOW_DAYS = 30
SAME_ORDER_S = 6 * 3600  # ORDER-HHMM names recur on other days: records/transcripts further apart are different asks
TRIVIAL_RE = re.compile(r"^\s*(?:not an ask|fyi only|same ask as|nothing to do|no action|duplicate)\b", re.I)


def _own_re():
    """Regex alternatives for the owner: the full name, the first name, "the owner", "owner"."""
    n = config.owner_name().strip()
    alts = [re.escape(n)] + ([re.escape(n.split()[0])] if " " in n else []) + ["the owner", "owner"]
    return "(?:" + "|".join(alts) + ")"


def _note_re():
    o = _own_re()
    return re.compile(r"waiting (?:on|for) (?:%s|you)\b|needs? (?:%s|you)\b|ask(?:ed|ing)? %s\b|%s'?s (?:ok|go|approval|answer|decision)\b"
                      % (o, o, o, o), re.I)


def _owner_msg_re():
    return re.compile(r"(?m)^" + re.escape(config.owner_name()) + r" \(from the dashboard\)")


NOTE_RE = _note_re()
OWNER_MSG_RE = _owner_msg_re()
POST_RE = re.compile(r"""gchat\.api\(\s*\\?['"]POST|msteams\S*\s+send_message|\bpost\.py\b|chat_post""")
HIST_RE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) UTC  (\S+)\s+(.*)$")

CLASSES = ("alone", "needed", "stopped", "open")
SOURCE_LABEL = {"gchat": "Google Chat", "teams": "Teams", "dashboard": "Dashboard", "schedule": "Scheduled"}


def iso_epoch(s):
    if not s:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    try:
        return float(calendar.timegm(time.strptime(str(s)[:19], "%Y-%m-%dT%H:%M:%S")))
    except ValueError:
        return None


def local_day_of(t):
    """YYYY-MM-DD of epoch t in the owner's timezone ."""
    return config.local_day(t)


def today_start(now):
    d = config.local_dt(now)
    return d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def _dow(t):
    return config.local_dt(t).strftime("%a")


# ---------------------------------------------------------------- pure classifier
def empty_sig():
    return {"waits": 0, "asks": 0, "needs": 0, "answers": 0, "owner_msgs": 0, "owner_chat": 0, "resumed": 0}


def classify(rec, sig):
    """rec: {status, live?, owner_task?}; sig: empty_sig() counts. -> one of CLASSES."""
    if rec.get("live") or rec.get("status") == "active":
        return "open"
    if needed(rec, sig):
        return "needed"
    if rec.get("status") in ("ended", "stopped", "failed"):
        return "stopped"
    return "alone"


def needed(rec, sig):
    if sig.get("waits") or sig.get("asks") or sig.get("needs") or sig.get("answers"):
        return True
    if not rec.get("owner_task") and (sig.get("owner_msgs") or sig.get("owner_chat") or sig.get("resumed")):
        return True
    return False


def reasons(rec, sig):
    """Short plain reasons, shown in the Stats table (why it counts as needed / what the owner did)."""
    out = []
    n = lambda k, one, many: out.append(one if sig.get(k) == 1 else many % sig[k]) if sig.get(k) else None
    n("waits", "waited on you", "waited on you %dx")
    n("asks", "asked you a question", "asked you %d questions")
    n("needs", "was in Needs you", "was in Needs you %dx")
    n("answers", "you answered", "you answered %dx")
    if rec.get("owner_task"):
        n("owner_msgs", "you followed up (your own task)", "you followed up %dx (your own task)")
    else:
        n("owner_msgs", "you messaged the worker", "you messaged the worker %dx")
    n("owner_chat", "you posted in the chat", "you posted in the chat %dx")
    n("resumed", "you resumed it", "you resumed it %dx")
    if not out and rec.get("status") in ("ended", "stopped", "failed") and not rec.get("live"):
        out.append("stopped before finishing")
    return out


def summarize(items, t0=None, t1=None):
    """Counts + median first reply for the items started in [t0, t1)."""
    xs = [i for i in items if (t0 is None or i["t"] >= t0) and (t1 is None or i["t"] < t1)]
    c = {k: 0 for k in CLASSES}
    for i in xs:
        c[i["cls"]] += 1
    rs = [i["first_reply_s"] for i in xs if i.get("first_reply_s") is not None]
    tot = len(xs)
    return dict(c, total=tot, trivial=sum(1 for i in xs if i.get("trivial") and i["cls"] == "alone"),
                pct_alone=round(100.0 * c["alone"] / tot) if tot else None,
                pct_needed=round(100.0 * c["needed"] / tot) if tot else None,
                median_first_reply_s=int(statistics.median(rs)) if rs else None, n_reply=len(rs))


def breakdown(items, key, t0=None):
    by = {}
    for i in items:
        if t0 is not None and i["t"] < t0:
            continue
        k = i.get(key) or "?"
        b = by.setdefault(k, {"name": k, "total": 0, **{c: 0 for c in CLASSES}, "_r": []})
        b["total"] += 1
        b[i["cls"]] += 1
        if i.get("first_reply_s") is not None:
            b["_r"].append(i["first_reply_s"])
    out = []
    for b in by.values():
        r = b.pop("_r")
        b["median_first_reply_s"] = int(statistics.median(r)) if r else None
        b["pct_alone"] = round(100.0 * b["alone"] / b["total"]) if b["total"] else None
        out.append(b)
    out.sort(key=lambda b: (-b["total"], b["name"]))
    return out


# ---------------------------------------------------------------- transcript scan (incremental, in memory)
_TX = {}
_TX_LOCK = threading.Lock()


def _texts(content):
    if isinstance(content, str):
        return [content]
    out = []
    for p in content or []:
        if isinstance(p, dict) and p.get("type") == "text":
            out.append(p.get("text") or "")
    return out


def scan_lines(lines, st):
    """Feed transcript lines (bytes) into state st (see _tx_state). Pure apart from st; used by tests."""
    for line in lines:
        cheap_user = b'"type":"user"' in line or b'"type": "user"' in line
        cheap_asst = b'"type":"assistant"' in line or b'"type": "assistant"' in line
        if not (cheap_user or cheap_asst):
            continue
        want = False
        if st["t_first"] is None or (st["first_text"] is None and cheap_asst):
            want = True
        if cheap_asst and (b"AskUserQuestion" in line or b"order-board" in line or b"order_board" in line
                           or (st["first_post"] is None and (b"POST" in line or b"send_message" in line or b"post.py" in line))):
            want = True
        if cheap_user and _OWNER_B[0] in line:
            want = True
        if cheap_user and st["n_user"] == 0:
            want = True
        if not want:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        typ = d.get("type")
        ts = iso_epoch((d.get("timestamp") or "")[:19])
        if ts and st["t_first"] is None:
            st["t_first"] = ts
        msg = d.get("message") or {}
        content = msg.get("content")
        if typ == "user":
            tx = _texts(content)
            if not tx or d.get("isCompactSummary") or d.get("isMeta") or \
                    any(t.lstrip().startswith(("This session is being continued", "<task-notification")) for t in tx):
                continue  # tool results, compaction summaries (they quote old messages), notices
            st["n_user"] += 1
            if st["n_user"] == 1:  # the task hand-over itself
                continue
            st["owner_msgs"] += sum(len(OWNER_MSG_RE.findall(t)) for t in tx)
        elif typ == "assistant":
            for p in content if isinstance(content, list) else []:
                if not isinstance(p, dict):
                    continue
                if p.get("type") == "text" and (p.get("text") or "").strip() and st["first_text"] is None and ts:
                    st["first_text"] = ts
                if p.get("type") != "tool_use":
                    continue
                if p.get("name") == "AskUserQuestion":
                    st["asks"] += 1
                    continue
                cmd = str((p.get("input") or {}).get("command") or "")
                if re.search(r"order[-_]board\.py\s+note\b", cmd) and NOTE_RE.search(cmd):
                    st["waits"] += 1
                if st["first_post"] is None and ts and POST_RE.search(cmd):
                    st["first_post"] = ts
    return st


_OWNER_B = [(config.owner_name() + " (from the dashboard)").encode()]


def _tx_state():
    return {"off": 0, "size": -1, "mtime": 0, "t_first": None, "first_text": None, "first_post": None,
            "n_user": 0, "owner_msgs": 0, "asks": 0, "waits": 0}


def scan_transcript(path):
    """Signals of one worker transcript; only bytes appended since the last call are read."""
    try:
        stt = os.stat(path)
    except OSError:
        return None
    with _TX_LOCK:
        st = _TX.get(path)
        if st and st["size"] == stt.st_size and st["mtime"] == stt.st_mtime:
            return dict(st)
        if not st or stt.st_size < st["off"]:
            st = _tx_state()
        try:
            with open(path, "rb") as f:
                f.seek(st["off"])
                data = f.read()
        except OSError:
            return None
        cut = data.rfind(b"\n") + 1
        scan_lines(data[:cut].split(b"\n"), st)
        st["off"] += cut
        st["size"], st["mtime"] = stt.st_size, stt.st_mtime
        _TX[path] = st
        return dict(st)


# ---------------------------------------------------------------- data loading
def _j(p, default=None):
    try:
        return json.load(open(p))
    except Exception:
        return {} if default is None else default


def _board(path):
    d = _j(path)
    d = d.get("orders", d) if isinstance(d, dict) else {}
    return {k: v for k, v in d.items() if isinstance(v, dict) and k.startswith("ORDER-")}


def _archive(bot_dir, days):
    import sys
    core = os.path.join(bot_dir, "core")
    if core not in sys.path:
        sys.path.insert(0, core)
    try:
        import order_archive
        if os.path.realpath(os.path.dirname(order_archive.PATH)) == os.path.realpath(os.path.join(bot_dir, "orders")):
            return order_archive.load(days)
    except Exception:
        pass
    d = _j(os.path.join(bot_dir, "orders", "archive.json"))
    return {k: v for k, v in (d.get("orders", d) if isinstance(d, dict) else {}).items() if isinstance(v, dict)}


def _alias(cid, default):
    try:
        import conns
        return conns.alias(cid)
    except Exception:
        return default


def is_owner(sender, owner=None):
    owner = owner or config.owner_name()
    s = str(sender or "")
    return s == owner or s.startswith(owner + " ") or s.startswith(owner + "(") or s.lower() == "you"


def _merge(a, b):
    """Two records of the same order (board vs archive, laptop vs phone): newest 'updated' wins, notes united."""
    ua, ub = iso_epoch(a.get("updated")) or 0, iso_epoch(b.get("updated")) or 0
    m = dict(a, **{k: v for k, v in b.items() if v not in (None, "", [])}) if ub >= ua else \
        dict(b, **{k: v for k, v in a.items() if v not in (None, "", [])})
    notes = list(a.get("notes") or [])
    for n in b.get("notes") or []:
        if n not in notes:
            notes.append(n)
    m["notes"] = notes
    m["hosts"] = sorted(set(a.get("hosts", [])) | set(b.get("hosts", [])))
    return m


def load_orders(bot_dir, host, peers, now, days=WINDOW_DAYS):
    """-> list of order records (merged across board / archive / the other host's synced copy) started in the window."""
    t_min = now - days * 86400
    recs = {}  # name -> [records]

    def add(name, r, h, odir):
        t = iso_epoch(r.get("started"))
        if t is None or t < t_min - 86400:
            return
        r = dict(r, name=name, t=t, hosts=[r.get("host") or h], odir=odir)
        for i, o in enumerate(recs.get(name, [])):
            if abs(o["t"] - t) < SAME_ORDER_S:
                recs[name][i] = _merge(o, r)
                return
        recs.setdefault(name, []).append(r)

    odir = os.path.join(bot_dir, "orders")
    for n, r in _archive(bot_dir, days).items():
        add(n, r, host, odir)
    for n, r in _board(os.path.join(odir, "board.json")).items():
        add(n, r, host, odir)
    for p in peers:
        pd = os.path.join(odir, "sync", "peer", p, "orders")
        for n, r in _board(os.path.join(pd, "board.json")).items():
            add(n, r, p, pd)
    return [r for rs in recs.values() for r in rs if r["t"] >= t_min]


def history_events(path, limit_bytes=2 * 1024 * 1024):
    """Owner dashboard actions from the history log -> [(epoch, session, kind)]."""
    out = []
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            sz = f.tell()
            f.seek(max(0, sz - limit_bytes))
            raw = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return out
    for l in raw:
        m = HIST_RE.match(l)
        if not m:
            continue
        t = iso_epoch(m.group(1).replace(" ", "T"))
        name, rest = m.group(2), m.group(3)
        if "FAILED" in rest:
            continue
        tail = rest.rstrip()
        k = None
        if rest.startswith("sent answered a question") or re.match(r"sent key \d\b", rest):
            k = "answers"
        elif rest.startswith("sent text:"):
            k = "answers" if tail.endswith("needs-you") else "owner_msgs"
        elif rest.startswith("chat post"):
            k = "owner_chat"
        elif rest.startswith("needs-you cleared") or rest.startswith("needs_clear -> phone ok"):
            k = "needs"
        elif rest.startswith("resumed") or rest.startswith("session_resume -> phone ok"):
            k = "resumed"
        elif rest.startswith("session_send -> phone ok"):
            k = "owner_msgs"
        if k and t:
            out.append((t, name, k))
    return out


def _attach(by_name, name, t, k, sig_of, fudge=120):
    """Give event (t, k) to the order of that name that started last before t."""
    best = None
    for r in by_name.get(name, []):
        if r["t"] - fudge <= t and (best is None or r["t"] > best["t"]):
            best = r
    if best is not None:
        sig_of[id(best)][k] += 1


def _first_reply(r, tx):
    if not tx:
        return None
    t0 = r["t"]
    if r.get("owner_task"):
        t1 = tx.get("first_text")
    else:
        t1 = tx.get("first_post")
    if t1 and t1 >= t0 - 60:
        return max(0, int(t1 - t0))
    return None


def _source(r, odir):
    if r.get("src_kind") == "teams":
        return "teams"
    if os.path.exists(os.path.join(odir, r["name"] + "-scheduled.json")):
        return "schedule"
    if is_owner(r.get("sender")) and str(r.get("where") or "").startswith("dashboard"):
        return "dashboard"
    if is_owner(r.get("sender")):
        return "dashboard"
    return "gchat"


def teams_asks(bot_dir, now, days=WINDOW_DAYS):
    st = _j(os.path.join(bot_dir, "run", "teams-mediator.json"))
    out = []
    for k, a in list((st.get("done") or {}).items()) + list((st.get("asks") or {}).items()):
        if not isinstance(a, dict):
            continue
        live = k in (st.get("asks") or {})
        t = float(a.get("first") or a.get("t") or 0)
        if t < now - days * 86400:
            continue
        out.append({"name": "TEAMS-" + k, "t": t, "sender": a.get("who") or "?", "status": "active" if live else (a.get("status") or "done"),
                    "live": live, "where": ("Teams group " + a["space"]) if a.get("space") else "Teams DM",
                    "ask": (a.get("text") or "")[:300], "src_kind": "teams", "hosts": ["laptop"], "sim": bool(a.get("sim")),
                    "ended": a.get("ended")})
    return out


def compute(bot_dir, host, history=None, now=None, peers=None, owner=None):
    """The whole payload (no cache)."""
    global NOTE_RE, OWNER_MSG_RE
    NOTE_RE, OWNER_MSG_RE = _note_re(), _owner_msg_re()  # the owner's name may change in config/owner.json
    _OWNER_B[0] = (config.owner_name() + " (from the dashboard)").encode()
    owner = owner or config.owner_name()
    now = now or time.time()
    peers = peers if peers is not None else ["phone" if host == "laptop" else "laptop"]
    orders = load_orders(bot_dir, host, peers, now)
    teams = [x for x in teams_asks(bot_dir, now) if not x.get("sim")]
    items = orders + teams
    by_name = {}
    for r in items:
        by_name.setdefault(r["name"], []).append(r)
    sig_of = {id(r): empty_sig() for r in items}
    g_work, g_client = _alias("gchat", "WORK").upper(), _alias("teams", "CLIENT").upper()
    # transcripts (ORDER workers only, via their session.json)
    tx_of = {}
    for r in orders:
        sj = None
        for d in [r["odir"], os.path.join(bot_dir, "orders")] + [os.path.join(bot_dir, "orders", "sync", "peer", p, "orders") for p in peers]:
            sj = _j(os.path.join(d, r["name"] + "-session.json"))
            if sj.get("session_id"):
                break
        if not sj or not sj.get("session_id"):
            continue
        r["wgroup"] = sj.get("group")
        try:
            import activity
            p = activity._tx_path(sj.get("config_dir"), sj["session_id"], sj.get("cwd"))
        except Exception:
            p = None
        tx = scan_transcript(p) if p else None
        if tx and tx.get("t_first") and abs(tx["t_first"] - r["t"]) < SAME_ORDER_S:
            tx_of[id(r)] = tx
    # history log, pushes, dismissals
    hist = history_events(history) if history else []
    owner_hist = {}
    for t, name, k in hist:
        _attach(by_name, name, t, k, sig_of)
    for key, v in (_j(os.path.join(bot_dir, "run", "push-sent.json")) or {}).items():
        name = key.split("@", 1)[0]
        t = (v or {}).get("t") if isinstance(v, dict) else None
        if t and name in by_name:
            _attach(by_name, name, float(t), "needs", sig_of, fudge=600)
    for name, t in (_j(os.path.join(bot_dir, "dashboard", "needs-dismissed.json")) or {}).items():
        if name in by_name and isinstance(t, (int, float)):
            _attach(by_name, name, float(t), "needs", sig_of, fudge=86400)
    tneeds = _j(os.path.join(bot_dir, "run", "teams-needs.json"))
    for k in (tneeds or {}):
        n = "TEAMS-" + k
        for r in by_name.get(n, []):
            sig_of[id(r)]["needs"] += 1
    out = []
    for r in items:
        sig = sig_of[id(r)]
        tx = tx_of.get(id(r))
        board_waits = sum(1 for n in r.get("notes") or [] if NOTE_RE.search(str(n)))
        if tx:
            sig["waits"] = max(board_waits, tx["waits"])
            sig["asks"] += tx["asks"]
            sig["owner_msgs"] = max(sig["owner_msgs"], tx["owner_msgs"])
        else:
            sig["waits"] = max(sig["waits"], board_waits)
        r["owner_task"] = is_owner(r.get("sender"), owner)
        cls = classify(r, sig)
        src = _source(r, r.get("odir") or os.path.join(bot_dir, "orders"))
        if r.get("src_kind") == "teams":
            grp = g_client
        elif r["owner_task"]:
            grp = "YOU"
        else:
            grp = g_work
        res = str(r.get("result") or "")
        out.append({"name": r["name"], "host": "+".join(r.get("hosts") or []), "t": int(r["t"]), "day": local_day_of(r["t"]),
                    "who": "You" if r["owner_task"] else (r.get("sender") or "?"), "where": r.get("where") or "",
                    "group": grp, "source": src, "cls": cls, "status": r.get("status") or "",
                    "title": _title(r.get("ask") or ""), "result": res[:160],
                    "trivial": bool(TRIVIAL_RE.search(res)), "reasons": reasons(r, sig),
                    "first_reply_s": _first_reply(r, tx), "sig": sig})
    out.sort(key=lambda i: -i["t"])
    ts = today_start(now)
    wins = {"today": ts, "7d": now - 7 * 86400, "30d": now - 30 * 86400}
    windows = {}
    for w, t0 in wins.items():
        s = summarize(out, t0)
        s["by_person"] = breakdown([i for i in out if i["who"] != "You"], "who", t0)[:12]
        s["by_group"] = breakdown(out, "group", t0)
        s["by_source"] = breakdown(out, "source", t0)
        windows[w] = s
    days = []
    for k in range(13, -1, -1):
        d0 = ts - k * 86400
        s = summarize(out, d0, d0 + 86400)
        days.append({"day": local_day_of(d0), "dow": _dow(d0 + 3600),
                     **{c: s[c] for c in CLASSES}, "total": s["total"]})
    return {"host": host, "built": int(now), "built_at": config.local_dt(now).strftime("%H:%M"), "tz": config.tz_abbr(now), "today_start": int(ts),
            "windows": windows, "days": days, "orders": out[:400],
            "sources": {"orders": len(orders), "teams": len(teams), "transcripts": len(tx_of), "history_events": len(hist),
                        "peers": peers},
            "classes": {"alone": "handled by the bots alone", "needed": "needed you", "stopped": "stopped before finishing",
                        "open": "still open"},
            "note": "From the order board, the 30-day archive, the other computer's synced copy, worker transcripts, "
                    "your dashboard history and Needs-you pushes. Asks older than 30 days are not kept."}


def _title(ask, n=70):
    try:
        import activity
        return activity.short_title(ask, n) or " ".join(str(ask).split())[:n]
    except Exception:
        return " ".join(str(ask).split())[:n]


_CACHE = {"at": 0, "data": None, "busy": False}
_CLOCK = threading.Lock()


def cached(cfg, force=False):
    """build() with a CACHE_S cache; a stale copy is served at once while one background thread refreshes it."""
    def run():
        try:
            d = compute(cfg["bot_dir"], cfg.get("host", "laptop"), cfg.get("history"))
            with _CLOCK:
                _CACHE.update(at=time.time(), data=d)
        finally:
            _CACHE["busy"] = False
    age = time.time() - _CACHE["at"]
    if _CACHE["data"] is None or force:
        run()
        return _CACHE["data"]
    if age > CACHE_S and not _CACHE["busy"]:
        _CACHE["busy"] = True
        threading.Thread(target=run, daemon=True).start()
    return _CACHE["data"]


if __name__ == "__main__":  # python3 dashboard/stats.py  -> today / 7d / 30d summary of this host
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, here)
    root = os.path.dirname(here)
    hist = os.path.join(here, "laptop-history.log")
    if not os.path.exists(hist):
        hist = os.path.join(here, "state-history.log")
    t = time.time()
    d = compute(root, sys.argv[1] if len(sys.argv) > 1 else "laptop", hist)
    for w in ("today", "7d", "30d"):
        s = d["windows"][w]
        print("%-5s total %3d  alone %3d (%s%%)  needed %3d  stopped %3d  open %3d  trivial %d  median first reply %s s" % (
            w, s["total"], s["alone"], s["pct_alone"], s["needed"], s["stopped"], s["open"], s["trivial"], s["median_first_reply_s"]))
    print("sources", d["sources"], "%.2f s" % (time.time() - t))
