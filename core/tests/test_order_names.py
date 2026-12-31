"""core/order_names.py: a new worker never inherits an earlier worker's name. Temp files only.
Run: python3 core/tests/test_order_names.py"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import order_names as on  # noqa: E402

ok = 0


def check(cond, what):
    global ok
    assert cond, what
    ok += 1


d = tempfile.mkdtemp()
check(on.pick(set(), d, "ORDER-1005") == "ORDER-1005", "empty folder: base name")
open(os.path.join(d, "ORDER-1005-last-reply.md"), "w").write("old")
check(on.has_history(d, "ORDER-1005"), "reply file is history")
check(not on.has_history(d, "ORDER-1005x"), "ORDER-1005-* glob must not match ORDER-1005x")
check(on.pick(set(), d, "ORDER-1005") == "ORDER-1005x", "old files: skip to x")
check(on.pick({"ORDER-1005x"}, d, "ORDER-1005") == "ORDER-1005xx", "x taken live: xx")
json.dump({"ORDER-1005xx": {}}, open(os.path.join(d, "board.json"), "w"))
check(on.pick({"ORDER-1005x"}, d, "ORDER-1005") == "ORDER-1005xxx", "board entry is history")
json.dump({"ORDER-1005xxx": {}}, open(os.path.join(d, "archive.json"), "w"))
check(on.pick({"ORDER-1005x"}, d, "ORDER-1005") == "ORDER-1005xxxx", "archive entry is history")
for i in range(6):
    open(os.path.join(d, "ORDER-1006" + "x" * i + "-1.md"), "w").write("old")
check(on.pick({"ORDER-1006"}, d, "ORDER-1006") == "ORDER-1006x", "all forms used: first not taken")
allf = {"ORDER-1007" + "x" * i for i in range(6)}
check(on.pick(allf, d, "ORDER-1007") == "ORDER-1007xxxxxx", "all live: unbounded fallback")
check(on.pick(set(), d, "ORDER-1008xx") == "ORDER-1008", "base with x is normalised")
print("test_order_names: %d checks OK" % ok)
