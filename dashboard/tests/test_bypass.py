"""Unit tests (2026-12-10): the permission stuck card's "Allow everything for this chat" (activity.bypass_ok /
resume(bypass=True)) on a fictional bot dir: only the owner's own chats, a running session is ended first, the choice
is recorded for later resumes. tmux and Claude are stubbed; made-up names only."""
import json, os, sys, tempfile
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import activity as A  # noqa: E402
import stuck  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


d = tempfile.mkdtemp()
od = os.path.join(d, "orders")
os.makedirs(od)
cfg = {"bot_dir": d, "host": "laptop"}


def rec(name, profile):
    json.dump({"session_id": "sid-test-1", "config_dir": os.path.join(d, "nope"),
               "cwd": d, "started": 1, "profile": profile}, open(os.path.join(od, name + "-session.json"), "w"))


rec("ORDER-0001", "owner")
rec("ORDER-0002", "teammate")
rec("ORDER-0003", "remote")
real_info, real_live, real_tmux = A.resume_info, A.tmux_live, A._tmux
calls, live = [], {"ORDER-0001": 1}
A.resume_info = lambda cfg, name: ("sid-test-1", os.path.join(d, "nope"), d, "/x.jsonl")
A.tmux_live = lambda cfg: dict(live)


def fake_tmux(cfg, *a, **k):
    calls.append(a)
    if a[:1] == ("kill-session",):
        live.pop(a[-1], None)
    return 0, ""


A._tmux = fake_tmux
try:
    check(A.bypass_ok(cfg, "ORDER-0001"), "owner's own chat: offered")
    check(not A.bypass_ok(cfg, "ORDER-0002"), "teammate worker: not offered")
    check(not A.bypass_ok(cfg, "ORDER-0003"), "remote/group worker: not offered")
    ok2, msg = A.resume(cfg, "ORDER-0002", bypass=True)
    check(not ok2 and "only" in msg, "teammate: refused (%s)" % msg)
    check(not json.load(open(os.path.join(od, "ORDER-0002-session.json"))).get("bypass"), "teammate: nothing recorded")
    ok2, msg = A.resume(cfg, "ORDER-0001", bypass=True)
    check(("kill-session", "-t", "ORDER-0001") in calls, "owner: the running session is ended first")
    check(json.load(open(os.path.join(od, "ORDER-0001-session.json"))).get("bypass") is True, "owner: bypass recorded")
    check(not ok2 and "looks wrong" in msg, "stub config dir stops before launching (%s)" % msg)
    A.resume_info = lambda cfg, name: None
    check(not A.bypass_ok(cfg, "ORDER-0001"), "no saved conversation: not offered")
finally:
    A.resume_info, A.tmux_live, A._tmux = real_info, real_live, real_tmux

# the permission card carries the option only for permission screens (stuck.detect kind) -- shape check
perm = stuck._mk("permission", "Permission: Bash command", "python3 order-board.py list\nDo you want to proceed?",
                 [{"label": "Yes", "key": "1"}, {"label": "No", "key": "3"}], True, {"mode": "esc"})
check(perm["kind"] == "permission" and "bypass" not in perm, "detector itself never sets bypass (the chat view does)")

# the worker settings allow the read-only self tools, so these never prompt (AgentLord .claude/settings.json)
root = os.path.dirname(os.path.dirname(HERE))
st = json.load(open(os.path.join(root, ".claude", "settings.json")))
allow = st["permissions"]["allow"]
for rule in ("Bash(python3 order-board.py list:*)", "Bash(python3 order-board.py note:*)",
             "Bash(python3 order-board.py done:*)", "Bash(python3 order-board.py tell:*)",
             "Bash(curl -s -m 10 -H \"X-Dash: 1\" http://localhost:*)"):
    check(rule in allow, "allow rule: " + rule)

# a cached activity copy (other host) loses a stuck card as soon as a fresh chat poll shows it gone
cache = {"needs": ["ORDER-0001"], "workers": [{"name": "ORDER-0001", "live": True, "status": "needs you", "src": "dialog",
                                               "question": "Permission: Bash", "stuck": {"sig": "abc", "kind": "permission"}}]}
A.patch_stuck(cache, "ORDER-0001", {"live": True, "busy": True, "stuck": None, "dialog": None})
w = cache["workers"][0]
check(w["stuck"] is None and w["status"] == "working" and cache["needs"] == [], "patch_stuck: answered card gone")
cache["workers"][0].update(status="needs you", stuck={"sig": "old"})
A.patch_stuck(cache, "ORDER-0001", {"live": True, "stuck": {"sig": "new", "kind": "trust"}, "dialog": {"question": "q"}})
check(cache["workers"][0]["stuck"]["sig"] == "new" and cache["workers"][0]["status"] == "needs you", "patch_stuck: new screen kept")
check(A.patch_stuck(None, "x", {}) is None and A.patch_stuck(cache, "ORDER-0001", {"error": "laptop unreachable"}) is cache,
      "patch_stuck: no cache / error answers change nothing")

print("test_bypass: %d checks OK" % ok)
