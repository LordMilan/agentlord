"""activity.slim: finished chats ship metadata + short previews; live ones stay whole. Run: python3 dashboard/tests/test_slim.py"""
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "dashboard"), os.path.join(ROOT, "core")]
import activity  # noqa: E402

long = "word " * 200
d = {"workers": [
    {"name": "ORDER-0001", "status": "done", "ask": long, "ask_full": long, "reply": {"text": long, "t": 1},
     "did": long, "last_in": {"text": long}, "mine": [{"text": long}] * 5, "title": "Kept title", "where": "chat"},
    {"name": "ORDER-0002", "status": "working", "live": True, "ask": long, "ask_full": long, "reply": {"text": long}},
    "not a dict",
]}
activity.slim(d)
w0, w1 = d["workers"][0], d["workers"][1]
assert "ask_full" not in w0 and len(w0["ask"]) <= 120 and w0["ask"].endswith("\u2026")
assert len(w0["reply"]["text"]) <= 100 and w0["reply"]["t"] == 1
assert len(w0["did"]) <= 100 and len(w0["last_in"]["text"]) <= 100
assert len(w0["mine"]) == 3 and all(len(m["text"]) <= 80 for m in w0["mine"])
assert w0["title"] == "Kept title" and w0["where"] == "chat"  # search fields stay
assert w1["ask_full"] == long and w1["reply"]["text"] == long  # live chat untouched
assert activity.slim(activity.slim(d)) is d  # idempotent
assert activity.slim(None) is None and activity.slim({}) == {}
print("ok")
