#!/usr/bin/env python3
"""Small persistent archive of ORDER workers (2026-12-07), so a person's chat keeps its orders after order-board.py
drops finished ones (it keeps 24 h). One JSON object per order name in orders/archive.json (gitignored, per host):

  {"ORDER-1020": {"sender", "where", "thread", "ask" (<= 300), "started", "updated", "ended", "status",
                  "result" (<= 300), "about" (the teammate a dashboard continuation was about), "src",
                  "last" (2026-12-07: time of the last REAL user/assistant message in the transcript; "-" = no transcript)}}

"last" is what readers show as the order's last activity. "updated"/"ended" can be the time a cleanup closed the
session (bot-host closes idle done workers; Claude then appends cost-state lines, so the transcript mtime moves too):
never use them, or the transcript mtime, as activity when "last" is there.

Written by order-board.py on every board change, by the dashboards when they see the board, and once by
`order_archive.py backfill` (task files, session.json, last replies, requests/done, chat-orders-state, transcripts).
Entries older than KEEP_DAYS are dropped on write; readers use WINDOW_DAYS. Standard library only.

  order_archive.py backfill [--dry]   rebuild from what is on disk (never removes entries)
  order_archive.py repair [--dry]     set "last" (+ ended/updated of ended orders) from each transcript's last real message
  order_archive.py list               name, status, sender, started (last WINDOW_DAYS)
"""
import calendar
import fcntl
import glob
import json
import os
import re
import sys
import time

from paths import ROOT as DIR  # runtime root
import config  # noqa: E402
ORDERS = os.path.join(DIR, "orders")
PATH = os.path.join(ORDERS, "archive.json")
WINDOW_DAYS = 60  # ended chats stay listed 60 days (was 14: older chats vanished from the list)
KEEP_DAYS = 90
FIELDS = ("sender", "where", "thread", "ask", "started", "updated", "ended", "status", "result", "about", "src", "last")
NAME = re.compile(r"^ORDER-\d{4}x{0,5}$")  # + the "x" names of a second ask in the same minute


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def epoch(s):
    try:
        return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))
    except Exception:
        return 0


def one(t, n=300):
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[:n - 1] + "…"


def slim(name, b, src="board"):
    """Archive record from a board entry (or a backfill dict). Only light fields."""
    st = b.get("status") or "ended"
    r = {"sender": b.get("sender") or "?", "where": b.get("where") or "", "thread": b.get("thread") or "",
         "ask": one(b.get("ask")), "started": b.get("started") or "", "updated": b.get("updated") or "",
         "status": st, "result": one(b.get("result")), "src": src}
    if st != "active":
        r["ended"] = b.get("ended") or b.get("updated") or ""
    if b.get("about"):
        r["about"] = b["about"]
    if b.get("last") and st != "active":
        r["last"] = b["last"]
    return r


# ---------------------------------------------------------------------------- last real activity
_REAL_RE = re.compile(r'"type":\s*"(?:user|assistant)"')
_last_cache = {}  # path -> (size, mtime, epoch)


def last_real_lines(lines):
    """Pure: transcript JSONL lines -> epoch of the last real user/assistant entry (0 if none). Not counted:
    sidechains, meta / compaction summaries, local-command and system-reminder inputs, and every other line type
    (cost-state, api-request-route, attachment, system turn_duration ... that Claude appends, also on close)."""
    best = 0
    for l in lines:
        if not _REAL_RE.search(l):
            continue
        try:
            x = json.loads(l)
        except ValueError:
            continue
        if x.get("type") not in ("user", "assistant") or x.get("isSidechain") or x.get("isMeta") \
                or x.get("isCompactSummary") or x.get("isVisibleInTranscriptOnly"):
            continue
        if x["type"] == "user":
            c = (x.get("message") or {}).get("content")
            if isinstance(c, str) and c.lstrip().startswith(("<local-command", "<command-name>", "<system-reminder>")):
                continue
        t = epoch((x.get("timestamp") or "")[:19] + "Z") if x.get("timestamp") else 0
        best = max(best, t)
    return best


def last_real(path):
    """Epoch of the last real user/assistant message of a transcript, 0 if none. Reads the tail (512 KB, the whole
    file only when the tail has none). Cached per (size, mtime)."""
    try:
        st = os.stat(path)
    except (OSError, TypeError):
        return 0
    c = _last_cache.get(path)
    if c and c[0] == st.st_size and c[1] == st.st_mtime:
        return c[2]
    t = 0
    for n in (512 * 1024, None):
        try:
            with open(path, "rb") as f:
                if n and st.st_size > n:
                    f.seek(st.st_size - n)
                    raw = f.read().decode("utf-8", "replace").splitlines()[1:]
                else:
                    raw = f.read().decode("utf-8", "replace").splitlines()
        except OSError:
            break
        t = last_real_lines(raw)
        if t or not n or st.st_size <= n:
            break
    _last_cache[path] = (st.st_size, st.st_mtime, t)
    if len(_last_cache) > 400:
        _last_cache.pop(next(iter(_last_cache)))
    return t


