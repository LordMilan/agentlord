#!/usr/bin/env python3
"""Telegram <-> Claude Code bridge (laptop, or the optional phone module in a proot Ubuntu).

Messages from the one allowed Telegram chat are typed into a Claude tmux session;
Claude's replies come back through <repo>/hooks/tg-hook.sh (Stop/Notification hooks).
"""
import html
import json
import os
import re
import shlex
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import socket

import config  # config/env.secret + config/*.json
import lease
import panetext  # 2026-12-10: pane text without the prompt suggestion
import paths
import tgnet

# IPv6 is often unreachable from a phone: urllib tries the AAAA record first and stalls
# for the full timeout before falling back, so resolve IPv4 only.
_getaddrinfo = socket.getaddrinfo
socket.getaddrinfo = lambda host, port, family=0, *a, **kw: _getaddrinfo(host, port, socket.AF_INET, *a, **kw)

HOME = os.path.expanduser("~")
DIR = paths.ROOT  # runtime root (= the repo root)
CONFIG = config.ENV_FILE  # Telegram secrets now live in config/env.secret; load(CONFIG) still works
STATE = os.path.join(DIR, "state.json")
INBOX = os.path.join(DIR, "inbox")  # photos/files sent from Telegram
PENDING = "/tmp/tg-pending-{}"  # marks a session whose next reply should go to Telegram

# alias -> (tmux session, account, working dir), from config/workspaces.json "sessions" (config.sessions()):
# {"MAIN": {"cwd": "~", "account": "1", "alias": "main", "route_words": ["deploy", ...]}, ...}.
# account = index into config.claude_dirs() ("1" = first dir).
SESSIONS = {}
TOPIC_ROUTES = []  # plain messages matching a session's route_words switch to that session (see handle())
for _name, _v in config.sessions().items():
    _v = _v or {}
    _alias = str(_v.get("alias") or _name.lower())
    SESSIONS[_alias] = (_name, str(_v.get("account") or "1"), os.path.expanduser(str(_v.get("cwd") or "~")))
    _words = [w for w in (_v.get("route_words") or []) if w]
    if _words:
        TOPIC_ROUTES.append((re.compile(r"(?i)\b(" + "|".join(map(re.escape, _words)) + r")\b"), _alias))
DEFAULT_ALIAS = next(iter(SESSIONS), "main")
# sessions whose name starts with one of these already do routed work and are left alone
ROUTED_SESSION_PREFIXES = tuple({SESSIONS[a][0] for _, a in TOPIC_ROUTES}) + ("ORDER",)

# Laptop trigger (optional phone module): a message that STARTS with "laptop" goes to the Claude session
# LAPTOP on the laptop (tmux there) over `ssh laptop`. The laptop helper ~/bin/laptop-session
# (deploy/laptop/claude-telegram-laptop/laptop-session) starts/types/reads that session; its Stop hook sends
# the reply back through ~/bin/tgsend -> this host's tg-send.py as "[LAPTOP] ...". Replying to one, or
# /use laptop, makes LAPTOP the active session; the trigger word alone is one-shot.
LAPTOP = "LAPTOP"
LAPTOP_TRIGGER = re.compile(r"(?is)^\s*laptop\b[\s:,.\-]*(.*)$")
LAPTOP_HELPER = os.path.join(HOME, "bin", "laptop-session")
LAPTOP_PENDING = "/tmp/tg-laptop-pending"  # phone-side: a laptop prompt is in flight (progress pings)
LAPTOP_LOCK = threading.Lock()  # laptop messages are handled off the poll loop, one at a time, in order

HELP = """Claude remote control
/sessions - running Claude sessions (tap one to switch)
/new <alias> [name] - start one (see /help for the aliases); a name adds an extra session, e.g. /new main api
/use <session> - send messages to that session (or just reply to one of its answers)
/screen - last 40 lines of the active session
/esc - press Escape (interrupt Claude)
/now - send queued messages now, without waiting for Claude to finish (ctrl+x ctrl+s)
/key <keys> - raw keys, e.g. /key 1  or  /key Down Enter
/kill <session> - end a session
/active [laptop|phone] - which host runs the bots / switch
laptop <message> - send it to the LAPTOP session on the laptop; /use laptop to stay there
Anything else is typed into the active session (the first configured session is started if none is active).
Other /commands (/usage, /model, /context, ...) go to Claude: you get a screenshot of the result.
Photos and files are saved on this host and handed to Claude with their caption."""


def help_html():
    aliases = ", ".join("<code>%s</code> %s" % (html.escape(a), html.escape(v[0])) for a, v in SESSIONS.items())
    return ("""<b>Claude remote control</b>
Type anything: it goes to the active Claude session (the first configured one starts automatically). Photos and files are passed to Claude.

<b>Sessions</b>
<code>/sessions</code> list, tap one to switch
<code>/new ALIAS</code> start one: """ + aliases + """
<code>/new ALIAS api</code> an extra, separate session
<code>/use NAME</code> switch (or just <i>reply</i> to one of its answers)
<code>/kill NAME</code> end it
<code>laptop do X</code> a message starting with <i>laptop</i> goes to the laptop's Claude; <code>/use laptop</code> to stay there

<b>Claude</b>
<code>/screen</code> see its screen    <code>/esc</code> interrupt
<code>/now</code> send your queued messages now, without waiting for the current step
<code>/key 1</code> answer a menu
<code>/active</code> which host runs the bots; <code>/active laptop</code> / <code>/active phone</code> to switch
<code>/login</code> sign the session in to a Claude account: you get the link, then send <code>/code XXXX</code>
<code>/usage</code>, <code>/model</code>, ... Claude's own commands, answered with a screenshot""")


def tg_cfg():
    """{"token", "pair_code", "chat_id"} of the main Telegram bot (config/env.secret)."""
    return config.telegram("TELEGRAM")


