"""Unit tests (2026-12-10): start-progress state machine (dashboard/startprog.py) + activity.start_signals on a
fictional bot dir (orders/requests, markers, session record). No tmux, no Claude: made-up data only."""
import json, os, sys, tempfile, time
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import startprog as S  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


def states(p):
    return [x["state"] for x in p["steps"]]


T = 1_000_000
# 1. request just saved, not picked up yet
p = S.progress({"req_t": T, "live": False}, T + 2)
check(p["active"] and p["phase"] == "worker", "queued: worker step")
check(states(p) == ["done", "run", "wait", "wait"], "queued: states %r" % states(p))
check(p["steps"][1]["secs"] == 2 and "task runner (chat-orders)" in p["steps"][1]["detail"], "queued: secs + detail")
check(S.short(p) == "Starting worker · 2s", "short: %r" % S.short(p))
# 2. not picked up after 30 s -> plain failure with the next step
p = S.progress({"req_t": T, "live": False}, T + 31)
check(p["fail"] and "not picked" in p["fail"]["title"] and "Settings > Bots" in p["fail"]["next"], "no pickup: fail")
check(states(p)[1] == "fail", "no pickup: worker step failed")
check(S.short(p).startswith("Start failed:"), "short: failure")
# 3. picked but no tmux after 30 s
p = S.progress({"req_t": T, "picked_t": T + 1, "live": False}, T + 40)
check(p["fail"] and "No worker session" in p["fail"]["title"], "no tmux: fail")
# 4. bot said it failed
p = S.progress({"req_t": T, "picked_t": T + 1, "failed": "Claude login missing"}, T + 3)
check(p["fail"] and "Claude login missing" in p["fail"]["title"], "start failed text")
# 5. tmux up, Claude loading
p = S.progress({"req_t": T, "picked_t": T + 1, "tmux_t": T + 2, "live": True}, T + 6)
check(states(p) == ["done", "done", "run", "wait"] and p["steps"][1]["secs"] == 2 and p["steps"][2]["secs"] == 4,
      "claude starting: %r" % p["steps"])
# 6. stuck screen while starting (trust dialog) -> stuck, no failure
p = S.progress({"req_t": T, "tmux_t": T + 2, "live": True, "stuck": {"kind": "trust", "title": "Trust this folder?"}}, T + 9)
check(p["stuck"] and states(p)[2] == "stuck" and not p["fail"] and "Trust" in p["steps"][2]["detail"], "stuck while starting")
check(S.short(p) == "Waiting on a screen", "short: stuck")
# 7. signed out
p = S.progress({"req_t": T, "tmux_t": T + 2, "live": True, "login": True, "stuck": {"kind": "login"}}, T + 9)
check(p["fail"] and "signed out" in p["fail"]["title"] and "/login" in p["fail"]["next"], "login: fail")
# 8. Claude exited
p = S.progress({"req_t": T, "tmux_t": T + 2, "live": True, "exited": True}, T + 9)
check(p["fail"] and "exited" in p["fail"]["title"], "exited: fail")
# 9. no prompt after 90 s
p = S.progress({"req_t": T, "tmux_t": T + 2, "live": True}, T + 100)
check(p["fail"] and "90" not in p["fail"]["title"] and "prompt" in p["fail"]["title"], "no prompt: fail")
# 10. session gone before Claude was up
p = S.progress({"req_t": T, "tmux_t": T + 2, "live": False}, T + 20)
check(p["fail"] and "ended" in p["fail"]["title"], "session gone: fail")
# 11. reading: sending, reading, steps
p = S.progress({"req_t": T, "tmux_t": T + 2, "ui_t": T + 9, "live": True}, T + 10)
check(states(p) == ["done", "done", "done", "run"] and p["steps"][2]["secs"] == 7, "reading: states")
check(p["steps"][3]["detail"] == "sending your task", "reading: sending")
p = S.progress({"req_t": T, "tmux_t": T + 2, "ui_t": T + 9, "tx_t": T + 10, "live": True}, T + 12)
check(p["steps"][3]["detail"] == "reading the task", "reading: transcript")
p = S.progress({"req_t": T, "tmux_t": T + 2, "ui_t": T + 9, "tx_t": T + 10, "tools": 3, "live": True}, T + 30)
check(p["steps"][3]["detail"] == "3 steps so far" and p["steps"][3]["secs"] == 21, "reading: tool calls")
check(S.short(p) == "Reading your setup · 21s", "short: reading")
p = S.progress({"req_t": T, "tmux_t": T + 2, "ui_t": T + 9, "tools": 1, "live": True}, T + 300)
check("longer than usual" in p["steps"][3]["detail"] and not p["fail"], "slow: note, no failure")
# 12. a permission prompt after the prompt box: stuck on the reading step
p = S.progress({"req_t": T, "tmux_t": T + 2, "ui_t": T + 9, "live": True, "stuck": {"kind": "permission", "title": "Permission: Bash"}}, T + 20)
check(p["stuck"] and states(p)[3] == "stuck", "permission while reading")
# 13. first reply ends it
p = S.progress({"req_t": T, "tmux_t": T + 2, "ui_t": T + 9, "tools": 2, "replied": True, "live": True}, T + 25)
check(not p["active"] and p["phase"] == "replied" and states(p) == ["done"] * 4, "replied: done")
check(S.short(p) == "", "short: nothing after the reply")
# 14. a resume (no request): first step relabelled
p = S.progress({"resumed_t": T, "tmux_t": T, "live": True}, T + 3)
check(p["steps"][0]["label"] == "Restart requested" and p["phase"] == "claude", "resume: labels")