_cache = {"mt": None, "d": {}}


def load(window_days=WINDOW_DAYS):
    """{name: record} of the last window_days (by started/updated). Cached by file mtime."""
    try:
        mt = os.path.getmtime(PATH)
    except OSError:
        return {}
    if _cache["mt"] != mt:
        try:
            with open(PATH) as f:
                _cache["d"] = json.load(f) or {}
        except (OSError, ValueError):
            _cache["d"] = {}
        _cache["mt"] = mt
    cut = time.time() - window_days * 86400
    return {n: r for n, r in _cache["d"].items()
            if max(epoch(r.get("started") or ""), epoch(r.get("updated") or "")) >= cut}


def upsert(entries, src="board", only_new_fields=False, drop=()):
    """Merge {name: board-entry-or-record} into the archive under a flock; writes only when something changed.
    only_new_fields (backfill): never overwrite a field the archive already has."""
    try:
        os.makedirs(ORDERS, exist_ok=True)
        with open(PATH + ".lock", "a+") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                with open(PATH) as f:
                    d = json.load(f) or {}
            except (OSError, ValueError):
                d = {}
            before = json.dumps(d, sort_keys=True)
            for name in drop:  # backfill: records nobody can be attributed to (no task file, request or board)
                if (d.get(name) or {}).get("src") == "backfill":
                    d.pop(name, None)
            for name, b in (entries or {}).items():
                if not NAME.match(name or "") or not isinstance(b, dict):
                    continue
                new = slim(name, b, b.get("src") or src)
                old = d.get(name) or {}
                if old and old.get("started") and new.get("started") and old["started"] != new["started"] \
                        and epoch(new["started"]) > epoch(old["started"]) + 3600 and not only_new_fields:
                    old = {}  # the name was reused on a later day: the newer order replaces it
                if only_new_fields:  # backfill: what the archive already knows wins
                    m = dict(new)
                    m.update({k: v for k, v in old.items() if v not in ("", None, "?")})
                else:
                    m = dict(old)
                    m.update({k: v for k, v in new.items() if v not in ("", None) or k not in m})
                    if new["status"] == "active":
                        m.pop("ended", None)
                        m.pop("last", None)  # running again: recomputed from the transcript once it ends
                d[name] = {k: m[k] for k in FIELDS if k in m}
            cut = time.time() - KEEP_DAYS * 86400
            d = {n: r for n, r in d.items()
                 if max(epoch(r.get("started") or ""), epoch(r.get("updated") or "")) >= cut}
            if json.dumps(d, sort_keys=True) != before:
                with open(PATH + ".tmp", "w") as f:
                    json.dump(d, f, indent=1)
                os.replace(PATH + ".tmp", PATH)
                return True
    except Exception:
        pass  # the archive must never break the board or a dashboard
    return False


# ---------------------------------------------------------------------------- backfill
FROM_RE = re.compile(r"^From: (.+?) in (.+)$", re.M)
THREAD_RE = re.compile(r"^Thread: (\S+)", re.M)
MSG_RE = re.compile(r"^Message:\n(.*?)(?:\n\nNOTE: earlier messages.*?)?(?:\n\nCoordination with the other workers|\Z)",
                    re.M | re.S)
# "<owner>'s instruction (from the dashboard):\n<owner> (from the dashboard): ..." (any owner name, see chat_orders)
OWNER_RE = re.compile(r"[^\n]*'s instruction \(from the dashboard\):\n[^\n]*? \(from the dashboard\): (.*?)"
                      r"(?:\n\nCoordination with the other workers|\Z)", re.S)


def _task_file(name):
    """The first task prompt file of an order (orders/<name>-HHMMSS.md that carries the ask)."""
    for f in sorted(glob.glob(os.path.join(ORDERS, name + "-[0-9][0-9][0-9][0-9][0-9][0-9].md"))):
        try:
            t = open(f, errors="replace").read(60000)
        except OSError:
            continue
        if FROM_RE.search(t) or OWNER_RE.search(t):
            return f, t
    return None, ""


def _transcript(name):
    try:
        r = json.load(open(os.path.join(ORDERS, name + "-session.json")))
    except Exception:
        return None
    cwd = re.sub(r"[^A-Za-z0-9]", "-", r.get("cwd") or "")
    p = os.path.join(r["config_dir"], "projects", cwd, r["session_id"] + ".jsonl")
    if os.path.exists(p):
        return p
    g = glob.glob(os.path.join(r["config_dir"], "projects", "*", r["session_id"] + ".jsonl"))
    return g[0] if g else None


