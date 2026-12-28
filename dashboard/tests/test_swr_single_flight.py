"""teams_view._swr: one fetch per key at a time, also for cold and old keys (others get what is cached, or []).
Run: python3 dashboard/tests/test_swr_single_flight.py"""
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "dashboard"), os.path.join(ROOT, "core")]
import teams_view as tv  # noqa: E402

calls = []
gate = threading.Event()


def slow():
    calls.append(1)
    gate.wait(5)
    return ["fresh"]


cache, out = {}, []
t = threading.Thread(target=lambda: out.append(tv._swr(cache, "k", 30, slow)))
t.start()
time.sleep(0.2)
assert tv._swr(cache, "k", 30, slow) == [], "a second caller on a cold key must not wait or fetch"
gate.set()
t.join(5)
assert out == [["fresh"]] and len(calls) == 1, (out, calls)

# an old copy (> 120 s): the first caller fetches, a concurrent one gets the old copy at once
gate.clear()
cache["k"] = (time.time() - 600, ["old"])
out.clear()
t = threading.Thread(target=lambda: out.append(tv._swr(cache, "k", 30, slow)))
t.start()
time.sleep(0.2)
assert tv._swr(cache, "k", 30, slow) == ["old"]
gate.set()
t.join(5)
assert out == [["fresh"]] and len(calls) == 2, (out, calls)


# a failing cold fetch still raises (callers handle it) and frees the key
def boom():
    raise RuntimeError("x")


try:
    tv._swr({}, "z", 30, boom)
    raise AssertionError("expected the error")
except RuntimeError:
    pass
assert "z" not in tv._busy
print("ok")
