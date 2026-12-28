"""Ended chats stay listed for 60 days (archive + finished Teams asks), also the "x" names of a second ask in the same
minute. Temp files only. Run: python3 core/tests/test_keep_chats.py"""
import json
import os
import sys
import tempfile
import time

R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path[:0] = [os.path.join(R, "core"), os.path.join(R, "bots")]
import order_archive as A  # noqa: E402
import teams_mediator as M  # noqa: E402

now, day = time.time(), 86400
A.PATH = os.path.join(tempfile.mkdtemp(), "archive.json")
rec = lambda d: {"sender": "Ann", "where": "DM with Ann", "status": "done", "ask": "x", "started": A.iso(now - d * day),
                 "updated": A.iso(now - d * day), "ended": A.iso(now - d * day)}
json.dump({"ORDER-0001": rec(1), "ORDER-0002": rec(20), "ORDER-0003": rec(59), "ORDER-0004": rec(61),
           "ORDER-0005x": rec(2)}, open(A.PATH, "w"))
assert sorted(A.load()) == ["ORDER-0001", "ORDER-0002", "ORDER-0003", "ORDER-0005x"], sorted(A.load())
assert A.KEEP_DAYS > A.WINDOW_DAYS
assert A.NAME.match("ORDER-1446x") and not A.NAME.match("ORDER-1446y")
st = {"done": {"t1": {"ended": now - 20 * day}, "t2": {"ended": now - 61 * day}}}
M.done_ask(st, "t3", {}, "done")
assert sorted(st["done"]) == ["t1", "t3"], st
print("ok")