def load(path, default):
    if path == CONFIG:  # legacy callers: bridge.load(bridge.CONFIG, {})
        return tg_cfg()
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def api(cfg, method, **params):
    # getUpdates long-polls for 50s; other calls retry network blips (see tgnet.py)
    if method == "getUpdates":
        return tgnet.call(cfg["token"], method, net_timeout=70, tries=1, **params)
    return tgnet.call(cfg["token"], method, **params)


def send(cfg, text, pre=False, keep=True):
    """Send to the paired chat; if the network is down it is queued and sent later (keep=False drops it)."""
    for i in range(0, max(len(text), 1), 3800):
        chunk = text[i:i + 3800] or "(empty)"
        if pre:
            tgnet.send_message(cfg["token"], keep=keep, chat_id=cfg["chat_id"], parse_mode="HTML",
                               text=f"<pre>{html.escape(chunk)}</pre>")
        else:
            tgnet.send_message(cfg["token"], keep=keep, chat_id=cfg["chat_id"], text=chunk)


def download(cfg, file_id, name_hint):
    """Save a Telegram file into INBOX and return its local path."""
    info = api(cfg, "getFile", file_id=file_id)["result"]
    ext = os.path.splitext(info["file_path"])[1] or os.path.splitext(name_hint)[1]
    os.makedirs(INBOX, exist_ok=True)
    path = os.path.join(INBOX, time.strftime("%Y%m%d-%H%M%S") + "-" + (os.path.splitext(name_hint)[0] or "file") + ext)
    url = f"https://api.telegram.org/file/bot{cfg['token']}/{info['file_path']}"
    with urllib.request.urlopen(url, timeout=120) as r, open(path, "wb") as f:
        f.write(r.read())
    return path


def gemini_keys():
    """Gemini keys for voice transcription: env.secret GEMINI_API_KEYS (comma list)."""
    return [k.strip() for k in (config.get("GEMINI_API_KEYS") or "").split(",") if k.strip()]


def transcribe(path):
    """Voice note -> text with Gemini; rotates keys when one hits its quota."""
    import base64
    with open(path, "rb") as f:
        audio = base64.b64encode(f.read()).decode()
    body = json.dumps({"contents": [{"parts": [
        {"text": "Transcribe this voice message exactly, in the language(s) spoken, each in its own "
                 "script. Output only the transcript."},
        {"inline_data": {"mime_type": "audio/ogg", "data": audio}}]}]}).encode()
    err = "no Gemini key"
    for key in gemini_keys():
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}"
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                res = json.load(r)
            return "".join(p.get("text", "") for p in res["candidates"][0]["content"]["parts"]).strip()
        except urllib.error.HTTPError as e:
            err = f"Gemini HTTP {e.code}"
            if e.code not in (429, 403, 400):
                break
    raise RuntimeError(f"transcription failed: {err}")


