"""last_reply (dashboard/activity.py): the chat list's "Claude: ..." preview follows the transcript (2026-12-11
fresh-install e2e: after a resume / an answered card / "Allow everything" the preview kept the first answer or a
tool line like "Reading 1 file…"). Temp files only. Run: python3 dashboard/tests/test_lastreply.py"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "core"))
import activity as A  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


def line(role, text, ts):
    return json.dumps({"type": role, "timestamp": ts, "sessionId": "s1", "uuid": ts + role,
                       "message": {"role": role, "content": [{"type": "text", "text": text}]}}) + "\n"


T = tempfile.mkdtemp(prefix="lastreply-")
try:
    cfg = {"host": "laptop", "bot_dir": T, "log_dir": T, "tmux": ["tmux", "-L", "al-lastreply-%d" % os.getpid()]}
    os.makedirs(os.path.join(T, "orders"))
    tx = os.path.join(T, "s1.jsonl")
    with open(tx, "w") as f:
        f.write(line("user", "What colour?", "2026-12-11T01:00:00.000Z"))
        f.write(line("assistant", "BLUE", "2026-12-11T01:00:05.000Z"))
    real_ft, real_cap = A.find_transcript, A._capture
    A.find_transcript = lambda cfg_, n: tx
    A._capture = lambda *a, **k: ""
    live, elive = {"ORDER-0001": 100}, {"ORDER-0001": 100}
    r = A.last_reply(cfg, "ORDER-0001", live, elive)
    check(r and r["text"] == "BLUE" and r["src"] == "transcript", "first reply: %r" % r)
    with open(tx, "a") as f:  # resumed: a new answer, tmux activity unchanged, transcript moved on
        f.write(line("user", "again, lower case", "2026-12-11T01:09:00.000Z"))
        f.write(line("assistant", "blue", "2026-12-11T01:09:02.000Z"))
    elive["ORDER-0001"] = 200
    r = A.last_reply(cfg, "ORDER-0001", live, elive)
    check(r and r["text"] == "blue", "new transcript reply shows although tmux activity did not change: %r" % r)
    # ended session: a saved pane copy ("Reading 1 file…") never hides the transcript's last answer
    with open(os.path.join(T, "orders", "ORDER-0002-last-reply.md"), "w") as f:
        f.write("<!-- t=50 src=screen -->\nReading 1 file…\n")
    r = A.last_reply(cfg, "ORDER-0002", {}, {})
    check(r and r["text"] == "blue" and r["src"] == "transcript", "ended: transcript first: %r" % r)
    A.find_transcript = lambda cfg_, n: None
    r = A.last_reply(cfg, "ORDER-0003", {}, {})
    check(r is None, "ended, nothing saved: None")
    with open(os.path.join(T, "orders", "ORDER-0003-last-reply.md"), "w") as f:
        f.write("<!-- t=60 src=transcript -->\nsaved answer\n")
    r = A.last_reply(cfg, "ORDER-0003", {}, {})
    check(r and r["text"] == "saved answer" and r["src"] == "saved", "ended, no transcript: the saved copy: %r" % r)
    A.find_transcript, A._capture = real_ft, real_cap
finally:
    shutil.rmtree(T)

# the list preview (chatui plain()): markdown markers go, a plain "6*7" or snake_case stays (it showed "67")
try:
    import deps
    node = deps.find_node()
except Exception:
    node = None
if node:
    src = open(os.path.join(os.path.dirname(HERE), "chatui.py"), encoding="utf-8").read()
    fn = re.search(r"function plain\(t\)\{.*?\.trim\(\);\}", src, re.S).group(0)
    cases = [["What is 6*7? Number only.", "What is 6*7? Number only."], ["**bold** and *it*", "bold and it"],
             ["snake_case_name", "snake_case_name"], ["# Title\n> quote `code`", "Title quote code"],
             ["| a | b |\n|---|---|\n| 1 | 2 |", "a \u00b7 b 1 \u00b7 2"], ["x ```js\ncode``` y", "x y"]]
    prog = fn + "\nconsole.log(JSON.stringify(%s.map(c=>plain(c[0]))))" % json.dumps(cases)
    got = json.loads(subprocess.run([node, "-e", prog], capture_output=True, text=True, check=True).stdout)
    for (i, want), g in zip(cases, got):
        check(g == want, "plain(%r) = %r, want %r" % (i, g, want))
print("test_lastreply: %d checks OK%s" % (ok, "" if node else " (node not found: preview check skipped)"))
