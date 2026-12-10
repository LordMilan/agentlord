"""Unit tests (2026-12-10): stuck-screen detector (dashboard/stuck.py) + its use in activity.parse_pane.
Fixtures in tests/fixtures/stuck/: most are real tmux captures of a throwaway Claude Code 2.1.341 (temp config dir,
fictional project ~/projects/demo); the rest (login_expired, oauth_expired, usage_*, context_limit,
compact_*, press_enter, yesno, perm_legacy, idle_quote) are written from the wording seen in real transcripts."""
import os, sys
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import stuck  # noqa: E402
import activity as A  # noqa: E402

FX = os.path.join(HERE, "fixtures", "stuck")
ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


def fx(name):
    return open(os.path.join(FX, name), encoding="utf-8").read()


def det(name):
    return stuck.detect(fx(name))


def labels(d):
    return [o["label"] for o in d["options"]]


def key(d, label):
    return next(o.get("key") or "text:" + o.get("text", "") for o in d["options"] if o["label"] == label)


# ---- every case: kind, the right keys, free text where allowed ----
CASES = {
    "perm_bash.txt": ("permission", {"Yes": "1", "No": "4", "Cancel": "Escape"}, True),
    "perm_edit.txt": ("permission", {"Yes": "1", "No": "3"}, True),
    "perm_legacy.txt": ("permission", {"Yes": "1"}, True),
    "trust.txt": ("trust", {"No, exit": "Enter", "Yes, I trust this folder": "Down Enter", "Cancel": "Escape"}, False),
    "bypass.txt": ("bypass", {"Yes, I accept": "Down Enter"}, False),
    "apikey.txt": ("api_key", {"Yes": "Up Enter", "No (recommended)": "Enter"}, False),
    "login_in_session.txt": ("login", {"Cancel": "Escape"}, False),
    "login_method.ansi": ("login", {"Cancel": "Escape"}, False),
    "login_url.txt": ("login", {"Cancel": "Escape"}, False),
    "login_expired.txt": ("login", {"Retry": "text:continue"}, False),
    "oauth_expired.txt": ("login", {"Retry": "text:continue"}, False),
    "invalid_key.txt": ("login", {"Retry": "text:continue"}, False),
    "usage_limit.txt": ("usage", {"Switch model": "text:/model", "Continue": "text:continue"}, True),
    "usage_menu.txt": ("usage", {"Stop and wait for limit to reset": "1", "Switch to Sonnet": "2"}, False),
    "context_limit.txt": ("context", {"Compact": "text:/compact"}, True),
    "compact_failed.txt": ("context", {"Compact": "text:/compact"}, True),
    "compacted_stopped.txt": ("compact", {"Continue": "text:continue"}, True),
    "model.txt": ("model", {"Default (recommended)": "1", "Haiku": "5", "Cancel": "Escape"}, False),
    "ask_q1.txt": ("question", {"Red": "1", "Blue": "2", "Green": "3", "Cancel": "Escape"}, True),
    "ask_q2.txt": ("question", {"Apple": "Space", "Pear": "Down Space", "Next": "Down Down Down Down Enter"}, True),
    "plan.txt": ("plan", {"Yes, and use auto mode": "1", "Yes, manually approve edits": "2"}, True),
    "plan_feedback.txt": ("plan", {"Yes, and use auto mode": "1"}, True),
    "resume.txt": ("resume", {"Date stamp file check": "Enter", "Cancel": "Escape"}, False),
    "press_enter.txt": ("enter", {"Press Enter": "Enter"}, False),
    "yesno.txt": ("yesno", {"Yes": "y", "No": "n"}, False),
    "theme.txt": ("menu", {"Auto (match terminal)": "Enter", "Light mode": "Down Down Enter"}, False),
}
for f, (kind, keys, free) in CASES.items():
    d = det(f)
    check(d is not None, f + ": nothing detected")
    check(d["kind"] == kind, "%s: kind %s, want %s" % (f, d["kind"], kind))
    for lab, k in keys.items():
        check(lab in labels(d), "%s: no option %r in %s" % (f, lab, labels(d)))
        check(key(d, lab) == k, "%s: %r sends %r, want %r" % (f, lab, key(d, lab), k))
    check(d["free_text"] == free, "%s: free_text %s" % (f, d["free_text"]))
    check(d["title"] and len(d["sig"]) == 12, f + ": title/sig")
    for o in d["options"]:
        check(bool(o.get("text")) != bool(o.get("key")), f + ": option needs exactly one of key/text")
        check(not o.get("key") or stuck.valid_keys(o["key"]), f + ": key not allowed: " + str(o.get("key")))
        check(not o.get("text") or o["text"] in stuck.TEXTS, f + ": text not allowed")