def tmux(*args):
    try:
        r = subprocess.run(["tmux", *args], capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        return 1, "tmux timed out"
    return r.returncode, (r.stdout + r.stderr).strip()


def ensure_tmux_server():
    """Start the tmux server with no pipes attached: a server forked from a captured
    subprocess keeps the pipe open and would hang the caller forever."""
    if subprocess.run(["tmux", "list-sessions"], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL).returncode != 0:
        subprocess.run(["tmux", "start-server"], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def live_sessions():
    rc, out = tmux("list-sessions", "-F", "#S")
    return out.splitlines() if rc == 0 else []


CLAUDE_COMMS = ("claude", "node", "bwrap")


def proc_table():
    """{pid: (ppid, comm, args)} of every process (ps works on Linux and macOS)."""
    try:
        out = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,comm=,args="], capture_output=True, text=True,
                             timeout=10).stdout
    except Exception:
        return {}
    t = {}
    for l in out.splitlines():
        p = l.split(None, 3)
        if len(p) >= 3 and p[0].isdigit() and p[1].isdigit():
            t[int(p[0])] = (int(p[1]), os.path.basename(p[2]), p[3] if len(p) > 3 else "")
    return t


def claude_running(name, grace=15, procs=None):
    """2026-12-11: is Claude really running in tmux session <name>? True / False / None (no such session, or the
    process list cannot be read). After Claude exits, the run-*.sh scripts leave a plain shell in the pane, and text
    typed there runs as a shell COMMAND (fresh install: a Google Chat "cc ..." landed in bash). The pane's command or a
    process below the pane's shell must be Claude (claude / node / bwrap). A session younger than `grace` seconds
    counts as running (its script has not started Claude yet). Same rule as the dashboard's activity.claude_alive."""
    rc, out = tmux("list-panes", "-t", "=" + name + ":", "-F", "#{pane_pid}|#{pane_current_command}|#{session_created}")
    if rc or not out.strip():
        return None
    t = None
    for line in out.strip().splitlines():
        pid, cmd, created = (line.split("|") + ["", "", ""])[:3]
        if os.path.basename(cmd) in CLAUDE_COMMS:
            return True
        if created.isdigit() and time.time() - int(created) < grace:
            return True
        t = t if t is not None else (procs if procs is not None else proc_table())
        if not t:
            return None
        kids, todo, seen = {}, [int(pid)] if pid.isdigit() else [], set()
        for p, (pp, _, _) in t.items():
            kids.setdefault(pp, []).append(p)
        while todo:
            x = todo.pop()
            if x in seen:
                continue
            seen.add(x)
            _, comm, args = t.get(x, (0, "", ""))
            if comm in CLAUDE_COMMS or re.search(r"(^|/)claude(\s|$)", args):
                return True
            todo += kids.get(x, [])
    return False


def alias_for(name):
    """tmux session name -> its SESSIONS alias (MAIN -> the default alias), or None."""
    return next((a for a, v in SESSIONS.items() if v[0] == name), None)


def drop_if_dead(name):
    """End tmux session <name> when only a shell is left in it (Claude exited), so the caller starts it again
    (resuming its conversation) instead of typing into the shell. True when it was ended."""
    if name and name in live_sessions() and claude_running(name) is False:
        tmux("kill-session", "-t", "=" + name)
        print(time.strftime("%H:%M:%S"), name, "had only a shell left (Claude exited): ended it to start again",
              flush=True)
        return True
    return False


def owner_cwd(cwd):
    """Where an owner session starts. Claude never remembers "trust this folder" for the home folder itself ("Yes
    lasts for this session only"), so a bot-started session in ~ hangs on that dialog with nobody at the keyboard.
    A session configured for ~ (the default MAIN) therefore starts in the default project folder from the "Your
    projects" round (config/workdirs.json default) when there is one."""
    home = os.path.realpath(os.path.expanduser("~"))
    if os.path.realpath(os.path.expanduser(cwd)) != home:
        return cwd
    try:
        import workdirs
        r = workdirs.resolve(workspace="me")
        if r.get("cwd") and os.path.isdir(r["cwd"]) and os.path.realpath(r["cwd"]) != home:
            return r["cwd"]
    except Exception:
        pass
    return cwd


def _own_session(sid_file, cwd, cdir):
    """The id this owner session ran under last time, when its transcript still exists (else None: start fresh)."""
    try:
        with open(sid_file) as f:
            sid = f.read().strip()
    except OSError:
        return None
    if not re.fullmatch(r"[0-9a-f-]{36}", sid):
        return None
    import workdirs
    base = os.path.expanduser(cdir) if cdir else os.path.join(HOME, ".claude")
    return sid if os.path.exists(os.path.join(base, "projects", workdirs.encode(cwd), sid + ".jsonl")) else None


def start_session(state, alias, suffix=""):
    """Start (or reuse) the tmux session for an alias and make it active; returns an error or None.
    A suffix makes an extra, separate session (e.g. clg + "api" -> GLOBAL-api) that starts fresh."""
    name, acct, cwd = SESSIONS[alias]
    cwd = owner_cwd(cwd)
    if suffix:
        name = f"{name}-{suffix}"
    ensure_tmux_server()
    if name not in live_sessions():
        # A launcher script (not an inline command) is what reliably starts Claude in tmux here;
        # if Claude exits, a shell stays so /screen can show why.
        script = os.path.join(DIR, f"run-{name}.sh")
        # worker safety (core/safety.py, Settings > Safety): the owner profile's permission mode / sandbox / limits
        import safety
        import claude_login as _cl  # (this module has its own claude_login() function)
        cdir = config.claude_dir(acct)
        ok, why = _cl.guard(cdir, who=name)
        if not ok:  # never start a Claude that would sit at the sign-in screen
            return why + " (or send /login here)"
        cl = f"{HOME}/.local/bin/claude"
        # Resume THIS session's own conversation after a restart/reboot, by id. Never `--continue`: that takes the
        # folder's most recent conversation, which can be a teammate's worker started in the same project folder
        # (fresh install, 2026-12-10: MAIN picked up the Teams worker's chat and its rules).
        sid_file = os.path.join(DIR, "run", f"{name}.sid")
        new_sid = str(uuid.uuid4())
        fresh = safety.launch_line("owner", cwd, cdir, pre=["--session-id", new_sid], claude=cl, reply=True)
        keep = f"echo {new_sid} > {shlex.quote(sid_file)}\n{fresh}\n"
        old = _own_session(sid_file, cwd, cdir) if not suffix else None
        with open(script, "w") as f:
            f.write("#!/bin/bash -l\n"
                    f"cd {cwd}\n"
                    f"{_cl.env_line(cdir)}\n"
                    f". {shlex.quote(os.path.join(DIR, 'scripts', 'claude-env.sh'))}\n"
                    f"export AGENT_PROFILE=owner AGENT_SESSION={name}\n"
                    # extra named sessions start fresh so they don't take over the main one's chat
                    + (safety.launch_line("owner", cwd, cdir, pre=["--resume", old], claude=cl, reply=True)
                       + " || {\n" + keep + "}\n" if old else keep)
                    + 
                    'echo "Claude exited ($?). Send /new to restart."\n'
                    "exec bash -l\n")
        os.chmod(script, 0o700)
        rc, out = tmux("new-session", "-d", "-s", name, "-x", "200", "-y", "50", script)
        if rc:
            return f"Could not start {name}: {out}"
    state["active"] = name
    save(STATE, state)
    return None


def capture(*args):
    """capture-pane as plain text without Claude Code's grey prompt suggestion (core/panetext.py, 2026-12-10):
    a suggestion in the input box is not unsent text, so submit() never presses Enter on it."""
    rc, out = tmux("capture-pane", "-e", *args)
    return rc, panetext.plain(out)


def is_busy(name):
    # the status line is truncated when a narrow client (the phone) is attached: "esc to int…"
    _, out = capture("-p", "-t", name)
    return "esc to int" in out


def activity(name):
    """One-line summary of what Claude is doing: its spinner line plus the latest tool call."""
    _, out = capture("-p", "-t", name, "-S", "-60")
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    spinner = next((l for l in reversed(lines) if re.search(r"\(\d+m? ?\d*s", l) and "…" in l), "")
    tool = next((l for l in reversed(lines) if l.startswith("●")), "")
    return "\n".join(x[:200] for x in (tool, spinner) if x)


def progress_loop(cfg):
    """While a Telegram prompt is still being worked on, post a short status every 3 minutes."""
    started = {}
    laptop_last = 0.0
    while True:
        time.sleep(30)
        try:
            laptop_last = laptop_progress(cfg, laptop_last)
        except Exception as e:
            print("laptop progress error:", e, flush=True)
        try:
            for name in live_sessions():
                marker = PENDING.format(name)
                if not os.path.exists(marker) or not is_busy(name):
                    started.pop(name, None)
                    continue
                last = started.setdefault(name, time.time())
                if time.time() - last >= 180:
                    started[name] = time.time()
                    mins = int((time.time() - os.path.getmtime(marker)) // 60)
                    send(cfg, f"[{name}] still working ({mins}m)\n{activity(name)}", keep=False)
        except Exception as e:
            print("progress error:", e, flush=True)


def wait_ready(name, timeout=120):
    """Claude takes a while to boot in proot; keys sent before its prompt is up are lost."""
    end = time.time() + timeout
    while time.time() < end:
        _, out = capture("-p", "-t", name)
        # Claude's input box is the "❯" prompt line; it shows at any width, unlike the status line
        # ...but a first-run dialog (folder trust etc.) also uses "❯" for its options ("enter to confirm" is lower
        # case in Claude Code 2.1.34x: the old case-sensitive check took the trust dialog for a ready prompt)
        if "enter to confirm" not in out.lower() and any(l.lstrip().startswith("❯") for l in out.splitlines()):
            return claude_running(name) is not False  # a "❯" left on screen above a bare shell is not a prompt
        if claude_running(name) is False:
            return False
        time.sleep(1)  # 2026-12-10: 1 s, the prompt is typed in sooner
    return False


def submit(name, text):
    """Type text into Claude's input box and press Enter. In proot an Enter that lands right after
    the typed text is sometimes swallowed (the text then sits in the box unsent), so check the box
    and press Enter again until it is empty. Never types into a pane where Claude is not running (only a shell left:
    the text would run as a command); returns False then."""
    if claude_running(name) is False:
        print(time.strftime("%H:%M:%S"), "not typed into", name, "- Claude is not running there", flush=True)
        return False
    tmux("send-keys", "-t", name, "-l", text)
    time.sleep(0.3)
    tmux("send-keys", "-t", name, "Enter")
    # A long paste shows as "[Pasted text #1 +N lines]" instead of the text, and under proot it can
    # take well over 8 s to settle before an Enter registers, so look for either and keep trying.
    probe = text.strip().splitlines()[0][:20] if text.strip() else ""
    for _ in range(30):
        time.sleep(2)
        _, out = capture("-p", "-t", name)
        box = [l for l in out.splitlines() if l.lstrip().startswith("❯")]
        if not box:
            return
        last = box[-1]
        if "[Pasted text" not in last and (not probe or probe not in last):
            return
        tmux("send-keys", "-t", name, "C-m")
    log_submit_stuck(name)


def log_submit_stuck(name):
    """Still unsent after 60 s: tell the owner instead of failing silently."""
    try:
        send(load(CONFIG, {}), f"[{name}] message is still sitting unsent in the input box. /use {name} then /key Enter")
    except Exception as e:
        print("submit stuck, and Telegram notify failed:", e, flush=True)


def claude_command(cfg, active, text):
    """Send a Claude /command and return a snapshot of the screen. Panels such as /usage or
    /model hide the chat and never end a turn, so they are closed again with Escape."""
    if not wait_ready(active, timeout=60):
        return send(cfg, f"{active} is busy or showing a dialog; try /esc first.")
    tmux("send-keys", "-t", active, "-l", text)
    time.sleep(0.3)
    tmux("send-keys", "-t", active, "Enter")
    time.sleep(4)
    _, out = capture("-p", "-t", active)
    send(cfg, "\n".join(l for l in out.splitlines() if l.strip())[-3500:] or "(nothing on screen)", pre=True)
    if is_busy(active):
        open(PENDING.format(active), "w").close()  # it started a real turn: the reply comes later
        send(cfg, "That started a task; the reply comes when it's done.")
    elif not any(l.lstrip().startswith("❯") for l in out.splitlines()):
        tmux("send-keys", "-t", active, "Escape")
        send(cfg, "(closed that panel so the chat is usable again)")


LOGIN_LOCK = threading.Lock()  # /login and /code run off the poll loop, one at a time
LOGIN_SCREEN = re.compile(r"(?i)paste code|press enter to retry|oauth error|select login method|login method")
LOGIN_FAILED = re.compile(r"(?i)oauth error|invalid code|press enter to retry|login failed")


def screen_bottom(name, lines=14):
    """The bottom of the pane, where Claude draws dialogs (the chat above may quote the same words)."""
    _, out = capture("-p", "-J", "-t", name)
    return "\n".join([l for l in out.splitlines() if l.strip()][-lines:])


def close_login_screen(name):
    """Escape out of a login dialog left open (e.g. "Press Enter to retry" after a bad code)."""
    for _ in range(3):
        if not LOGIN_SCREEN.search(screen_bottom(name)):
            return
        tmux("send-keys", "-t", name, "Escape")
        time.sleep(1.5)


def in_background(cfg, fn, *args):
    """Run a slow login step in a thread so /screen, /esc and /key keep answering meanwhile."""
    if not LOGIN_LOCK.acquire(blocking=False):
        return send(cfg, "A login step is already running; wait for its reply (/screen shows the session).")

    def run():
        try:
            fn(cfg, *args)
        except Exception as e:
            print("login error:", e, flush=True)
            send(cfg, f"Login step failed: {e}. /screen shows the session, /esc closes a stuck dialog.")
        finally:
            LOGIN_LOCK.release()
    threading.Thread(target=run, daemon=True).start()


def claude_code(cfg, active, code):
    """/code: paste the browser's code into the open login screen; on rejection close the dialog
    so the session isn't left stuck on "Press Enter to retry"."""
    code = "".join(code.split())  # Telegram copies can carry stray spaces/newlines
    bottom = screen_bottom(active)
    if LOGIN_FAILED.search(bottom):
        close_login_screen(active)
        return send(cfg, "The last login attempt had already failed, so I closed it. Send /login for a fresh link.")
    if not re.search(r"(?i)paste code", bottom):
        return send(cfg, f"{active} isn't waiting for a login code. Send /login first.")
    # Pasted as one bracketed paste: typing a long code key by key can drop characters in proot
    tmux("set-buffer", "-b", "tgcode", "--", code)    # never logged or echoed back
    tmux("paste-buffer", "-p", "-d", "-b", "tgcode", "-t", active)
    time.sleep(0.5)
    tmux("send-keys", "-t", active, "Enter")
    for _ in range(20):
        time.sleep(2)
        bottom = screen_bottom(active)
        if re.search(r"(?i)login successful|logged in as|press enter to continue", bottom):
            tmux("send-keys", "-t", active, "Enter")
            time.sleep(2)
            return send(cfg, screen_bottom(active) or "(nothing on screen)", pre=True)
        if LOGIN_FAILED.search(bottom):
            close_login_screen(active)
            return send(cfg, bottom + "\n\nCode rejected; I closed the login screen. Send /login for a fresh "
                        "link and use the code from that page (each /login makes a new one).", pre=True)
    send(cfg, (screen_bottom(active) or "(nothing on screen)") + "\n\nNo result after 40s. /screen to check, /esc to cancel.", pre=True)


def oauth_url(screen):
    """Claude prints the sign-in URL with hard line breaks (not tmux wrapping, so -J does not
    help): take the line with the URL and append the following space-free lines."""
    lines = screen.splitlines()
    for i in range(len(lines) - 1, -1, -1):
        if "https://" in lines[i] and "oauth/authorize" in lines[i]:
            u = lines[i][lines[i].index("https://"):].strip()
            for nxt in lines[i + 1:]:
                n = nxt.strip()
                if not n or " " in n:
                    break
                u += n
            return u if "state=" in u else None
    return None


LOGIN = "LOGIN"


def config_dir_of(session):
    """CLAUDE_CONFIG_DIR of the Claude running in a tmux session (default: the first configured dir)."""
    _, pid = tmux("display-message", "-p", "-t", session, "#{pane_pid}")
    pids = [pid.strip()]
    try:
        pids += subprocess.run(["pgrep", "-P", pid.strip()], capture_output=True, text=True).stdout.split()
    except Exception:
        pass
    for p in pids:
        try:
            env = open(f"/proc/{p}/environ", "rb").read().split(b"\0")
        except OSError:
            continue
        for e in env:
            if e.startswith(b"CLAUDE_CONFIG_DIR="):
                return e.split(b"=", 1)[1].decode()
    return config.claude_dir("1")


def claude_login(cfg, active):
    """/login: run Claude's login in a separate, very wide tmux session (LOGIN) so the sign-in
    URL is never wrapped or cut, and a busy chat session cannot interrupt it. The login is
    written to the account's config dir, so every session on that account switches."""
    cdir = config_dir_of(active) if active else config.claude_dir("1")
    tmux("kill-session", "-t", LOGIN)
    import safety  # owner profile (permission mode; a sandbox never binds the whole home)
    import claude_login as _cl
    cmd = (f"cd {HOME} && {_cl.env_line(cdir)} && BROWSER=true AGENT_PROFILE=owner "
           + safety.launch_line("owner", HOME, cdir, claude=f"{HOME}/.local/bin/claude") + "; bash -l")
    rc, out = tmux("new-session", "-d", "-s", LOGIN, "-x", "1000", "-y", "60", cmd)
    if rc:
        return send(cfg, f"Could not start the login screen: {out}")
    if not wait_ready(LOGIN, timeout=120):
        return send(cfg, "Claude didn't start for the login. /screen won't show it; check tmux session LOGIN.")
    tmux("send-keys", "-t", LOGIN, "-l", "/login")
    time.sleep(0.5)
    tmux("send-keys", "-t", LOGIN, "Enter")
    url, picked = None, False
    for _ in range(25):
        time.sleep(2)
        _, out = capture("-p", "-J", "-t", LOGIN, "-S", "-80")
        url = oauth_url(out)
        if url:
            break
        if not picked and re.search(r"(?i)claude account with subscription", out):
            tmux("send-keys", "-t", LOGIN, "Enter")      # the first option is selected by default
            picked = True
    if not url:
        _, out = capture("-p", "-t", LOGIN)
        return send(cfg, "No sign-in link showed up. Login screen:\n" + "\n".join(l[:200] for l in out.splitlines() if l.strip())[-2500:], pre=True)
    send(cfg, f"Login for {os.path.basename(cdir)}. Open this, sign in with the account you want, then send /code <the code it shows>:")
    return api(cfg, "sendMessage", chat_id=cfg["chat_id"], text=url, disable_web_page_preview=True)


def laptop_run(args, text=None, timeout=60):
    """Run the laptop helper over ssh; returns (rc, output). rc 255 = laptop unreachable.
    When this bridge runs ON the laptop (lease.HOST, 2026-12-02) the helper runs locally."""
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=12", "laptop", LAPTOP_HELPER, *args]
    if lease.HOST == "laptop":
        cmd = [LAPTOP_HELPER, *args]
    try:
        r = subprocess.run(cmd, input=text, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return 255, "ssh timed out"
    return r.returncode, (r.stdout + r.stderr).strip()


LAPTOP_INBOX = os.path.join(HOME, "claude-telegram-laptop", "inbox")  # on the laptop (deploy/laptop/claude-telegram-laptop)


def laptop_copy_files(cfg, text):
    """Photos/files/voice notes saved on the phone are copied to the laptop and the path rewritten."""
    if lease.HOST == "laptop":
        return text  # already on the laptop
    for path in set(re.findall(r"(" + re.escape(INBOX) + r"/[^\s\]]+)", text)):
        dest = f"{LAPTOP_INBOX}/{os.path.basename(path)}"
        try:
            subprocess.run(["ssh", "-o", "BatchMode=yes", "laptop", "mkdir", "-p", LAPTOP_INBOX],
                           capture_output=True, timeout=30)
            ok = subprocess.run(["scp", "-q", "-o", "BatchMode=yes", path, f"laptop:{dest}"],
                                capture_output=True, timeout=300).returncode == 0
        except subprocess.TimeoutExpired:
            ok = False
        if ok:
            text = text.replace(path, dest)
        else:
            send(cfg, f"[{LAPTOP}] could not copy {os.path.basename(path)} to the laptop; sending the text only.")
    return text


def laptop_reachable():
    if lease.HOST == "laptop":
        return True
    try:
        return subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "laptop", "true"],
                              capture_output=True, timeout=25).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def laptop_send(cfg, text):
    """Forward one prompt to the LAPTOP session (runs in a thread)."""
    with LAPTOP_LOCK:
        if not laptop_reachable():
            return send(cfg, f"[{LAPTOP}] laptop not reachable, message not delivered: {text[:200]}")
        send(cfg, f"[{LAPTOP}] Got it, sending to the laptop.")
        text = laptop_copy_files(cfg, text)
        rc, out = laptop_run(["submit"], text=text, timeout=240)
        if rc == 255:
            return send(cfg, f"[{LAPTOP}] laptop not reachable ({out[:200]}), message may not have arrived. /screen to check.")
        if rc:
            return send(cfg, f"[{LAPTOP}] {out[-500:] or 'failed'} (rc {rc}). /screen to look.")
        open(LAPTOP_PENDING, "w").close()
        if out.endswith("queued"):
            send(cfg, f"[{LAPTOP}] Queued, the laptop session is still working on the previous message.")


def laptop_bg(cfg, fn, *args):
    def run():
        try:
            fn(cfg, *args)
        except Exception as e:
            print("laptop error:", e, flush=True)
            try:
                send(cfg, f"[{LAPTOP}] error: {e}")
            except Exception:
                pass
    threading.Thread(target=run, daemon=True).start()


def laptop_command(cfg, cmd, arg):
    """/screen /esc /key /now /new /kill while LAPTOP is the target (runs in a thread)."""
    with LAPTOP_LOCK:
        if cmd == "/screen":
            rc, out = laptop_run(["screen", "40"])
        elif cmd == "/esc":
            rc, out = laptop_run(["keys", "Escape"])
        elif cmd == "/now":
            rc, out = laptop_run(["keys", "C-x", "C-s"])
        elif cmd == "/key":
            rc, out = laptop_run(["keys", *arg.split()])
        elif cmd == "/new":
            rc, out = laptop_run(["ensure"], timeout=150)
        elif cmd == "/kill":
            rc, out = laptop_run(["kill"])
        else:
            rc, out = laptop_run(["status"])
        if rc == 255:
            return send(cfg, f"[{LAPTOP}] laptop not reachable")
        if cmd in ("/key", "/now", "/esc") and rc == 0:
            open(LAPTOP_PENDING, "w").close()
        send(cfg, f"[{LAPTOP}] " + (out.rstrip() or "(nothing on screen)"), pre=(cmd == "/screen"))


def laptop_progress(cfg, last):
    """Called from progress_loop: a "still working" ping for the laptop every 3 minutes."""
    if not os.path.exists(LAPTOP_PENDING):
        return last
    if time.time() - last < 180:
        return last
    rc, out = laptop_run(["progress"], timeout=30)
    if rc == 0 and out.startswith("idle"):
        os.remove(LAPTOP_PENDING)
    elif rc == 0 and out:
        send(cfg, f"[{LAPTOP}] still {out}", keep=False)
    return time.time()


BOT_HOST = os.path.join(paths.CORE, "bot_host.py")


def active_cmd(cfg, target):
    """/active = status; /active laptop|phone = move every bot there (cursors copied, Telegram [HANDOFF])."""
    if not target:
        r = subprocess.run(["python3", BOT_HOST, "status"], capture_output=True, text=True, timeout=60)
        return send(cfg, (r.stdout + r.stderr).strip() + "\n\nSwitch: /active laptop  or  /active phone", pre=True)
    if target not in ("laptop", "phone"):
        return send(cfg, "Use /active laptop or /active phone (/active alone shows the status).")
    if target == lease.HOST:
        return send(cfg, f"{target} is already active (this message was handled there).")

    def run():
        send(cfg, f"Handing over to {target}: waiting for the bots here to go idle, copying cursors...")
        r = subprocess.run(["python3", BOT_HOST, "release", f"/active {target} from Telegram"],
                           capture_output=True, text=True, timeout=400)
        if r.returncode:
            send(cfg, f"Handover failed (rc {r.returncode}):\n{(r.stdout + r.stderr)[-1500:]}", pre=True)
    threading.Thread(target=run, daemon=True).start()


def handle(cfg, state, text):
    cmd, _, arg = text.strip().partition(" ")
    arg = arg.strip()
    active = state.get("active")

    m = LAPTOP_TRIGGER.match(text)
    if m:  # "laptop <message>": one-shot to the laptop session, the active phone session stays
        rest = m.group(1).strip()
        if not rest:
            return send(cfg, "Start a message with 'laptop' to talk to the laptop session, e.g. 'laptop post the video'. /use laptop to stay there.")
        if rest.startswith("/") and rest.split()[0] in ("/screen", "/esc", "/key", "/now", "/new", "/kill"):
            c, _, a = rest.partition(" ")
            return laptop_bg(cfg, laptop_command, c, a.strip())
        return laptop_bg(cfg, laptop_send, rest)

    if cmd == "/active":  # which host runs the bots (2026-12-02): /active, /active laptop, /active phone
        return active_cmd(cfg, arg.lower())
    if cmd in ("/start", "/help"):
        return api(cfg, "sendMessage", chat_id=cfg["chat_id"], parse_mode="HTML",
                   text=help_html() + f"\n\nActive: <code>{html.escape(active or 'none')}</code>")
    if cmd == "/sessions":
        live = [x for x in live_sessions() if x != "KEEPER"]
        rc, st = laptop_run(["status"], timeout=20)
        live.append(LAPTOP)
        lines = [("> " if x == active else "  ") + x for x in live]
        lines[-1] += "  (laptop: " + (st if rc == 0 else "not reachable") + ")"
        buttons = [[{"text": ("✓ " if x == active else "") + x, "callback_data": f"use:{x}"}] for x in live]
        return api(cfg, "sendMessage", chat_id=cfg["chat_id"], text="\n".join(lines) + "\n\nTap to switch:",
                   reply_markup=json.dumps({"inline_keyboard": buttons}))
    if cmd == "/new":
        alias, _, suffix = arg.partition(" ")
        if alias.lower() == "laptop":
            state["active"] = LAPTOP
            save(STATE, state)
            return laptop_bg(cfg, laptop_command, "/new", "")
        if alias not in SESSIONS:
            return send(cfg, "Unknown alias. Try: " + ", ".join(sorted(SESSIONS)) + "\nExtra session: /new <alias> api")
        err = start_session(state, alias, suffix.strip().replace(" ", "-"))
        return send(cfg, err or f"{state['active']} started and active. Give it ~20s to boot, then just type.")
    if cmd == "/use":
        if arg.lower() == "laptop":
            state["active"] = LAPTOP
            save(STATE, state)
            return send(cfg, f"Active: {LAPTOP} (the laptop). Plain messages now go there.")
        if arg not in live_sessions():
            return send(cfg, f"No session '{arg}'. /sessions lists them.")
        state["active"] = arg
        save(STATE, state)
        return send(cfg, f"Active: {arg}")
    if cmd == "/kill" and arg.lower() == "laptop":
        if state.get("active") == LAPTOP:
            state["active"] = None
            save(STATE, state)
        return laptop_bg(cfg, laptop_command, "/kill", "")
    if cmd == "/kill":
        tmux("kill-session", "-t", arg)
        if state.get("active") == arg:
            state["active"] = None
            save(STATE, state)
        return send(cfg, f"Killed {arg}")

    if active == LAPTOP:  # /use laptop or a reply to a [LAPTOP] message
        if cmd in ("/screen", "/esc", "/now", "/key"):
            return laptop_bg(cfg, laptop_command, cmd, arg)
        if cmd in ("/login", "/code"):
            return send(cfg, "/login and /code work on phone sessions only; /use another session first.")
        topic = next((a for rx, a in TOPIC_ROUTES if rx.search(text)), None)
        if not topic:
            return laptop_bg(cfg, laptop_send, text)
        # routed words keep going to their own session on this host
        err = start_session(state, topic)
        if err:
            return send(cfg, err)
        active = state["active"]
        send(cfg, f"Routed to {active}. 'laptop ...' or /use laptop to go back to the laptop.")

    dead = drop_if_dead(active)  # 2026-12-11: Claude exited there; start it again instead of typing into the shell
    if not active or active not in live_sessions():
        err = start_session(state, alias_for(active) or DEFAULT_ALIAS) if dead else start_session(state, DEFAULT_ALIAS)
        if err:
            return send(cfg, err)
        active = state["active"]
        send(cfg, f"Started {active}. Booting, your message is queued.")
    if cmd == "/screen":
        _, out = capture("-p", "-t", active, "-S", "-40")
        return send(cfg, out.rstrip(), pre=True)
    if cmd == "/esc":
        tmux("send-keys", "-t", active, "Escape")
        return send(cfg, "Sent Escape")
    if cmd == "/now":
        # Messages typed while Claude works are queued; ctrl+x ctrl+s hands them over right away
        tmux("send-keys", "-t", active, "C-x", "C-s")
        open(PENDING.format(active), "w").close()
        return send(cfg, f"[{active}] Sent the queued messages now.")
    if cmd == "/key":
        tmux("send-keys", "-t", active, *arg.split())
        open(PENDING.format(active), "w").close()
        return send(cfg, f"Sent keys: {arg}")

    if cmd == "/login":
        return in_background(cfg, claude_login, active)
    if cmd == "/code":
        if not arg:
            return send(cfg, "Send it as: /code <the code from the browser>")
        if LOGIN not in live_sessions():
            return send(cfg, "No login is waiting. Send /login first.")
        tmux("send-keys", "-t", LOGIN, "-l", arg)    # never logged or echoed back
        time.sleep(0.3)
        tmux("send-keys", "-t", LOGIN, "Enter")
        ok = False
        for _ in range(20):
            time.sleep(2)
            _, out = capture("-p", "-J", "-t", LOGIN)
            if re.search(r"(?i)login successful|logged in as", out):
                ok = True
                tmux("send-keys", "-t", LOGIN, "Enter")
                time.sleep(2)
                break
            if re.search(r"(?i)invalid|error|failed|expired", out):
                break
        tail = "\n".join(l[:200] for l in out.splitlines() if l.strip())[-1200:]
        if ok:
            tmux("kill-session", "-t", LOGIN)
            return send(cfg, "Logged in. Every session on this account now uses it.\n" + tail, pre=True)
        return send(cfg, tail or "(nothing on screen)", pre=True)

    if text.startswith("/"):  # a Claude command (/usage, /model, /compact, ...), not a prompt
        return claude_command(cfg, active, text)

    # Topic routing: a message matching a session's route_words goes to that session, which keeps that
    # context, instead of whichever session happens to be active.
    for rx, alias in TOPIC_ROUTES:
        if rx.search(text) and not active.startswith(ROUTED_SESSION_PREFIXES):
            err = start_session(state, alias)
            if err:
                send(cfg, err)
                break
            active = state["active"]
            send(cfg, f"Routed to {active}. Reply to another session's answer or /use to switch back.")
            break

    # Plain message: acknowledge first, then wait for Claude's input box and type it
    busy = is_busy(active)
    send(cfg, f"Queued - {active} is still working on your previous message." if busy
         else f"Got it, working on it ({active}).")
    if not wait_ready(active):
        return send(cfg, f"{active} isn't showing Claude's prompt after 2 min. /screen to look.")
    open(PENDING.format(active), "w").close()
    submit(active, text)


def _deny(source, who, why, text=""):
    try:
        import access
        access.denied(source, who, why, text)
    except Exception:
        print("ignored message from chat", who, flush=True)


def main():
    # This proot lives as long as the bridge, so owning the tmux server here keeps
    # sessions alive after the Termux window (or SSH) that attached to them closes.
    ensure_tmux_server()
    cfg = load(CONFIG, {})
    state = load(STATE, {})
    threading.Thread(target=progress_loop, args=(cfg,), daemon=True).start()
    offset = state.get("offset", 0)
    fails = 0
    gate = lease.Gate("telegram-bridge")
    while True:
        # Only the lease holder calls getUpdates (2026-12-02); the standby host idles here.
        if gate.wait():
            state.clear()
            state.update(load(STATE, {}))  # the old host's offset/active session, copied at handoff
            offset = max(offset, state.get("offset", 0)) if offset else state.get("offset", 0)
        try:
            res = api(cfg, "getUpdates", offset=offset, timeout=50 if lease.is_active("telegram-bridge") else 1)
        except Exception as e:  # network blips, phone sleeping
            fails += 1
            if fails == 1 or fails % 20 == 0:  # don't flood the log during a long outage
                print("poll error:", e, flush=True)
            time.sleep(min(5 * fails, 30))
            continue
        if fails:
            print(time.strftime("%H:%M:%S"), f"network back after {fails} failed polls", flush=True)
            fails = 0
        tgnet.flush_outbox(cfg["token"])
        for upd in res.get("result", []):
            offset = upd["update_id"] + 1
            state["offset"] = offset
            save(STATE, state)
            cb = upd.get("callback_query")
            if cb and cfg.get("chat_id") and cb.get("message", {}).get("chat", {}).get("id") == cfg["chat_id"]:
                if cb.get("data", "").startswith("use:") and (cb["data"][4:] == LAPTOP or cb["data"][4:] in live_sessions()):
                    state["active"] = cb["data"][4:]
                    save(STATE, state)
                    api(cfg, "answerCallbackQuery", callback_query_id=cb["id"], text=f"Active: {state['active']}")
                    send(cfg, f"Active: {state['active']}")
                continue
            msg = upd.get("message") or {}
            chat = msg.get("chat", {}).get("id")
            text = msg.get("text") or msg.get("caption") or ""
            # Replying to one of Claude's answers ("[GLOBAL-api] ...") sends this message to that session
            tag = re.match(r"^\[([A-Za-z0-9][\w.-]*)\]", (msg.get("reply_to_message") or {}).get("text") or "")
            if tag and chat == cfg.get("chat_id") and (tag.group(1) == LAPTOP or tag.group(1) in live_sessions()):
                state["active"] = tag.group(1)
                save(STATE, state)
            if not cfg.get("chat_id"):
                # First pairing: only a message carrying the pairing code is accepted
                # (a private chat only, and only with a pair code that is set; anything else: logged, no reply)
                print("unpaired message from chat", chat, repr(text[:20]), flush=True)
                code = str(cfg.get("pair_code") or "").strip()
                if code and text.strip() == code and msg.get("chat", {}).get("type") == "private":
                    cfg["chat_id"] = chat
                    config.set_secret("TELEGRAM_CHAT_ID", chat)
                    send(cfg, "Paired.")
                    api(cfg, "sendMessage", chat_id=cfg["chat_id"], text=help_html(), parse_mode="HTML")
                else:
                    _deny("telegram", chat, "not paired yet (send the pair code from config/env.secret)", text)
                continue
            if chat != cfg["chat_id"]:  # ALLOWLIST: only the paired chat (the owner) reaches a session
                _deny("telegram", chat, "not the paired chat", text)
                continue
            lag = int(time.time() - msg.get("date", time.time()))
            print(time.strftime("%H:%M:%S"), f"msg lag={lag}s", repr("/code ***" if text.startswith("/code") else text[:40]), flush=True)
            try:
                media = msg.get("video") or msg.get("animation") or msg.get("video_note")
                if msg.get("photo") or msg.get("document") or media:
                    if msg.get("photo"):
                        path = download(cfg, msg["photo"][-1]["file_id"], "photo.jpg")
                    elif media:
                        if media.get("file_size", 0) > 20 * 1024 * 1024:  # Bot API download limit
                            send(cfg, "That video is over 20 MB, which bots can't download. Send a link "
                                      "(YouTube/Instagram/TikTok/Drive) or a shorter clip instead.")
                            continue
                        path = download(cfg, media["file_id"], media.get("file_name", "video.mp4"))
                    else:
                        doc = msg["document"]
                        path = download(cfg, doc["file_id"], doc.get("file_name", "file"))
                    text = f"[Attached file from Telegram: {path} - read it] {text}".strip()
                voice = msg.get("voice") or msg.get("audio")
                if voice and not text:
                    path = download(cfg, voice["file_id"], "voice.ogg")
                    heard = transcribe(path)
                    send(cfg, f"🎤 {heard}")
                    text = f"[Voice message from Telegram, transcribed: {path}] {heard}"
                if not text:
                    continue
                handle(cfg, state, text)
            except Exception as e:
                print("handle error:", e, flush=True)
                note = (f"Network dropped while handling {text[:40]!r}, please resend it."
                        if tgnet.transient(e) else f"Error: {e}")
                try:
                    send(cfg, note)
                except Exception:
                    pass


if __name__ == "__main__":
    main()
