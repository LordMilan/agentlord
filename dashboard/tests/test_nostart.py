"""Unit tests (2026-12-10): a chat whose Claude never got going.
  - claude_alive(): a tmux session whose pane is only a shell (Claude exited, e.g. "No, exit" on the bypass warning)
    is NOT running; Claude (or node / bwrap) below the pane's shell is; a brand-new session counts as running.
  - resume() closes such a shell-only session and restarts; with no transcript it starts the same order again from
    its saved request (restart_fresh), or from run-<O>.sh + its task file for a Chat ask; nothing saved = a clear error.
  - send_to_session() never types into a shell-only pane.
  - fixture: an order with name.txt + request but no transcript shows up in build() as ONE card with its request text,
    and the person view renders it as a "Could not start · Start again" row (pvNoStart, run in node), not "0
    conversations".
tmux is a private, empty socket (never the owner's server); made-up names only."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
DASH = os.path.dirname(HERE)
ROOT = os.path.dirname(DASH)
sys.path.insert(0, DASH)
sys.path.insert(1, os.path.join(ROOT, "core"))
import activity as A  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


d = tempfile.mkdtemp(prefix="nostart-test-")
od = os.path.join(d, "orders")
rd = os.path.join(od, "requests", "done")
os.makedirs(rd)
cfg = {"host": "laptop", "bot_dir": d, "log_dir": d, "tmux": ["tmux", "-L", "agentlord-test-%d" % os.getpid()],
       "history": os.path.join(d, "history.log")}

# ---- claude_alive on a fake process table ----
real_tmux = A._tmux
panes = {}


def fake_tmux(cfg_, *a, **k):
    if a[:1] == ("list-panes",):
        nm = a[2].strip("=:")
        return (0, panes[nm] + "\n") if nm in panes else (1, "can't find session")
    if a[:1] == ("list-sessions",):
        return 0, "".join("%s|%d\n" % (n, int(time.time())) for n in panes)
    if a[:1] == ("kill-session",):
        panes.pop(a[-1].strip("="), None)
        return 0, ""
    if a[:1] == ("new-session",):
        panes[a[a.index("-s") + 1]] = "999|bash|%d" % int(time.time())
        return 0, ""
    return 0, ""


A._tmux = fake_tmux
old = int(time.time()) - 600
procs_shell = {100: (1, "bash", "/bin/bash -l run-ORDER-0001.sh"), 101: (100, "bash", "bash -l")}
procs_claude = {100: (1, "bash", "/bin/bash -l run-ORDER-0001.sh"), 101: (100, "claude", "claude --session-id x")}
procs_wrapped = {100: (1, "bash", "/bin/bash -l"), 101: (100, "bwrap", "bwrap --ro-bind / / -- claude"),
                 102: (101, "claude", "claude")}
panes["ORDER-0001"] = "100|bash|%d" % old
check(A.claude_alive(cfg, "ORDER-0001", procs=procs_shell) is False, "shell only in the pane: not running")
check(A.claude_alive(cfg, "ORDER-0001", procs=procs_claude) is True, "claude below the run script: running")
check(A.claude_alive(cfg, "ORDER-0001", procs=procs_wrapped) is True, "claude inside the sandbox: running")
panes["ORDER-0001"] = "100|claude|%d" % old
check(A.claude_alive(cfg, "ORDER-0001", procs={}) is True, "pane command claude: running")
panes["ORDER-0001"] = "100|bash|%d" % int(time.time())
check(A.claude_alive(cfg, "ORDER-0001", procs=procs_shell) is True, "a session of a few seconds counts as running")
check(A.claude_alive(cfg, "ORDER-9999", procs=procs_shell) is None, "no session: unknown")

# ---- resume: shell-only session + no transcript -> started again from the saved request ----
panes["ORDER-0001"] = "100|bash|%d" % old
real_ptab = A._proc_table
A._proc_table = lambda: procs_shell
req = {"ts": "2026-12-10T22:35:00Z", "name": "ORDER-0001", "text": "Which bots use the most?", "chat_reply": False,
       "context": {}, "by": "dashboard laptop", "cwd": "app", "result": "started", "worker": "ORDER-0001",
       "at": "2026-12-10T22:35:02Z"}
json.dump(req, open(os.path.join(rd, "20261210223500-ORDER-0001.json"), "w"))
json.dump({"picked": 1, "tmux": 2, "ready": 3}, open(os.path.join(od, "ORDER-0001-start.json"), "w"))
open(os.path.join(od, "ORDER-0001-name.txt"), "w").write("Bots & services: Which bots use the most")
r_ok, msg = A.resume(cfg, "ORDER-0001")
check(r_ok and msg == A.START_AGAIN, "resume -> started again (%s)" % msg)
check("ORDER-0001" not in panes, "the shell-only session was closed first")
new = [p for p in glob.glob(os.path.join(od, "requests", "*.json"))]
check(len(new) == 1, "one request queued again")
nr = json.load(open(new[0]))
check(nr["name"] == "ORDER-0001" and nr["text"] == req["text"] and nr.get("cwd") == "app" and nr.get("again"),
      "same order, same text and folder")
check(not ({"result", "worker", "at"} & set(nr)), "old pick-up fields dropped")
check(not os.path.exists(os.path.join(od, "ORDER-0001-start.json")), "start marks reset (the strip starts from zero)")
r2, msg2 = A.resume(cfg, "ORDER-0001")
check(not r2 and "wait 30 s" in msg2, "no double start (%s)" % msg2)

# ---- a live Claude: still "already running" ----
panes["ORDER-0002"] = "100|bash|%d" % old
A._proc_table = lambda: procs_claude
r3, msg3 = A.resume(cfg, "ORDER-0002")
check(not r3 and "already running" in msg3, "Claude really running: refused (%s)" % msg3)

# ---- send_to_session never types into a shell ----
A._proc_table = lambda: procs_shell
s_ok, s_msg = A.send_to_session(cfg, "ORDER-0002", text="ls -la")
check(not s_ok and "Start again" in s_msg, "shell-only pane: nothing typed (%s)" % s_msg)

# ---- a Chat ask (no request): run script + task file again ----
script = os.path.join(d, "run-ORDER-0003.sh")
open(script, "w").write("#!/bin/bash\nclaude --permission-mode default\n")
task = os.path.join(od, "ORDER-0003-101500.md")
open(task, "w").write("task")
open(os.path.join(od, "ORDER-0003-dash-101600.md"), "w").write("not the task")
sent = []
real_send = A.send_to_session
A.send_to_session = lambda cfg_, name, text=None, **k: sent.append((name, text)) or (True, "sent")
real_detect, real_cap = A.stuck.detect, A._capture
A._capture = lambda cfg_, name, n=40: "❯ \n"
r4, msg4 = A.restart_fresh(cfg, "ORDER-0003")
check(r4 and msg4 == A.START_AGAIN and "ORDER-0003" in panes, "Chat ask restarted from its run script")
for _ in range(60):
    if sent:
        break
    time.sleep(0.25)
check(sent and sent[0][0] == "ORDER-0003" and task in sent[0][1], "its task file handed over again: %s" % sent)
check(json.load(open(os.path.join(od, "ORDER-0003-resumed.json"))).get("again"), "strip shows a restart")
A.send_to_session = real_send
A._capture = real_cap

r5, msg5 = A.restart_fresh(cfg, "ORDER-0004")
check(not r5 and "nothing saved" in msg5, "nothing to start from: clear error (%s)" % msg5)
check(not A.restart_fresh(cfg, "MAIN")[0], "never a main session")

# ---- fixture: name.txt + request, no transcript, no tmux -> one card with the request text ----
A._tmux = real_tmux
A._proc_table = real_ptab
d2 = tempfile.mkdtemp(prefix="nostart-fx-")
od2 = os.path.join(d2, "orders")
os.makedirs(os.path.join(od2, "requests", "done"))
FX = os.path.join(HERE, "fixtures", "nostart")
for f in os.listdir(os.path.join(FX, "orders")):
    shutil.copy(os.path.join(FX, "orders", f), od2)
now_ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 60))
for f in os.listdir(os.path.join(FX, "requests")):
    r = json.load(open(os.path.join(FX, "requests", f)))
    r["ts"] = r["at"] = now_ts  # "a minute ago": inside the 10 min start window
    p = os.path.join(od2, "requests", "done", f)
    json.dump(r, open(p, "w"))
cfg2 = {"host": "laptop", "bot_dir": d2, "log_dir": d2, "tmux": ["tmux", "-L", "agentlord-test-%d" % os.getpid()],
        "history": os.path.join(d2, "history.log")}
os.environ.setdefault("AGENTLORD_TEST", "1")
try:
    out = A.build(cfg2)
except Exception as e:  # build() reads a lot of optional state; a crash here is a real bug
    raise AssertionError("build() failed on the fixture: %r" % e)
card = next((w for w in out["workers"] if w["name"] == "ORDER-2235"), None)
check(card is not None, "the never-started order is a card (not dropped)")
check("Which bots use the most" in (card.get("ask") or ""), "card carries the request text: %r" % card.get("ask"))
check(not card.get("live"), "not live")

# after the 10 min start window: still ONE ended card (24 h), until archived/deleted
for p in glob.glob(os.path.join(od2, "requests", "done", "*.json")):
    r = json.load(open(p))
    r["ts"] = r["at"] = "2026-12-10T22:35:00Z"
    json.dump(r, open(p, "w"))
    os.utime(p, (time.time() - 3600, time.time() - 3600))
out2 = A.build(cfg2)
c2 = next((w for w in out2["workers"] if w["name"] == "ORDER-2235"), None)
check(c2 and c2.get("nostart") and c2["status"] == "ended" and "Which bots" in c2["ask"], "an hour later: still a card")
A.archive_order(cfg2, "ORDER-2235", True)
out3 = A.build(cfg2)
check(not any(w["name"] == "ORDER-2235" for w in out3["workers"]), "archived: gone from the chats")
check(any(w["name"] == "ORDER-2235" for w in out3["archived"]), "archived: listed under Archived")
A.archive_order(cfg2, "ORDER-2235", False)

# ---- 2026-12-10 (ORDER-2255): a live owner order that already talks is a conversation, not "starting" ----
# (inside the request's 10 min window and with no board entry: the person view used to list 0 conversations)
d3 = tempfile.mkdtemp(prefix="nostart-live-")
od3 = os.path.join(d3, "orders")
os.makedirs(os.path.join(od3, "requests", "done"))
cdir = os.path.join(d3, "cfg")
cwd = os.path.join(d3, "app")
sid = "0a0b0c0d-1e2f-4a3b-8c4d-5e6f7a8b2255"
pd = os.path.join(cdir, "projects", A._enc(cwd))
os.makedirs(pd)
with open(os.path.join(pd, sid + ".jsonl"), "w") as f:
    f.write(json.dumps({"type": "user", "timestamp": now_ts, "message": {"role": "user", "content": "which bots are off?"}})
            + "\n" + json.dumps({"type": "assistant", "timestamp": now_ts, "message": {"role": "assistant", "content": [
                {"type": "text", "text": "Two bots are off."}]}}) + "\n")
json.dump({"session_id": sid, "config_dir": cdir, "cwd": cwd, "started": time.time() - 60, "profile": "owner"},
          open(os.path.join(od3, "ORDER-2255-session.json"), "w"))
json.dump({"ts": now_ts, "name": "ORDER-2255", "text": "which bots are off?", "worker": "ORDER-2255", "at": now_ts,
           "result": "started"}, open(os.path.join(od3, "requests", "done", "20261210225506-ORDER-2255.json"), "w"))
cfg3 = dict(cfg2, bot_dir=d3, log_dir=d3, history=os.path.join(d3, "h.log"))
real_live = A.tmux_live
A.tmux_live = lambda c: {"ORDER-2255": time.time() - 30}
try:
    out4 = A.build(cfg3)
finally:
    A.tmux_live = real_live
c4 = next((w for w in out4["workers"] if w["name"] == "ORDER-2255"), None)
check(c4 and c4["status"] != "starting" and c4["live"], "live + transcript: a conversation (%s)" % (c4 and c4["status"]))
check(not c4.get("nostart"), "never a no-start row")
check(os.path.exists(os.path.join(ROOT, "order-board.py")) and
      os.path.realpath(os.path.join(ROOT, "order-board.py")) == os.path.join(ROOT, "core", "order_board.py"),
      "order-board.py entry point exists (without it no order ever reached the board)")
co = open(os.path.join(ROOT, "bots", "chat_orders.py"), encoding="utf-8").read()
check('"core", "order_board.py"' in co, "chat-orders falls back to core/order_board.py")

# the person view's row decision, in node on the real function source
try:
    import deps
    node = deps.find_node()
except Exception:
    node = None
if not node:
    print("test_nostart: %d checks OK (node not found: person-view row check skipped)" % ok)
    sys.exit(0)
src = open(os.path.join(DASH, "chatui.py"), encoding="utf-8").read()
fn = re.search(r"function pvNoStart\(c\)\{.*?\n  return [^\n]*\}", src, re.S).group(0)
cases = [
    {"s": {"name": "ORDER-2235", "loaded": True, "live": False, "resumable": False, "items": [], "chat": []},
     "w": card},
    {"s": {"name": "ORDER-2236", "loaded": True, "live": False, "resumable": True, "items": [{"id": "a"}], "chat": []},
     "w": {"status": "ended"}},
    {"s": {"name": "ORDER-2237", "loaded": False, "live": True}, "w": {"status": "starting"}},
    {"s": {"name": "ALARM-1", "loaded": True, "live": False, "items": []}, "w": {}},
    {"s": {"name": "ORDER-2255", "loaded": False, "live": True}, "w": c4},
]
prog = fn + "\nconsole.log(JSON.stringify(%s.map(pvNoStart)))" % json.dumps(cases)
res = json.loads(subprocess.run([node, "-e", prog], capture_output=True, text=True, check=True).stdout)
check(res == [True, False, True, False, False], "pvNoStart: %s" % res)
print("test_nostart: %d checks OK" % ok)