def _discover(name, task_path):
    """No session.json: the newest transcript (last WINDOW_DAYS) whose first lines point at the task file."""
    home = os.path.expanduser("~")
    dirs = [d for d in config.claude_dirs() if d != os.path.join(home, ".claude")] + [os.path.join(home, ".claude")]
    cut = time.time() - WINDOW_DAYS * 86400
    needle = "orders/" + os.path.basename(task_path)
    cands = []
    for d in dirs:
        for p in glob.glob(os.path.join(d, "projects", "*", "*.jsonl")):
            try:
                if os.path.getmtime(p) >= cut:
                    cands.append(p)
            except OSError:
                pass
    for p in sorted(cands, key=os.path.getmtime, reverse=True):
        try:
            with open(p, errors="replace") as f:
                head = f.read(200000)
        except OSError:
            continue
        if needle in head:
            return p
    return None


def _cwd(path):
    try:
        with open(path, errors="replace") as f:
            for i, l in enumerate(f):
                if i > 400:
                    break
                m = re.search(r'"cwd":"([^"]+)"', l)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return None


def _done_result(path, name):
    """The `order-board.py done <name> "..."` result the worker recorded, from its transcript."""
    try:
        sz = os.path.getsize(path)
        with open(path, "rb") as f:
            f.seek(max(0, sz - 3 * 1024 * 1024))
            raw = f.read().decode("utf-8", "replace")
    except OSError:
        return None
    m = None
    for m in re.finditer(r'order-board\.py done ' + re.escape(name) + r' \\"(.{3,600}?)\\"', raw):
        pass
    return m.group(1).replace('\\\\"', '"') if m else None


def backfill(dry=False, discover=True):
    names = set()
    for f in glob.glob(os.path.join(ORDERS, "ORDER-[0-9][0-9][0-9][0-9]*-*")):
        n = os.path.basename(f).split("-")
        if NAME.match("-".join(n[:2])):
            names.add("-".join(n[:2]))
    reqs = {}
    for f in glob.glob(os.path.join(ORDERS, "requests", "done", "*.json")) + \
            glob.glob(os.path.join(ORDERS, "requests", "*.json")):
        try:
            r = json.load(open(f))
            if NAME.match(r.get("name") or ""):
                reqs[r["name"]] = r
                names.add(r["name"])
        except Exception:
            pass
    wt = {}
    try:
        wt = (json.load(open(os.path.join(DIR, "chat-orders-state.json"))) or {}).get("worker_thread") or {}
    except Exception:
        pass
    try:
        board = json.load(open(os.path.join(ORDERS, "board.json")))
    except Exception:
        board = {}
    cut = time.time() - WINDOW_DAYS * 86400
    out, unknown = {}, []
    for name in sorted(names):
        rec = {"src": "backfill"}
        tf, text = _task_file(name)
        files = glob.glob(os.path.join(ORDERS, name + "-*"))
        mts = [os.path.getmtime(f) for f in files if os.path.exists(f)]
        if tf:
            rec["started"] = iso(os.path.getmtime(tf))
            m = FROM_RE.search(text)
            if m:
                rec["sender"], rec["where"] = m.group(1).strip(), m.group(2).strip()
                t = THREAD_RE.search(text)
                rec["thread"] = t.group(1) if t and t.group(1).startswith("spaces/") else ""
                mm = MSG_RE.search(text)
                rec["ask"] = one(mm.group(1) if mm else "")
            else:
                mm = OWNER_RE.search(text)
                rec.update(sender=config.owner_name(), where="dashboard", ask=one(mm.group(1) if mm else ""))
        r = reqs.get(name)
        if r:
            ctx = r.get("context") or {}
            rec.setdefault("started", r.get("ts") or "")
            rec["sender"] = config.owner_name()
            rec["where"] = ("dashboard, re " + (ctx.get("where") or ctx.get("order") or "")) if ctx.get("order") else "dashboard"
            rec.setdefault("ask", one(r.get("text")))
            if ctx.get("thread"):
                rec["thread"] = ctx["thread"]
            if ctx.get("sender") and not str(ctx["sender"]).startswith(config.owner_name()):
                rec["about"] = ctx["sender"]
        if not rec.get("thread") and wt.get(name):
            rec["thread"] = wt[name]
        if not rec.get("started"):
            if not mts:
                continue
            rec["started"] = iso(min(mts))
        tx = _transcript(name)
        if not tx and discover and tf:
            tx = _discover(name, tf)
            if tx and not dry:  # makes the order viewable + resumable, as activity._remember_session does
                sid = os.path.basename(tx)[:-6]
                cdir = os.path.dirname(os.path.dirname(os.path.dirname(tx)))
                sf = os.path.join(ORDERS, name + "-session.json")
                if not os.path.exists(sf):
                    with open(sf + ".tmp", "w") as fh:
                        json.dump({"session_id": sid, "config_dir": cdir, "cwd": _cwd(tx) or os.path.expanduser("~"),
                                   "found": int(time.time())}, fh)
                    os.replace(sf + ".tmp", sf)
        lr = 0
        if tx:
            lr = last_real(tx)  # 2026-12-07: never the transcript mtime (a cleanup close appends lines)
            res = _done_result(tx, name)
            if res:
                rec.update(status="done", result=res)
        rec.setdefault("status", "ended")
        last = lr or (max(mts) if mts else epoch(rec["started"]))
        if lr:
            rec["last"] = iso(lr)
        rec["updated"] = rec["ended"] = iso(last)
        if max(last, epoch(rec["started"])) < cut:
            continue
        if not rec.get("sender") and name not in board:
            unknown.append(name)  # e.g. only a handover file copied from the other host
            continue
        if name in board:  # the board is the truth while it still has the order
            b = dict(board[name])
            for k in ("about",):
                if rec.get(k):
                    b[k] = rec[k]
            rec = dict(b, src="board")
        out[name] = rec
    if not dry:
        upsert(out, "backfill", only_new_fields=True, drop=unknown)
    return out


