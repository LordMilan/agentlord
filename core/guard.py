#!/usr/bin/env python3
"""PreToolUse hook for workers whose safety profile has hard limits (core/safety.py).

Registered by the --settings file safety.claude_args() writes. Reads the hook JSON on stdin, takes the profile from
env AGENT_PROFILE, and blocks (exit 2, reason on stderr, which Claude sees) when a limit matches:
  kind "command": the regex (case-insensitive) against the Bash command
  kind "path":    the regex against the file path of Write / Edit / MultiEdit / NotebookEdit
The owner can open the limits of one session from the dashboard: run/safety-gate/<session> younger than the
profile's gate_minutes lets everything through. Any tool input that mentions the gate (or the generated hook settings
/ the local safety config) is always blocked, gate or not. Every other internal error fails OPEN.
"""
import json
import os
import re
import sys

TAMPER = re.compile(r"safety-gate|run/safety/|local/safety\.json", re.I)
PATH_TOOLS = {"Write": "file_path", "Edit": "file_path", "MultiEdit": "file_path", "NotebookEdit": "notebook_path"}


def session_name():
    s = os.environ.get("AGENT_SESSION", "")
    if s:
        return s
    if os.environ.get("TMUX"):
        try:
            import subprocess
            return subprocess.run(["tmux", "display", "-p", "#S"], capture_output=True, text=True,
                                  timeout=5).stdout.strip()
        except Exception:
            return ""
    return ""


def decide(d, prof, gate_dir, now=None):
    """(block?, reason). Pure: used by main() and the tests."""
    import time
    ti = d.get("tool_input") or {}
    try:
        blob = json.dumps(ti)
    except Exception:
        blob = str(ti)
    if TAMPER.search(blob):
        return True, ("Blocked: the safety gate and the safety settings are changed only from the owner's dashboard. "
                      "Do not work around this.")
    if not prof or not prof.get("limits"):
        return False, ""
    sess = d.get("_session") or ""
    if sess and re.match(r"^[A-Za-z0-9_.-]{1,64}$", sess):
        try:
            age = (now or time.time()) - os.path.getmtime(os.path.join(gate_dir, sess))
            if age < 60 * int(prof.get("gate_minutes") or 30):
                return False, ""
        except OSError:
            pass
    tool = d.get("tool_name") or ""
    cmd = " ".join(str(ti.get("command") or "").split()) if tool == "Bash" else ""
    path = str(ti.get(PATH_TOOLS[tool]) or "") if tool in PATH_TOOLS else ""
    if path:
        path = os.path.normpath(os.path.expanduser(path))
    for r in prof["limits"]:
        target = path if r.get("kind") == "path" else cmd
        if not target:
            continue
        try:
            if re.search(r["pattern"], target, re.I):
                return True, ("Blocked by the owner's hard limit: %s. Do not work around this; ask the owner (say what "
                              "you would run and why); they can open the limits for this session from the dashboard."
                              % r.get("reason", "limit"))
        except re.error:
            continue
    return False, ""


def main():
    try:
        d = json.load(sys.stdin)
    except Exception:
        return 0
    # tamper rule first, independent of the config (fails closed for this one rule)
    try:
        if TAMPER.search(json.dumps(d.get("tool_input") or {})):
            blocked, why = decide(d, None, "")
            print(why, file=sys.stderr)
            return 2
    except Exception:
        pass
    try:
        sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
        import paths  # noqa: F401
        import safety
        name = os.environ.get("AGENT_PROFILE", "")
        if name not in safety.PROFILES:
            return 0
        prof = safety.profile(name)
        d["_session"] = session_name()
        blocked, why = decide(d, prof, safety.GATE_DIR)
        if blocked:
            print(why, file=sys.stderr)
            return 2
    except Exception:
        return 0  # fail open
    return 0


if __name__ == "__main__":
    sys.exit(main())