# --- activity.start_signals on a fictional bot dir ---
import activity as A  # noqa: E402
d = tempfile.mkdtemp()
os.makedirs(os.path.join(d, "orders", "requests", "done"))
cfg = {"bot_dir": d, "host": "laptop"}
now = time.time()
ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 5))
json.dump({"ts": ts, "name": "ORDER-0101", "text": "Set up the example bot"},
          open(os.path.join(d, "orders", "requests", "20990101-ORDER-0101.json"), "w"))
sig = A.start_signals(cfg, "ORDER-0101", {}, light=True)
check(sig and sig["req_t"] and not sig.get("picked_t") and not sig["live"], "signals: queued %r" % sig)
p = A.start_progress(cfg, "ORDER-0101", {}, light=True)
check(p and p["phase"] == "worker" and p["active"], "start_progress: queued")
check(A.start_signals(cfg, "ORDER-0999", {}, light=True) is None, "signals: unknown order -> None")
check(A.start_signals(cfg, "NOTES", {}, light=True) is None, "signals: not an ORDER -> None")
# picked: moved to done/ with a marker
os.replace(os.path.join(d, "orders", "requests", "20990101-ORDER-0101.json"),
           os.path.join(d, "orders", "requests", "done", "20990101-ORDER-0101.json"))
json.dump({"picked": int(now - 4), "tmux": int(now - 3), "ready": int(now - 1)},
          open(os.path.join(d, "orders", "ORDER-0101-start.json"), "w"))
sig = A.start_signals(cfg, "ORDER-0101", {"ORDER-0101": int(now)}, light=True)
check(sig["picked_t"] and sig["tmux_t"] == int(now - 3) and sig["ui_t"] == int(now - 1) and sig["live"], "signals: markers")
p = A.start_progress(cfg, "ORDER-0101", {"ORDER-0101": int(now)}, light=True)
check(p["phase"] == "reading", "start_progress: reading %r" % p["phase"])
# an old request (> 10 min) is not starting any more
json.dump({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 900)), "name": "ORDER-0202", "text": "x"},
          open(os.path.join(d, "orders", "requests", "20990101-ORDER-0202.json"), "w"))
check(A.start_signals(cfg, "ORDER-0202", {}, light=True) is None, "signals: old request -> None")

# 2026-12-11: the session ended before Claude answered: the strip offers Start again (it resumes the same
# conversation) and never mentions a Resume button it does not show; the step line does not repeat the title
pe = S.progress({"req_t": now - 30, "picked_t": now - 29, "tmux_t": now - 28, "ui_t": now - 27, "live": False}, now)
check(pe["fail"] and pe["fail"]["again"] and "Resume" not in pe["fail"]["next"], "ended: no phantom Resume %r" % pe["fail"])
cu = open(os.path.join(os.path.dirname(HERE), "chatui.py"), encoding="utf-8").read()
check("x.detail===p.fail.title" in cu, "chatui: fail title shown once")

print("test_startprog: %d checks OK" % ok)
