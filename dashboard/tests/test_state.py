"""Unit tests: Working / idle state from the pane footer + transcript.
Bug: every live ORDER-* showed "Working, background job running" because the footer item "← 2 agents" (navigation,
on every pane) matched the background-job regex, and the grey prompt suggestion after "❯" looked like input."""
import json, sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.realpath(__file__))))
import activity as A
ok = 0
def check(c, m):
    global ok
    assert c, m
    ok += 1
SEP = "─" * 120
IDLE_SUGGEST = "\n".join([
    "● Yes, this is the laptop. The hostname is example-laptop.",
    "",
    "✻ Sautéed for 3s · done 8:50 PM",
    "      new task? /clear to save 136.3k tokens · current: 2.1.336",
    SEP, "❯ what was the code word again?", SEP,
    "  ⚠ Visual Studio Code switched to another Claude Code session · /ide to switch back",
    "  ⏵⏵ bypass permissions on (shift+tab to cycle) · ← 2 agents"])
IDLE_COMPACT = "\n".join([
    "  ⎿  Read ../../.claude/CLAUDE.md (131 lines)",
    "",
    "● Compacted while idle, before the prompt cache expired · turn off with \"idleCompaction\": false in settings.json",
    "                         0 tokens · current: 2.1.336",
    SEP, "❯ merge #993", SEP,
    "  ⏵⏵ bypass permissions on (shift+tab to cycle) · ← 2 agents"])
QUOTE = "\n".join([  # a message that only QUOTES the footer words
    "● The footer says `esc to interrupt` and `← 2 agents` and 2 tasks: neither means work.",
    "✻ Cooked for 16m 5s · done 9:19 PM",
    SEP, "❯ open a PR to bring #1319 to develop", SEP,
    "  ⏵⏵ bypass permissions on (shift+tab to cycle) · ← 2 agents"])
WORKING = "\n".join([
    "● Bash(terragrunt plan)",
    "  ⎿  Running…",
    "",
    "✻ Cogitating… (1m 12s · ↓ 2.1k tokens · esc to interrupt)",
    "  ⎿  ☐ Plan dev", "     ☐ Apply dev",
    SEP, "❯ ", SEP,
    "  ⏵⏵ bypass permissions on (shift+tab to cycle) · ← 2 agents"])
NARROW = "\n".join(["● working on it", SEP, "❯ ", SEP, "  ⏵⏵ bypass permissions on · esc to int…"])
BG = "\n".join(["● Started the plan in the background.", SEP, "❯ ", SEP,
                "  ⏵⏵ bypass permissions on (shift+tab to cycle) · 1 shell · ← 2 agents"])
BG2 = "\n".join(["● ok", SEP, "❯ ", SEP, "  ⏵⏵ bypass permissions on · 2 background tasks"])
DIALOG = "\n".join(["● Bash(rm -rf build)", "", " Do you want to proceed?", " ❯ 1. Yes", "   2. No",
                    "", " Esc to cancel"])

# 1. pane alone
for name, txt in (("suggestion", IDLE_SUGGEST), ("compaction", IDLE_COMPACT), ("quoted words", QUOTE)):
    r = A.pane_state(txt)
    check(r["state"] is None and not r["fg"], (name, r))
check(A.pane_state(WORKING)["fg"], "spinner + esc to interrupt above the box = working")
check(A.pane_state(NARROW)["fg"], "narrow footer 'esc to int…' = working")
r = A.pane_state(BG)
check(r["state"] == "working" and not r["fg"] and "shell" in r["hint"], r)
check(A.pane_state(BG2)["state"] == "working", "2 background tasks")
check(not A.NAV_RE.sub("", "· ← 2 agents").strip(" ·"), "nav item stripped")

# 2. parse_pane: the suggestion is not a question/dialog/busy; a real dialog still is
for txt in (IDLE_SUGGEST, IDLE_COMPACT, QUOTE):
    p = A.parse_pane(txt)
    check(not p["busy"] and not p["dialog"] and not p["ask"], p)
check(A.parse_pane(IDLE_SUGGEST)["prompt"], "input box seen")
check(A.parse_pane(DIALOG)["dialog"], "permission dialog")
check(A.parse_pane(WORKING)["busy"], "busy while the spinner runs")
check(not A._dialog([SEP, "❯ 1. merge it", SEP, "  2. later"]), "numbered suggestion in the box is no dialog")
check(A.pane_reply(IDLE_COMPACT) == "", "compaction note is not Claude's reply")