def _mutate(fn):
    """Read-modify-write the archive under the same flock as upsert(); fn(d) changes d in place."""
    os.makedirs(ORDERS, exist_ok=True)
    with open(PATH + ".lock", "a+") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            with open(PATH) as f:
                d = json.load(f) or {}
        except (OSError, ValueError):
            d = {}
        before = json.dumps(d, sort_keys=True)
        fn(d)
        if json.dumps(d, sort_keys=True) != before:
            with open(PATH + ".tmp", "w") as f:
                json.dump(d, f, indent=1)
            os.replace(PATH + ".tmp", PATH)
            return True
    return False


def fix_record(name, r, force=False):
    """Set r["last"] from the transcript (ended orders only); also pull ended/updated back to it when a later
    close (cleanup) moved them. Returns True when r changed."""
    if (r.get("status") or "ended") == "active" or (r.get("last") and not force):
        return False
    tx = _transcript(name)
    lr = last_real(tx) if tx else 0
    old = dict(r)
    if lr:
        r["last"] = iso(lr)
        for k in ("ended", "updated"):
            if r.get(k) and epoch(r[k]) > lr:
                r[k] = iso(lr)
    else:
        r["last"] = "-"
    return r != old


def fill_last(names):
    """Dashboards: compute and store "last" for archive records that do not have it yet (once per order)."""
    names = [n for n in names if NAME.match(n or "")]
    if not names:
        return {}
    got = {}

    def fn(d):
        for n in names:
            if n in d and fix_record(n, d[n]):
                got[n] = d[n].get("last")
    try:
        _mutate(fn)
    except Exception:
        pass
    return got


def repair(dry=False):
    """One-off (2026-12-07): every ended record gets "last" from its transcript, ended/updated pulled back to it."""
    out = {}

    def fn(d):
        for n, r in d.items():
            o = dict(r)
            if fix_record(n, r, force=True):
                out[n] = (o.get("ended") or o.get("updated"), r.get("last"))
        if dry:
            raise _Dry()
    try:
        _mutate(fn)
    except _Dry:
        pass
    return out


class _Dry(Exception):
    pass


def main(a):
    if not a or a[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if a[0] == "backfill":
        out = backfill(dry="--dry" in a)
        for n, r in sorted(out.items(), key=lambda kv: kv[1].get("started") or ""):
            print("%s %-6s %-22s %s %s" % (n, r.get("status"), (r.get("about") and config.owner_name() + " re " + r["about"]) or r.get("sender"),
                                           r.get("started"), "thread" if r.get("thread") else "-"))
        print("%d orders%s" % (len(out), " (dry run)" if "--dry" in a else ""))
        return 0
    if a[0] == "repair":
        out = repair(dry="--dry" in a)
        for n, (was, now) in sorted(out.items()):
            print("%s ended/updated %s -> last %s" % (n, was, now))
        print("%d records changed%s" % (len(out), " (dry run)" if "--dry" in a else ""))
        return 0
    if a[0] == "list":
        for n, r in sorted(load().items(), key=lambda kv: kv[1].get("started") or ""):
            print(n, r.get("status"), r.get("sender"), r.get("about") or "", r.get("started"), "last", r.get("last") or "?")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
