#!/usr/bin/env python3
"""Google Chat -> Claude: polls the owner's private notes space and types the owner's messages into
the active tmux session (the first configured session by default; /use switches, e.g. /use WORK). Only messages
starting with "cc " or "/" are acted on. Replies go back
through hooks/tg-hook.sh: it posts to Chat when run/gc-pending-<session> exists, in the thread
named inside that file.

Chat has no push for user accounts, so this polls every few seconds.
"""
import os as _os, sys as _sys  # shared modules live in core/
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.realpath(__file__))), "core"))
import paths  # noqa: E402,F401
import os
import time

import bridge
import gchat
import lease

STATE = os.path.join(bridge.DIR, "gchat-state.json")
PENDING = os.path.join(bridge.DIR, "run", "gc-pending-{}")  # read by hooks/tg-hook.sh (per install, not /tmp)
POLL = 4
DEFAULT = next(iter(getattr(bridge, "SESSIONS", {}) or {}), "main")  # alias in bridge.SESSIONS
HELP = """Google Chat channel. Messages go to the active Claude session (default: the first session in config/workspaces.json).
/sessions - running sessions
/use <session> - switch, e.g. /use MAIN  or  /use WORK
/new <alias> [name] - start one (an alias from config/workspaces.json "sessions") and make it active
/screen - last 40 lines of the active session
/esc - press Escape (interrupt)
/key <keys> - raw keys, e.g. /key 1  or  /key Down Enter
/restart - kill and start the active session again
Messages must start with "cc " to reach Claude, e.g.  cc plan the prod release
(commands starting with / work without it). Anything else is ignored, so notes stay notes."""


def say(text, thread=None):
    body = {"text": f"{gchat.MARK} {text}"}
    params = None
    if thread:
        body["thread"] = {"name": thread}
        params = {"messageReplyOption": "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"}
    gchat.api("POST", f"{gchat.SPACE}/messages", body, params=params)




def alias_of(name):
    """tmux session name -> bridge alias (WORK -> work)."""
    return next((a for a, v in bridge.SESSIONS.items() if v[0] == name), None)


def ensure_session(state, thread):
    s = state["active"]
    if bridge.drop_if_dead(s):  # 2026-12-11: Claude had exited (a shell was left); never type into the shell
        say(f"Claude had stopped in {s}; starting it again.", thread)
    if s in bridge.live_sessions():
        return None
    alias = alias_of(s)
    if not alias:
        return f"Session {s} is not running and has no alias to restart it. /new <alias>"
    err = bridge.start_session({}, alias)
    if not err:
        say(f"Starting Claude ({s}); the first answer can take a minute. Your message is queued.", thread)
    return err


def handle(state, text, thread):
    if text.lower().startswith("cc "):
        text = text[3:].strip()
    cmd, _, arg = text.partition(" ")
    arg = arg.strip()
    if cmd in ("/help", "/start"):
        return say(HELP + f"\n\nActive: {state['active']}", thread)
    if cmd == "/sessions":
        live = bridge.live_sessions()
        return say("\n".join(("> " if x == state["active"] else "  ") + x for x in live) or "(none running)", thread)
    if cmd == "/use":
        name = arg.upper() if arg.upper() in bridge.live_sessions() or alias_of(arg.upper()) else arg
        if name not in bridge.live_sessions() and not alias_of(name):
            return say(f"No session '{arg}'. /sessions lists them.", thread)
        state["active"] = name
        bridge.save(STATE, state)
        return say(f"Active: {name}", thread)
    if cmd == "/new":
        alias, _, suffix = arg.partition(" ")
        if alias not in bridge.SESSIONS:
            return say("Unknown alias. Try: " + ", ".join(sorted(bridge.SESSIONS)), thread)
        tg_state = {}
        err = bridge.start_session(tg_state, alias, suffix.strip().replace(" ", "-"))
        if err:
            return say(err, thread)
        state["active"] = tg_state["active"]
        bridge.save(STATE, state)
        return say(f"{state['active']} started and active. Give it ~20s to boot, then just type.", thread)
    s = state["active"]
    if cmd == "/restart":
        bridge.tmux("kill-session", "-t", s)
    err = ensure_session(state, thread)
    if err:
        return say(err, thread)
    if cmd == "/restart":
        return say(f"Restarted {s}.", thread)
    if cmd == "/screen":
        _, out = bridge.capture("-p", "-t", s, "-S", "-40")
        return say(f"[{s}]\n```\n" + out.rstrip()[-3800:] + "\n```", thread)
    if cmd == "/esc":
        bridge.tmux("send-keys", "-t", s, "Escape")
        return say(f"Sent Escape to {s}", thread)
    if cmd == "/key":
        bridge.tmux("send-keys", "-t", s, *arg.split())
        with open(PENDING.format(s), "w") as f:
            f.write(thread or "")
        return say(f"Sent keys to {s}: {arg}", thread)
    if bridge.is_busy(s):
        say(f"Queued, {s} is still working on the previous message.", thread)
    if not bridge.wait_ready(s):
        return say(f"{s}: Claude's prompt isn't up after 2 min. /screen to look.", thread)
    with open(PENDING.format(s), "w") as f:
        f.write(thread or "")
    bridge.submit(s, text)


def main():
    os.makedirs(os.path.dirname(PENDING), exist_ok=True)
    bridge.ensure_tmux_server()
    state = bridge.load(STATE, {})
    state.setdefault("active", (bridge.SESSIONS.get(DEFAULT) or ("MAIN",))[0])
    # First run: start from now rather than replaying the space's history
    since = state.get("since") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    gate = lease.Gate("gchat-bridge")
    while True:
        if gate.wait():  # (re)became the active host: resume from the cursor the old host left
            state = bridge.load(STATE, {})
            state.setdefault("active", (bridge.SESSIONS.get(DEFAULT) or ("MAIN",))[0])
            since = state.get("since") or since
        try:
            res = gchat.api("GET", f"{gchat.SPACE}/messages", params={
                "filter": f'createTime > "{since}"', "orderBy": "createTime asc", "pageSize": 50})
        except Exception as e:  # network blips, phone sleeping
            print("poll error:", e, flush=True)
            time.sleep(15)
            continue
        for m in res.get("messages", []):
            since = m["createTime"]
            state["since"] = since
            bridge.save(STATE, state)
            text = (m.get("text") or "").strip()
            if m.get("sender", {}).get("name") != gchat.OWNER or not text or text.startswith(gchat.MARK):
                continue
            # Only "cc ..." prompts, /commands, and the eclatkeys keyword are for Claude; plain notes are left alone
            if not (text.lower().startswith("cc ") or text.startswith("/")):
                continue
            # Duplicate guard (2026-12-02): the other host may have answered it before a handoff
            if lease.handled_after(gchat.SPACE, m, owner_any=False):
                print(time.strftime("%H:%M:%S"), "gchat msg already answered, skipped", repr(text[:40]), flush=True)
                continue
            print(time.strftime("%H:%M:%S"), "gchat msg", repr(text[:40]), "->", state["active"], flush=True)
            try:
                handle(state, text, m.get("thread", {}).get("name"))
            except Exception as e:
                print("handle error:", e, flush=True)
        time.sleep(POLL)


if __name__ == "__main__":
    main()