# 3. transcript
def L(**k):
    return json.dumps(k)
def asst(ts, blocks, stop=None):
    return L(type="assistant", timestamp=ts, message={"role": "assistant", "content": blocks, "stop_reason": stop})
def user(ts, content, **k):
    return L(type="user", timestamp=ts, message={"role": "user", "content": content}, **k)
T0 = "2026-12-04T15:00:00.000Z"
done = [user(T0, "do it"), asst("2026-12-04T15:00:05.000Z", [{"type": "tool_use", "id": "a", "name": "Bash", "input": {}}]),
        user("2026-12-04T15:00:09.000Z", [{"type": "tool_result", "tool_use_id": "a", "content": "ok"}]),
        asst("2026-12-04T15:33:00.000Z", [{"type": "text", "text": "Done."}], "end_turn"),
        L(type="system", subtype="turn_duration", timestamp="2026-12-04T15:33:01.000Z")]
compacted = done + [L(type="system", subtype="compact_boundary", timestamp="2026-12-04T16:24:40.000Z"),
                    user("2026-12-04T16:24:40.100Z", "This session is being continued...", isCompactSummary=True),
                    L(type="system", subtype="informational", timestamp="2026-12-04T16:24:41.000Z")]
s = A.tx_status_lines(compacted)
check(s["end"] and not s["pending"] and s["t"] == A._iso_epoch("2026-12-04T15:33:00"), ("compaction is not activity", s))
now = s["t"] + 3600
st, hint = A.decide_state(A.pane_state(IDLE_COMPACT), s, now)
check(st == "idle" and hint == "finished " + A.config.local_dt(s["t"]).strftime("%H:%M"), (st, hint))  # owner timezone
running = done + [user("2026-12-04T15:40:00.000Z", "next"),
                  asst("2026-12-04T15:40:03.000Z", [{"type": "tool_use", "id": "b", "name": "Bash", "input": {}}])]
s2 = A.tx_status_lines(running)
check(s2["pending"] == "Bash" and not s2["end"], s2)
st, hint = A.decide_state(A.pane_state(IDLE_SUGGEST), s2, s2["t"] + 30)
check(st == "working" and hint == "running: Bash", (st, hint))
st, hint = A.decide_state(A.pane_state(WORKING), s2, s2["t"] + 30)
check(st == "working" and hint == "running: Bash", (st, hint))
st, hint = A.decide_state(A.pane_state(BG), s, now)
check(st == "working" and "background" in hint, (st, hint))
st, _ = A.decide_state(A.pane_state(IDLE_SUGGEST), None, 1000, act=995)
check(st == "working", "no transcript: recent screen output still counts")
st, _ = A.decide_state(A.pane_state(IDLE_SUGGEST), None, 1000, act=900)
check(st == "idle", "no transcript, quiet screen = idle")
thinking = done + [user("2026-12-04T15:40:00.000Z", "next")]
s3 = A.tx_status_lines(thinking)
check(A.decide_state({}, s3, s3["t"] + 20)[0] == "working", "prompt just sent")
check(A.decide_state({}, s3, s3["t"] + 3600)[0] == "idle", "an old unanswered prompt is not work")
intr = running + [user("2026-12-04T15:41:00.000Z", "[Request interrupted by user]")]
check(not A.tx_status_lines(intr)["pending"], "interrupt clears the pending tool")

# 4. chat items: task notifications and compaction summaries are system rows, not the owner
tn = "<task-notification>\n<task-id>x</task-id>\n<status>completed</status>\n<summary>Background command \"Check URLs\" completed (exit code 0)</summary>\n</task-notification>"
c = A._classify({"bot_dir": "/nonexistent"}, {"id": "n", "t": 1, "role": "user", "text": tn})
check(c["party"] == "system" and c["label"] == "background job finished: \"Check URLs\", exit 0", c)
c = A._classify({"bot_dir": "/nonexistent"}, {"id": "c", "t": 1, "role": "note", "label": "Conversation compacted", "text": "x"})
check(c["party"] == "system", c)
print("ok", ok)
