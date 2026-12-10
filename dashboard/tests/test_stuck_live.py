"""Live test (2026-12-10) against a REAL Claude Code: the one-time "Bypass Permissions mode" warning.
A throwaway Claude runs in a PRIVATE tmux server (own TMUX_TMPDIR, never the owner's tmux) with a temp
CLAUDE_CONFIG_DIR (onboarding marked done, no login: nothing reaches the API). Checks:
  1. stuck.detect() reads the live screen as kind "bypass";
  2. answer_stuck("Yes, I accept") gets past it, and Claude itself writes "skipDangerousModePermissionPrompt": true
     into that config dir's settings.json (the key core/claude_trust.py pre-writes);
  3. with that key pre-written by claude_trust.ensure_bypass_accepted(), the warning never shows;
  4. "No, exit" leaves only the run script's shell: claude_alive() says False and no stuck card is shown.
Skipped (exit 0) when claude or tmux is missing, or AGENTLORD_SKIP_LIVE=1. Takes ~30 s."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(HERE)), "core"))
import activity as A  # noqa: E402
import stuck  # noqa: E402
import claude_trust  # noqa: E402

claude = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")
if os.environ.get("AGENTLORD_SKIP_LIVE") or not shutil.which("tmux") or not os.path.exists(claude):
    print("test_stuck_live: skipped (no claude / tmux, or AGENTLORD_SKIP_LIVE)")
    sys.exit(0)

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


base = tempfile.mkdtemp(prefix="al-live-")
sock = os.path.join(base, "tmux")
os.makedirs(sock)
TM = ["env", "-u", "TMUX", "TMUX_TMPDIR=" + sock, "tmux"]
cfg = {"host": "laptop", "bot_dir": base, "log_dir": base, "tmux": TM, "history": os.path.join(base, "h.log")}


def fresh_cfg(accepted=False):
    cdir = os.path.join(base, "cfg-%d" % time.time_ns())
    proj = os.path.join(base, "proj")
    os.makedirs(cdir)
    os.makedirs(proj, exist_ok=True)
    json.dump({"hasCompletedOnboarding": True, "theme": "dark", "projects": {proj: {"hasTrustDialogAccepted": True}}},
              open(os.path.join(cdir, ".claude.json"), "w"))
    if accepted:
        claude_trust.ensure_bypass_accepted(cdir)
    script = os.path.join(base, "run-%s.sh" % os.path.basename(cdir))
    open(script, "w").write("#!/bin/bash\nunset ANTHROPIC_API_KEY CLAUDE_CODE_OAUTH_TOKEN\nexport CLAUDE_CONFIG_DIR=%s\n"
                            "cd %s\n%s --dangerously-skip-permissions\necho \"Claude exited ($?).\"\nexec bash --norc\n"
                            % (cdir, proj, claude))
    os.chmod(script, 0o700)
    return cdir, script


def start(name, script):
    subprocess.run(TM + ["new-session", "-d", "-s", name, "-x", "200", "-y", "50", script], check=True)


def pane(name):
    return subprocess.run(TM + ["capture-pane", "-p", "-t", "=" + name + ":"], capture_output=True, text=True).stdout


def wait(name, pred, secs=25):
    t0 = time.time()
    while time.time() - t0 < secs:
        p = pane(name)
        if pred(p):
            return p
        time.sleep(0.5)
    return pane(name)


try:
    # 1 + 2: the warning, answered from the dashboard
    cdir, script = fresh_cfg()
    start("ORDER-9001", script)
    p = wait("ORDER-9001", lambda p: "Yes, I accept" in p)
    d = stuck.detect(p)
    check(d and d["kind"] == "bypass", "live screen detected as bypass: %s" % (d and d["kind"]))
    r, msg = A.answer_stuck(cfg, "ORDER-9001", {"label": "Yes, I accept", "kind": "bypass"})
    check(r and "check it" not in msg, "answered: %s" % msg)
    p = wait("ORDER-9001", lambda p: "bypass permissions on" in p)
    d2 = stuck.detect(p)  # no login in the temp config: the next screen is the signed-out card, never the warning
    check("bypass permissions on" in p and (d2 is None or d2["kind"] == "login"), "Claude is past the warning")
    check(claude_trust.bypass_accepted(cdir), "Claude wrote skipDangerousModePermissionPrompt itself (same key)")
    check(A.claude_alive(cfg, "ORDER-9001", grace=0) is True, "claude_alive: running")

    # 3: pre-accepted by claude_trust -> no warning at all
    cdir, script = fresh_cfg(accepted=True)
    start("ORDER-9002", script)
    p = wait("ORDER-9002", lambda p: "bypass permissions on" in p or "Yes, I accept" in p)
    check("Yes, I accept" not in p and "bypass permissions on" in p, "pre-accepted: no warning, straight to the prompt")

    # 4: "No, exit" -> only a shell left
    cdir, script = fresh_cfg()
    start("ORDER-9003", script)
    wait("ORDER-9003", lambda p: "Yes, I accept" in p)
    r, msg = A.answer_stuck(cfg, "ORDER-9003", {"label": "No, exit", "kind": "bypass"})
    p = wait("ORDER-9003", lambda p: "Claude exited (" in p)
    check("Claude exited (" in p, "Claude exited")
    check(stuck.detect(p) is None, "the warning left on screen is not a stuck card any more")
    time.sleep(1)
    check(A.claude_alive(cfg, "ORDER-9003", grace=0) is False, "claude_alive: only a shell left")
finally:
    subprocess.run(TM + ["kill-server"], capture_output=True)
    shutil.rmtree(base, ignore_errors=True)
print("test_stuck_live: %d checks OK (Claude Code %s)" % (ok, subprocess.run([claude, "--version"], capture_output=True,
                                                                              text=True).stdout.strip()))
