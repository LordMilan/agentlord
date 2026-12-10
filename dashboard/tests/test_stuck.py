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
    # real capture 2026-12-10 (Claude Code 2.1.341, 200 cols, temp config dir): arrow menu, no digits drawn
    "bypass_real.txt": ("bypass", {"No, exit": "Enter", "Yes, I accept": "Down Enter", "Cancel": "Escape"}, False),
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

# ---- 2026-12-10: bypass screen keys, false positives, the retry when a key did not land ----
d = det("bypass_real.txt")
alt = {o["label"]: o.get("alt") for o in d["options"]}
check(alt["Yes, I accept"] == "2" and alt["No, exit"] == "1", "arrow menu: the digit is only the fallback: %s" % alt)
check(all(stuck.valid_keys(a) for a in alt.values() if a), "alt keys are allowed keys")
for f in ("bypass_quoted.txt", "bypass_exited.txt"):
    check(det(f) is None, f + ": quoted / left-over dialog text is not a stuck screen")
num = fx("bypass_real.txt").replace("❯ No, exit", "❯ 1. No, exit").replace("    Yes, I accept", "    2. Yes, I accept")
dn = stuck.detect(num)
check(dn and dn["kind"] == "bypass" and key(dn, "Yes, I accept") == "2", "a numbered bypass screen gets the digit")
check(next(o for o in dn["options"] if o["label"] == "Yes, I accept")["alt"] == "Down Enter", "... arrows as fallback")
for f in CASES:  # every fallback key is an allowed key, and differs from the main key
    for o in det(f)["options"]:
        if o.get("alt"):
            check(stuck.valid_keys(o["alt"]) and o["alt"] != o.get("key"), f + ": bad alt %r" % o)
check(det("perm_bash.txt")["options"][0].get("alt") == "Enter", "numbered menu: arrows as the fallback")

# answer_stuck: a simulated Claude Code bypass screen (behaves like the real one: arrows move, Enter picks, digits do
# nothing). The first Enter is swallowed (Claude still drawing) -> the dashboard sees the same question, reads the
# screen again and presses the fresh key ("Enter": the cursor is already on "Yes, I accept").
SCREEN = fx("bypass_real.txt")


class Sim:
    def __init__(self, drop_first_enter=False, ignore_digits=True):
        self.cur, self.accepted, self.drop, self.dig, self.sent = 0, False, drop_first_enter, ignore_digits, []

    def pane(self):
        if self.accepted:
            return "❯ \n" + "─" * 60 + "\n  ⏵⏵ bypass permissions on\n"
        lines = SCREEN.replace("❯ No, exit", "  No, exit").replace("    Yes, I accept", "  Yes, I accept").split("\n")
        lab = ["No, exit", "Yes, I accept"][self.cur]
        return "\n".join(("  ❯ " + lab) if l.strip() == lab else (("    " + l.strip()) if l.strip() in ("No, exit", "Yes, I accept") else l)
                         for l in lines)

    def tmux(self, cfg, *a, **k):
        if a[:1] == ("capture-pane",):
            return 0, self.pane()
        if a[:1] == ("send-keys",):
            t = a[-1]
            self.sent.append(t)
            if t == "Down":
                self.cur = min(1, self.cur + 1)
            elif t == "Up":
                self.cur = max(0, self.cur - 1)
            elif t == "Enter":
                if self.drop:
                    self.drop = False
                elif self.cur == 1:
                    self.accepted = True
            elif t.isdigit() and not self.dig:
                self.cur = int(t) - 1
                self.accepted = self.cur == 1
        return 0, ""