# ---- details ----
d = det("perm_bash.txt")
check(d["title"] == "Permission: Bash command" and "date > stamp.txt" in d["text"], "permission shows the command")
check(d["free"] == {"mode": "esc"}, "permission free text = Esc, then a message")
d = det("plan.txt")
check("Append the line bye" in d["text"] and d["free"] == {"mode": "row", "key": "3"}, "plan text + feedback row")
check("Tell Claude what to change" not in labels(d), "the feedback row is the text box, not a button")
d = det("ask_q1.txt")
check(d["title"] == "Which color do you want?" and d["free"] == {"mode": "row", "key": "4"}, "question title + Other row")
check(det("ask_q2.txt")["multi"] and det("ask_q2.txt")["free"]["key"] == "Down Down Down", "multi-select + its text row")
check(det("trust.txt")["text"].startswith("Accessing workspace"), "trust shows the folder")
check("login" in det("login_expired.txt") and "/login" in det("login_expired.txt")["login"]["how"], "login explains /login")
check("Not logged in" in det("login_expired.txt")["text"] or "Login expired" in det("login_expired.txt")["text"], "login line")
check("https://" not in det("login_url.txt")["text"], "the sign-in link is never put on the card")
check("Europe/Lisbon" in det("usage_limit.txt")["text"], "usage shows the reset time")
check(det("login_method.ansi")["sig"] == det("login_in_session.txt")["sig"], "escapes are stripped (same card)")
check("ANTHROPIC_API_KEY" in det("apikey.txt")["text"], "API key prompt names the variable")
# a tall pane: the plan and the "Would you like to proceed?" box far apart (blank rows between them)
tall = fx("plan.txt").replace(" Would you like to proceed?", "\n" * 25 + " Would you like to proceed?")
check("Append the line bye" in stuck.detect(tall)["text"], "plan text survives blank rows")
# a ticked box is a new screen (the card redraws with the tick)
q2 = fx("ask_q2.txt")
t2 = stuck.detect(q2.replace("2. [ ] Pear", "2. [✔] Pear"))
check(t2["sig"] != det("ask_q2.txt")["sig"] and [o.get("on") for o in t2["options"]][1], "multi-select tick")
# the input box at the bottom: dialog words above it are history, never a dialog
check(stuck._box([l for l in fx("idle.txt").splitlines() if l.strip()]) is not None, "idle pane has its input box")

# ---- not stuck: working, idle, idle compaction, a message that only quotes dialog words, prompt suggestion ----
for f in ("busy.txt", "idle.txt", "compacted_idle.txt", "idle_quote.txt"):
    check(det(f) is None, f + ": must not be a stuck screen")
check(stuck.detect("") is None and stuck.detect("\n\n") is None, "empty pane")
check(stuck.detect("$ ls\nfoo bar\n$ ") is None, "a plain shell")

# ---- key whitelist ----
check(stuck.valid_keys("Down Down Enter") and stuck.valid_keys("3") and stuck.valid_keys("y"), "valid keys")
check(not stuck.valid_keys("C-c") and not stuck.valid_keys("rm -rf") and not stuck.valid_keys(""), "bad keys refused")
check(not stuck.valid_keys(" ".join(["Down"] * 17)), "too many keys")

# ---- activity.parse_pane: Needs you / push / Home read these ----
r = A.parse_pane(fx("trust.txt"))
check(r["dialog"] and r["stuck"]["kind"] == "trust" and r["src"] == "dialog", "parse_pane marks a trust screen")
check(r["question"].startswith("Trust this folder?"), "question text for Needs you / push")
r = A.parse_pane(fx("login_expired.txt"))
check(r["dialog"] and r["stuck"]["kind"] == "login" and r["claude"], "inline login error = needs you")
nd, q, _, src = A.needs_from("ORDER-0001", r, None, 30, 0)
check(nd and src == "dialog" and q.startswith("Claude is signed out"), "needs_from counts a stuck login")
r = A.parse_pane(fx("perm_bash.txt"))
check(r["options"] == ["1", "2", "3", "4"], "digit options kept for the old Needs-you buttons")
r = A.parse_pane(fx("busy.txt"))
check(not r["dialog"] and "stuck" not in r, "a working pane is never stuck")
r = A.parse_pane(fx("idle_quote.txt"))
check(not r["dialog"], "quoted dialog words are not a dialog")

# ---- Teams login card state ----
import json, tempfile  # noqa: E402
d0 = tempfile.mkdtemp()
os.makedirs(os.path.join(d0, "run"))
real = A.os.path.abspath


def state(obj):
    json.dump(obj, open(os.path.join(d0, "run", "teams-login.json"), "w"))


A.os.path.abspath = lambda p: os.path.join(d0, "dashboard", "activity.py") if p == A.__file__ else real(p)
try:
    state({"state": "needs_login", "since": 100, "step": "waiting for you: Teams signed out"})
    check(A.teams_login_state("LOGIN-TEAMS-100")["phase"] == "waiting", "teams: waiting")
    state({"state": "needs_login", "since": 100, "step": "sign-in page starting"})
    check(A.teams_login_state("LOGIN-TEAMS-100")["phase"] == "starting", "teams: starting")
    state({"state": "needs_login", "since": 100, "step": "approve in Authenticator", "number": "42"})
    s = A.teams_login_state("LOGIN-TEAMS-100")
    check(s["phase"] == "approve" and s["label"] == "Approve 42 in Authenticator", "teams: approve NN")
    state({"state": "needs_login", "since": 100, "step": "signed in"})
    check(A.teams_login_state("LOGIN-TEAMS-100")["phase"] == "checking", "teams: checking")
    state({"state": "ok", "since": 100, "ok_since": 200, "step": "signed in"})
    check(A.teams_login_state("LOGIN-TEAMS-100")["label"] == "Signed in ✓", "teams: signed in")
    state({"state": "needs_login", "since": 100,
           "step": "waiting for you: sign-in did not stick (msteams status: tokens not available), tap OK to try again"})
    s = A.teams_login_state("LOGIN-TEAMS-100")
    check(s["phase"] == "failed" and s["label"] == "Didn't stick: msteams status: tokens not available", "teams: failed + why")
    check(A.teams_login_state("LOGIN-TEAMS-99")["phase"] == "old", "teams: an old request")
finally:
    A.os.path.abspath = real

print("test_stuck: %d checks OK" % ok)
