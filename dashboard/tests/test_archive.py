"""Unit tests (2026-12-10): Archive / Delete a chat (activity.archive_order / split_archived / delete_order / combine).
Temp bot dir, tmux stubbed; made-up names only."""
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import activity as A  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


d = tempfile.mkdtemp(prefix="archive-test-")
od = os.path.join(d, "orders")
os.makedirs(os.path.join(od, "requests", "done"))
cfg = {"host": "laptop", "bot_dir": d, "log_dir": d, "tmux": ["tmux"], "history": os.path.join(d, "h.log")}

# ---- who may be archived / deleted ----
for n in ("WORK", "GLOBAL", "GLOBAL1", "LAPTOP", "KEEPER", "MAIN", "../x", "TEAMS-t1", ""):
    check(not A.can_remove(n), "never: %r" % n)
    check(not A.archive_order(cfg, n)[0] and not A.delete_order(cfg, n)[0], "refused: %r" % n)
check(A.can_remove("ORDER-1234") and A.can_remove("ORDER-1234x"), "ORDER chats can")

# ---- archive: hidden from workers + needs, listed separately, restorable ----
ws = [{"name": "ORDER-0001", "host": "laptop"}, {"name": "ORDER-0002", "host": "laptop"}, {"name": "MAIN"}]
check(A.archive_order(cfg, "ORDER-0001")[0], "archived")
w2, n2, arc = A.split_archived(cfg, ws, ["ORDER-0001", "ORDER-0002"])
check([w["name"] for w in w2] == ["ORDER-0002", "MAIN"], "gone from the chats")
check(n2 == ["ORDER-0002"], "gone from Needs you")
check([w["name"] for w in arc] == ["ORDER-0001"] and arc[0]["archived_at"] > 0, "listed under Archived")
check(A.archive_order(cfg, "ORDER-0001", False)[0] and A.split_archived(cfg, ws, [])[2] == [], "Unarchive restores")
# both hosts' archived lists reach one dashboard
c = A.combine({"workers": [], "needs": [], "archived": [{"name": "ORDER-0001", "host": "laptop"}]},
              {"workers": [], "archived": [{"name": "ORDER-0009", "host": "phone"}, {"name": "ORDER-0001", "host": "laptop"}]}, {})
check(sorted(x["name"] for x in c["archived"]) == ["ORDER-0001", "ORDER-0009"], "combine merges archived once each")

# ---- delete ----
for f in ("ORDER-0005-session.json", "ORDER-0005-101500.md", "ORDER-0005-name.txt", "ORDER-0005x-101500.md"):
    open(os.path.join(od, f), "w").write("{}")
open(os.path.join(d, "run-ORDER-0005.sh"), "w").write("#!/bin/bash\n")
open(os.path.join(od, "requests", "done", "20261210101500-ORDER-0005.json"), "w").write("{}")
json.dump({"ORDER-0005": {"status": "ended", "updated": "2026-12-10T10:00:00Z"}, "ORDER-0006": {"status": "done"}},
          open(os.path.join(od, "board.json"), "w"))
json.dump({"ORDER-0005": {"status": "ended"}}, open(os.path.join(od, "archive.json"), "w"))
A.archive_order(cfg, "ORDER-0005")
tx = os.path.join(d, "tx.jsonl")
open(tx, "w").write("{}\n")
calls, live, busy = [], {"ORDER-0005": 1}, [True]
real = (A._tmux, A.tmux_live, A._busy_now, A.find_transcript)
A._tmux = lambda cfg_, *a, **k: (calls.append(a), live.pop(a[-1].strip("="), None), (0, ""))[-1]
A.tmux_live = lambda cfg_: dict(live)
A._busy_now = lambda cfg_, n: busy[0]
A.find_transcript = lambda cfg_, n: tx
try:
    r, msg, ex = A.delete_order(cfg, "ORDER-0005")
    check(not r and ex.get("confirm") == "working" and "ORDER-0005" in live, "working: needs a second confirm")
    r, msg, ex = A.delete_order(cfg, "ORDER-0005", force=True)
    check(r, msg)
    check(("kill-session", "-t", "=ORDER-0005") in calls, "live session closed")
    left = sorted(os.listdir(od))
    check("ORDER-0005x-101500.md" in left, "another order's files are kept (ORDER-0005x)")
    check(not any(f.startswith("ORDER-0005-") for f in left), "its files moved: %s" % left)
    check(not os.path.exists(os.path.join(d, "run-ORDER-0005.sh")), "run script moved")
    check(os.listdir(os.path.join(od, "requests", "done")) == [], "its request moved")
    trash = os.path.join(od, "trash", ex["trash"])
    check(len(os.listdir(trash)) == 5, "5 files in the trash: %s" % os.listdir(trash))
    check(json.load(open(os.path.join(od, "board.json"))) == {"ORDER-0006": {"status": "done"}}, "board entry gone")
    check(json.load(open(os.path.join(od, "archive.json"))) == {}, "archive entry gone")
    check("ORDER-0005" not in A.load_archived(cfg), "archived mark gone")
    check(os.path.exists(tx), "transcript kept by default")
    open(os.path.join(od, "ORDER-0007-name.txt"), "w").write("x")
    busy[0] = False
    r, msg, ex = A.delete_order(cfg, "ORDER-0007", transcript=True)
    check(r and not os.path.exists(tx) and "transcript deleted" in msg, "transcript deleted when ticked")
    # trash older than 7 days is purged
    old = os.path.join(od, "trash", "1-ORDER-0001")
    os.makedirs(old)
    os.utime(old, (time.time() - 8 * 86400, time.time() - 8 * 86400))
    A._purge_trash(cfg)
    check(not os.path.exists(old) and os.path.exists(trash), "trash keeps 7 days")
finally:
    A._tmux, A.tmux_live, A._busy_now, A.find_transcript = real

# ---- UI wiring (static): every place offers both, and never for main sessions ----
src = open(os.path.join(os.path.dirname(HERE), "chatui.py"), encoding="utf-8").read()
for needle in ("data-m=\"archive\"", "data-m=\"delete\"", "data-rmore", "data-pv-arc", "data-pv-del", "data-unarc",
               "Archived (", "also delete the transcript", "action:'order_archive'", "action:'order_delete'",
               "confirm==='working'"):
    check(needle in src, "chatui has " + needle)
for srv in ("laptop_server.py", "server.py"):
    t = open(os.path.join(os.path.dirname(HERE), srv), encoding="utf-8").read()
    check('"order_archive", "order_delete") and body.get("host")' in t, srv + ": forwarded to the owning host")
    check('action == "order_delete"' in t and 'action == "order_archive"' in t, srv + ": handled")
print("test_archive: %d checks OK" % ok)