real_tmux, real_sleep, real_mark = A._tmux, A.time.sleep, A.mark_answered
A.time.sleep = lambda s: None
A.mark_answered = lambda n: None
try:
    sim = Sim()
    A._tmux = sim.tmux
    check(stuck.detect(sim.pane())["kind"] == "bypass", "simulator draws the real screen")
    r, msg = A.answer_stuck({"bot_dir": "/nonexistent"}, "ORDER-0001", {"label": "Yes, I accept", "kind": "bypass"})
    check(r and sim.accepted and sim.sent == ["Down", "Enter"] and "check it" not in msg, "plain: Down Enter (%s)" % msg)
    sim = Sim(drop_first_enter=True)
    A._tmux = sim.tmux
    r, msg = A.answer_stuck({"bot_dir": "/nonexistent"}, "ORDER-0001", {"label": "Yes, I accept", "kind": "bypass"})
    check(r and sim.accepted and sim.sent == ["Down", "Enter", "Enter"], "lost Enter: re-read, pressed Enter once more: %s"
          % sim.sent)
    check("pressed Enter instead" in msg, msg)
    sim = Sim(drop_first_enter=True)
    sim.tmux(None, "send-keys", "-t", "x", "Down")  # cursor already on "Yes" when the card was drawn on "No"
    sim.sent = []
    A._tmux = sim.tmux
    r, msg = A.answer_stuck({"bot_dir": "/nonexistent"}, "ORDER-0001", {"label": "Yes, I accept", "kind": "bypass"})
    check(r and sim.accepted, "fresh read: works from wherever the cursor is (%s, %s)" % (sim.sent, msg))
finally:
    A._tmux, A.time.sleep, A.mark_answered = real_tmux, real_sleep, real_mark

# ---- 2026-12-10: Claude Code's grey prompt suggestion is not typed input (real capture with escapes, -e) ----
raw = open(os.path.join(os.path.dirname(os.path.realpath(__file__)), "fixtures", "stuck", "suggestion_box.ansi"),
           encoding="utf-8").read()
pl = stuck.strip(raw)
box = [l for l in pl.splitlines() if l.lstrip().startswith("\u276f")]
check(box and box[-1].replace("\xa0", " ").strip() == "\u276f", "suggestion dropped from the input line: %r" % box)
check("bypass permissions on" in pl and "Worked for" in pl, "the rest of the pane is kept")
typed = raw.replace("\x1b[2myes, check the current state", "yes, check the current state")
check("yes, check the current state" in stuck.strip(typed), "real typed (not dim) input is kept")
check(stuck.detect(raw) is None, "a suggestion is never a stuck screen")
quoted = "\x1b[2m\u276f not a prompt line\x1b[0m"  # dim text elsewhere stays
check("\u276f not a prompt line" in stuck.strip("  \x1b[1mx\x1b[0m " + quoted), "dim text off the prompt line is kept")

# send_to_session: Claude took the message and drew a suggestion in the box -> done, no extra Enter
real_tmux, real_sleep, real_alive, real_mark = A._tmux, A.time.sleep, A.claude_alive, A.mark_answered
keys = []


def t2(cfg, *a, **k):
    if a[:1] == ("capture-pane",):
        return 0, raw if "-e" in a else stuck.strip(raw).replace("\u276f\xa0", "\u276f\xa0yes, check the current state")
    if a[:1] == ("send-keys",):
        keys.append(a[-1])
    return 0, ""


real_live = A.tmux_live
A.tmux_live = lambda cfg: {"ORDER-0001": 1}
A._tmux, A.time.sleep, A.claude_alive, A.mark_answered = t2, (lambda s: None), (lambda *a, **k: True), (lambda n: None)
try:
    r, msg = A.send_to_session({"bot_dir": tempfile.mkdtemp(), "host": "laptop", "tmux": ["tmux"]}, "ORDER-0001",
                               text="yes, check the current state")
    check(r and msg == "sent" and keys.count("Enter") == 1 and "C-m" not in keys, "no Enter on a suggestion: %s %s"
          % (keys, msg))
finally:
    A._tmux, A.time.sleep, A.claude_alive, A.mark_answered = real_tmux, real_sleep, real_alive, real_mark
    A.tmux_live = real_live

print("test_stuck: %d checks OK" % ok)
