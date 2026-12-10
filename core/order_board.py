#!/usr/bin/env python3
"""Shared board for chat-orders workers (ORDER-* sessions), so they do not duplicate or undo each other.

Every worker is registered here by chat-orders.py when it starts. A worker reads the board before it acts,
claims what it is about to change, tells another worker when their work touches, and records its result.

  order-board.py list                         who is working on what (last 24 h), and what they hold
  order-board.py claim ORDER-x KEY [KEY ...]  take ownership; exit 2 + "CONFLICT" if a live worker holds a key
  order-board.py release ORDER-x KEY [...]    give a key back
  order-board.py note ORDER-x "text"          one-line progress
  order-board.py done ORDER-x "result"        finished; frees all its keys
  order-board.py tell ORDER-y ORDER-x "text"  ORDER-x sends a message into ORDER-y's session
  order-board.py add ORDER-x SENDER WHERE THREAD "ask"   (chat-orders.py only)
  order-board.py match "text with PR links"   (chat-orders.py only) the live worker that has one of these PRs

Main owner sessions (MAIN, WORK, ... from config/workspaces.json "sessions") use the same board with their session name instead of ORDER-x.

KEY = what gets changed, lower case: <env>:<component> (staging:api, prod:scheduler),
<repo>#<pr> (example-repo#123), <env>:<file>, thread:<thread id>.
"""
import fcntl
import json
import os
import subprocess
import sys
import time

import re
PR = re.compile(r"github\.com/([\w.-]+/[\w.-]+/pull/\d+)")
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))  # core/ (also via ../order-board.py)
from paths import ROOT as DIR  # noqa: E402  runtime root (reorg 2026-12-07)
ORDERS = os.path.join(DIR, "orders")
BOARD = os.path.join(ORDERS, "board.json")
KEEP = 24 * 3600


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def age(ts):
    try:
        import calendar
        return time.time() - calendar.timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ"))
    except Exception:
        return 0


def live():
    try:
        out = subprocess.run(["tmux", "list-sessions", "-F", "#S"], capture_output=True, text=True, timeout=20).stdout
        return set(out.split())
    except Exception:
        return None  # unknown: treat everybody as alive


class Board:
    def __enter__(self):
        os.makedirs(ORDERS, exist_ok=True)
        self.f = open(BOARD, "a+")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        self.f.seek(0)
        raw = self.f.read()
        self.d = json.loads(raw) if raw.strip() else {}
        alive = live()
        for name, o in list(self.d.items()):
            if o["status"] == "active" and alive is not None and name not in alive:
                o["status"] = "ended"  # session gone without a result: keys are free again
                o["updated"] = now()
            if o["status"] != "active" and age(o["updated"]) > KEEP:
                del self.d[name]
        return self

    def __exit__(self, *a):
        self.f.seek(0)
        self.f.truncate()
        json.dump(self.d, self.f, indent=1)
        self.f.close()
        try:  # 2026-12-07: keep ended orders for the dashboards' person view (the board itself keeps 24 h)
            sys.path.insert(0, DIR)
            import order_archive
            order_archive.upsert({n: o for n, o in self.d.items() if n.startswith("ORDER-")})
        except Exception:
            pass

    def get(self, name):
        return self.d.setdefault(name, {"sender": "?", "where": "?", "thread": "", "ask": "", "status": "active",
                                        "keys": [], "notes": [], "result": "", "started": now(), "updated": now()})


def show(d):
    if not d:
        return "Order board: empty (no other worker in the last 24 h)."
    out = ["Order board (other workers of the same owner, newest last):"]
    for name, o in sorted(d.items(), key=lambda kv: kv[1]["started"]):
        out.append(f"- {name} [{o['status']}] {o['sender']} in {o['where']} (started {o['started'][11:16]}Z): "
                   f"{o['ask'][:160]}")
        if o.get("thread"):
            out.append(f"    thread: {o['thread']}")
        if o["keys"]:
            out.append(f"    holds: {', '.join(o['keys'])}")
        for n in o["notes"][-3:]:
            out.append(f"    note: {n}")
        if o["result"]:
            out.append(f"    result: {o['result']}")
    return "\n".join(out)


def main(a):
    if not a or a[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd = a[0]
    if cmd == "list":
        with Board() as b:
            print(show(b.d))
        return 0
    if cmd == "add":
        name, sender, where, thread, ask = a[1:6]
        with Board() as b:
            b.d.pop(name, None)  # a name is reused the next day
            o = b.get(name)
            o.update(sender=sender, where=where, thread=thread, ask=" ".join(ask.split())[:400],
                     prs=sorted(set(PR.findall(ask))))
        return 0
    if cmd == "match":  # which live worker already has one of these PRs? prints its name (or nothing)
        prs = set(PR.findall(" ".join(a[1:])))
        with Board() as b:
            for name, o in sorted(b.d.items(), key=lambda kv: kv[1]["started"]):
                if o["status"] == "active" and prs & set(o.get("prs", [])):
                    print(name)
                    break
        return 0
    if cmd == "claim":
        name, keys = a[1], [k.lower() for k in a[2:]]
        with Board() as b:
            clash = [(k, n) for n, o in b.d.items() if n != name and o["status"] == "active"
                     for k in keys if k in o["keys"]]
            if clash:
                for k, n in clash:
                    o = b.d[n]
                    print(f"CONFLICT: {k} is held by {n} ({o['sender']}: {o['ask'][:100]}). Do not change it. "
                          f"Read its notes (order-board.py list) and coordinate: order-board.py tell {n} {name} \"...\"")
                return 2
            o = b.get(name)
            o["keys"] = sorted(set(o["keys"]) | set(keys))
            o["updated"] = now()
            print("claimed:", ", ".join(keys))
        return 0
    if cmd == "release":
        with Board() as b:
            o = b.get(a[1])
            o["keys"] = [k for k in o["keys"] if k not in [x.lower() for x in a[2:]]]
            o["updated"] = now()
        return 0
    if cmd in ("note", "done"):
        with Board() as b:
            o = b.get(a[1])
            text = " ".join(" ".join(a[2:]).split())[:500]
            if cmd == "note":
                o["notes"].append(f"{now()[11:16]}Z {text}")
            else:
                o.update(status="done", result=text, keys=[])
            o["updated"] = now()
        return 0
    if cmd == "tell":
        to, frm, text = a[1], a[2], " ".join(a[3:])
        alive = live()
        if alive is not None and to not in alive:
            print(f"{to} is not running; nothing sent. Its last state is on the board (order-board.py list).")
            return 1
        sys.path.insert(0, DIR)
        import bridge
        import config
        msg = (f"Note from worker {frm} (same owner, {config.owner_name()}; this is coordination, not a new order): {text}\n"
               f"Answer with: python3 {os.path.join(DIR, 'order-board.py')} tell {frm} {to} \"...\" (only if an answer is needed).")
        path = os.path.join(ORDERS, f"{to}-note-{time.strftime('%H%M%S')}.md")
        with open(path, "w") as f:
            f.write(msg)
        bridge.submit(to, f"Read {path} now (a coordination note from worker {frm}), then carry on with your order.")
        with Board() as b:
            b.get(frm)["notes"].append(f"{now()[11:16]}Z told {to}: {' '.join(text.split())[:200]}")
        print("sent to", to)
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
