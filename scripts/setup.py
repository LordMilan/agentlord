#!/usr/bin/env python3
"""Setup helper for INSTALL_WITH_AI.md: each step is ONE plain command, so the installing Claude does not need
compound shell lines, shell variables or heredocs (each of those makes Claude Code ask for permission).
Every subcommand only reads, or writes your own gitignored files under config/. Secrets are never printed.

  python3 scripts/setup.py check                       machine check: tools, versions, Claude login, ports, config
                                                       (missing dependencies listed with the exact fix)
  python3 scripts/setup.py deps [--install [id ...]]   dependencies only; --install runs the user-level fixes
                                                       (node, cryptography, claude, msteams; no sudo, idempotent)
  python3 scripts/setup.py owner "Alex" [--tz Europe/Berlin] [--claude-dir ~/.claude]   -> config/owner.json
  python3 scripts/setup.py brand "AgentLord" [--sub "my command center"]               -> config/brand.json
  python3 scripts/setup.py conn gchat|teams|telegram on|off [--alias WORK] [--poll 20] [--notes-chat 48:notes]
                                                                                       -> config/connections.json
  python3 scripts/setup.py safety [--owner acceptEdits] [--teammate default] [--limits suggested|none]
                                                                                       -> config/local/safety.json
  python3 scripts/setup.py gchat-cred <path to the Google OAuth file>   copy it to config/local/google-owner.json
                                                                       (mode 600) and point people.json at it
  python3 scripts/setup.py gchat-spaces                list your Google Chat spaces (name, type, id)
  python3 scripts/setup.py gchat-notes [--create "Claude notes" --yes] [--space spaces/...]
                                                       use (or create) a space with only you as your notes space:
                                                       sets people.json chat_orders.notes_space + owner.user
  python3 scripts/setup.py teams-chats                 list your Teams chats with ids (+ your own notes chat)
  python3 scripts/setup.py teams-me                    your own Teams identity (msteams me: MRI, email, full name)
                                                       -> config/owner.json "teams" (how the bots know your messages)
  python3 scripts/setup.py teams-person "<name or email>" [--key k] [--level read-only|changes|full] [--rules "..."]
                                                       look the person up in Teams and add them with MRI + email +
                                                       full display name (never just a typed name); ambiguous names
                                                       list the matches, then give the email
  python3 scripts/setup.py reply-style keep|show      keep the default chat reply style (writes config/rules/
                                                       reply-gchat.md + reply-teams.md, never over their own) / print it
  python3 scripts/setup.py folder ~/agentlord-work     create a worker folder (inside your home folder)
  python3 scripts/setup.py projects [--depth 3] [--json]   candidate project folders: git repos under ~ (depth 3),
                                                       folders with Claude history, the folder you started in; with
                                                       CLAUDE.md / memory / past-session badges (read-only)
  python3 scripts/setup.py claude-dirs [--folder <path> ...]   Claude config folders (CLAUDE_CONFIG_DIR, ~/.claude,
                                                       ~/.claude-*): logged in? past sessions for the given folders
  python3 scripts/setup.py workdir show|default|add|remove ...   the workdir map, config/workdirs.json:
      workdir default <path> [--config-dir <dir>]      where workers start when no route matches
      workdir add <path> [--person k] [--group work|client|me] [--space id] [--keyword w ...] [--label L]
                         [--config-dir <dir>]          a route: that person / group / space / keyword -> folder
      workdir remove <n>                               drop route n (as numbered by `workdir show`)
  python3 scripts/setup.py telegram-pair               new TELEGRAM_PAIR_CODE in config/env.secret (prints the code
                                                       to send to your bot once; never prints the other secrets)
  python3 scripts/setup.py secrets                     which keys config/env.secret has (names only, never values)
"""
import argparse
import json
import os
import platform
import shutil
import socket
import stat
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
import config  # noqa: E402  (also loads a Claude token kept in config/env.secret into this process)

CONF = os.path.join(ROOT, "config")


def _read(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _example(name):
    d = _read(os.path.join(CONF, name + ".example.json"), {})
    d.pop("_doc", None)
    return d


def _write(name, data):
    """config/<name>.json (the user's own, gitignored file)."""
    path = os.path.join(CONF, name + ".json")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    print("wrote", os.path.relpath(path, ROOT))


# people.json starts EMPTY: people.example.json holds fictional teammates and spaces that must never end up in a
# real config (seen 2026-12-10: an example teammate was copied into a fresh install).
SKELETON = {"people": {"owner": {}, "people": {},
                       "chat_orders": {"spaces": {}, "senders": [], "dms": [], "notes_space": "", "ignore_words": []}}}


def _user(name):
    d = _read(os.path.join(CONF, name + ".json"), None)
    if d:
        return d
    if name in SKELETON:
        return json.loads(json.dumps(SKELETON[name]))
    return _example(name)


def _run(argv, timeout=20):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout or r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, str(e)


# ------------------------------------------------------------------------------------------------ check
def _own_dashboard():
    """pid of THIS folder's dashboard when scripts/agentlord.sh runs it (run/pids/dashboard.pid alive, the dashboard
    script, and on Linux its working folder is this one), else None. 2026-12-11: `check` after an install marked the
    port of its own running dashboard as MISS and exited 1."""
    try:
        pid = int(open(os.path.join(ROOT, "run", "pids", "dashboard.pid")).read().strip())
        args = subprocess.run(["ps", "-p", str(pid), "-o", "args="], capture_output=True, text=True,
                              timeout=5).stdout
        if "laptop_server.py" not in args:
            return None
        cwd = "/proc/%d/cwd" % pid
        if os.path.exists(cwd) and os.path.realpath(cwd) != os.path.realpath(ROOT):
            return None
        return pid
    except Exception:
        return None


def cmd_check(a):
    rows = []
    steps = []  # 2026-12-11: what is simply still to do in this install ("Next step: ..."), never shown as a failure

    def row(what, ok, detail, need=True, nxt=None):
        if not ok and nxt and nxt not in steps:
            steps.append(nxt)
        rows.append((("ok  " if ok else ("next" if nxt is not None else "MISS" if need else "--  ")), what, detail))

    row("python", sys.version_info >= (3, 9), platform.python_version())
    import deps  # 2026-12-10: every dependency with the exact fix the setup runs (core/deps.py)
    fixes = []
    for r in deps.status():
        if r["id"] == "msteams":
            continue  # msteams has its own rows below (with the sign-in)
        row(r["label"], r["ok"], r["detail"], r["need"])
        if not r["ok"] and r["fix"]:
            fixes.append("%s: %s%s" % (r["label"], r["fix"], "" if r["auto"] else "  (manual)"))
    chrome = next((x for x in ("google-chrome", "chromium", "chromium-browser") if shutil.which(x)), None)
    row("chrome/chromium (Teams sign-in)", bool(chrome), chrome or "not found", False)
    sysd = shutil.which("systemctl") and _run(["systemctl", "--user", "is-system-running"])[1] in ("running", "degraded")
    row("systemd --user (services)", bool(sysd), "available" if sysd else "not available: use scripts/agentlord.sh",
        False)
    ms = shutil.which("msteams") or (os.path.expanduser("~/.local/bin/msteams")
                                     if os.path.exists(os.path.expanduser("~/.local/bin/msteams")) else None)
    row("msteams (Teams)", bool(ms), ms or "not installed", False)
    if ms:
        signed = _teams_signed_in()
        row("Teams sign-in", signed, "signed in (no msteams login needed)" if signed else
            "not signed in (msteams login)", False)
        other = _other_keeper()
        if other:
            row("Teams Login Keeper", False, "another install keeps this login alive (pid %s in %s)" % other,
                nxt="reuse that Teams login: python3 core/needed.py off teams-keeper (never a second keeper)")
    else:
        row("msteams install", False, "python3 scripts/setup.py teams-install (npm package %s, no sudo)" % MSTEAMS_PKG,
            False)
    port = int(os.environ.get("DASH_PORT") or 8899)
    s = socket.socket()
    busy = s.connect_ex(("127.0.0.1", port)) == 0
    s.close()
    own = _own_dashboard() if busy else None
    row("dashboard port %d" % port, not busy or bool(own), ("in use by this AgentLord's dashboard (pid %s)" % own)
        if own else "in use (set DASH_PORT to another port)" if busy else "free")
    import claude_login
    fresh = not os.path.exists(os.path.join(CONF, "owner.json"))  # the interview has not written anything yet
    tok = session_token() if not any(os.environ.get(k) for k in claude_login.TOKEN_KEYS) else None
    for d in config.claude_dirs():
        ok, how = claude_login.check(d, fresh=True)
        row("Claude login " + d, ok, how, nxt=(None if not fresh else "" if tok else  # tok: the token row says it
            "log in to Claude: run `claude`, then /login (or paste a `claude setup-token` token into config/env.secret "
            "as CLAUDE_CODE_OAUTH_TOKEN=...)"))
    sec = os.path.join(CONF, "env.secret")
    if os.path.exists(sec):
        mode = stat.S_IMODE(os.stat(sec).st_mode)
        row("config/env.secret", mode & 0o077 == 0, "mode %o%s" % (mode, "" if mode & 0o077 == 0 else
                                                                   " (run: chmod 600 config/env.secret)"))
    for n in ("owner", "brand", "connections", "people"):
        row("config/%s.json" % n, os.path.exists(os.path.join(CONF, n + ".json")), "present" if
            os.path.exists(os.path.join(CONF, n + ".json")) else "not yet", False)
    own = _read(os.path.join(CONF, "owner.json"), {}) or {}
    con = ((_read(os.path.join(CONF, "connections.json"), {}) or {}).get("connections") or {})
    if (con.get("teams") or {}).get("enabled"):
        tid = own.get("teams") or {}
        row("Teams: your identity", bool(tid.get("mri")), tid.get("name") or "not saved (run: setup.py teams-me)", False)
    if (con.get("gchat") or {}).get("enabled"):
        uid = ((_read(os.path.join(CONF, "people.json"), {}) or {}).get("owner") or {}).get("user")
        row("Google Chat: your user id", bool(uid), uid or "not saved (run: setup.py gchat-notes ...)", False)
    if tok:
        row("Claude token of this session", False, "the Claude session you are talking to has a token in its "
            "environment, but bots and workers do not see it yet", nxt="copy this session's Claude token for the bots "
            "and workers (after asking): python3 scripts/setup.py claude-token (mode 600, never printed)")
    cc = os.environ.get("CLAUDE_CONFIG_DIR") or ""
    same = cc and os.path.realpath(os.path.expanduser(cc)) == os.path.realpath(os.path.expanduser("~/.claude"))
    row("Claude folder of this session", True, (cc + " (= ~/.claude, Claude's default: ONE folder, offer it once)")
        if same else cc or "~/.claude (Claude's default; CLAUDE_CONFIG_DIR not set)")
    row("timezone (detected)", True, _tz())
    row("OS", True, "%s %s" % (platform.system(), platform.release()))
    w = max(len(r[1]) for r in rows)
    for st, what, detail in rows:
        print("%s  %-*s  %s" % (st, w, what, detail))
    if fixes:
        print("\nMissing dependencies and the fix (automatic ones: python3 scripts/setup.py deps --install):")
        for f in fixes:
            print("  - " + f)
    for st in steps:
        print("\nNext step: " + st)
    return 1 if any(r[0] == "MISS" for r in rows) else 0


def cmd_deps(a):
    """List the dependencies (with the exact fix), or --install the automatic user-level fixes, then re-check."""
    import deps
    if a.install is not None:
        for id_, ok, msg in deps.install(a.install or None):
            print("%s %s: %s" % ("ok  " if ok else "FAIL", id_, msg))
    rows = deps.status()
    print(deps.report(rows))
    return 1 if any(r["need"] and not r["ok"] for r in rows) else 0


def session_token():
    """(key, value) of a Claude token in the environment of the Claude Code process that runs this script (it keeps
    CLAUDE_CODE_OAUTH_TOKEN / ANTHROPIC_API_KEY away from its Bash tool, so os.environ never has it). Linux only
    (/proc of this user's own ancestors); None when there is none."""
    import claude_login
    pid = os.getppid()
    for _ in range(8):
        if pid <= 1:
            break
        try:
            env = open("/proc/%d/environ" % pid, "rb").read().split(b"\0")
            ppid = int(open("/proc/%d/stat" % pid).read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
        for k in claude_login.TOKEN_KEYS:
            for e in env:
                if e.startswith(k.encode() + b"=") and len(e) > len(k) + 10:
                    return k, e.split(b"=", 1)[1].decode()
        pid = ppid
    return None


def cmd_claude_token(a):
    """Copy the token of the Claude session running this setup into config/env.secret (only after the person agreed)."""
    t = session_token()
    if not t:
        print("no Claude token in this session's environment: log in with `claude` + /login, or paste a "
              "`claude setup-token` token into config/env.secret yourself")
        return 1
    k, v = t
    sec = os.path.join(CONF, "env.secret")
    lines = [ln for ln in (open(sec).read().splitlines() if os.path.exists(sec) else [])
             if not ln.startswith(k + "=")]
    fd = os.open(sec + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("\n".join(lines + [k + "=" + v]) + "\n")
    os.replace(sec + ".tmp", sec)
    os.chmod(sec, 0o600)
    print("%s copied into config/env.secret (mode 600); bots and workers load it from there" % k)


# ------------------------------------------------------------------------------------------------ config files
# legacy tz names that systems still report -> the current canonical name. Read from tzdata's own link table
# (/usr/share/zoneinfo/tzdata.zi, lines "L <target> <old name>"); this small map is the fallback without it.
TZ_ALIASES = {
    "Asia/Calcutta": "Asia/Kolkata", "Asia/Saigon": "Asia/Ho_Chi_Minh", "Asia/Rangoon": "Asia/Yangon",
    "Europe/Kiev": "Europe/Kyiv", "US/Eastern": "America/New_York", "US/Central": "America/Chicago",
    "US/Mountain": "America/Denver", "US/Pacific": "America/Los_Angeles", "Etc/UTC": "UTC", "Etc/GMT": "UTC",
}


def _tz_links(path="/usr/share/zoneinfo/tzdata.zi"):
    links = {}
    try:
        with open(path, encoding="utf-8") as f:
            for ln in f:
                if ln.startswith("L "):
                    parts = ln.split()
                    if len(parts) == 3:
                        links[parts[2]] = parts[1]
    except OSError:
        pass
    return links


def tz_canonical(name, links=None):
    """A legacy zone name (one tzdata keeps only as a link) -> its current name; others unchanged."""
    n = (name or "").strip()
    if not n:
        return "UTC"
    links = _tz_links() if links is None else links
    for _ in range(3):  # links can chain
        t = links.get(n) or TZ_ALIASES.get(n)
        if not t or t == n or t.startswith("Etc/") and n not in ("Etc/UTC", "Etc/GMT"):
            break
        n = t
    return "UTC" if n in ("Etc/UTC", "Etc/GMT") else n


def _tz():
    try:
        n = open("/etc/timezone").read().strip()
    except OSError:
        p = os.path.realpath("/etc/localtime")
        n = p.split("zoneinfo/", 1)[1] if "zoneinfo/" in p else "UTC"
    return tz_canonical(n)


def cmd_owner(a):
    d = _user("owner")
    d["name"] = a.name
    d["timezone"] = tz_canonical(a.tz or (d.get("timezone") if d.get("timezone") not in (None, "", "UTC") else _tz()))
    if a.claude_dir:
        d["claude_config_dirs"] = [os.path.expanduser(x) for x in a.claude_dir]
    _write("owner", d)
    print("name=%s timezone=%s claude_config_dirs=%s" % (d["name"], d["timezone"], d.get("claude_config_dirs")))


def cmd_brand(a):
    d = _user("brand")
    d["title"] = a.title
    if a.sub is not None:
        d["sub"] = a.sub
    d.setdefault("short", a.title[:12])
    _write("brand", d)


def cmd_conn(a):
    d = _user("connections")
    c = d.setdefault("connections", {}).setdefault(a.id, {})
    c["enabled"] = a.state == "on"
    if a.alias:
        c["alias"] = a.alias
    if a.poll:
        c["poll_s"] = a.poll
    if a.notes_chat is not None:
        c["notes_chat"] = a.notes_chat
    _write("connections", d)
    print(a.id, json.dumps(c))


def cmd_safety(a):
    import safety
    profiles = {}
    for n, mode in (("owner", a.owner), ("teammate", a.teammate), ("remote", a.remote)):
        p = json.loads(json.dumps(safety.profile(n)))
        if mode:
            p["permission"] = mode
        if a.limits == "suggested":
            p["limits"] = json.loads(json.dumps(safety.SUGGESTED_LIMITS))
        elif a.limits == "none":
            p["limits"] = []
        profiles[n] = p
    ok, msg = safety.save({"profiles": profiles})
    print(msg)
    if ok and a.owner == "bypass":  # 2026-12-10: Claude's one-time bypass warning is pre-accepted (safety.save)
        import claude_trust
        for d in safety.owner_config_dirs():
            print("bypass warning pre-accepted in", claude_trust.settings_file(d) if claude_trust.bypass_accepted(d)
                  else claude_trust.settings_file(d) + " (NOT written: accept it once by hand)")
    return 0 if ok else 1


# ------------------------------------------------------------------------------------------------ Google Chat
def _people():
    return _user("people")


def cmd_gchat_cred(a):
    src = os.path.expanduser(a.path)
    if not os.path.isfile(src):
        print("no such file:", src)
        return 1
    dst = os.path.join(CONF, "local", "google-owner.json")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.abspath(src) != os.path.abspath(dst):
        old = os.umask(0o077)
        try:
            shutil.copyfile(src, dst)
        finally:
            os.umask(old)
    os.chmod(dst, 0o600)
    d = _people()
    d.setdefault("owner", {})["credentials"] = dst
    _write("people", d)
    print("credential copied to config/local/google-owner.json (mode 600); the bots refresh their own copy")


def _gchat():
    import gchat  # reads the credential path from people.json at import (cmd_gchat_cred sets it)
    return gchat


def _notes_space_now():
    """The notes space already in config/people.json (chat_orders.notes_space), else ""."""
    return str(((_read(os.path.join(CONF, "people.json"), {}) or {}).get("chat_orders") or {}).get("notes_space") or "")


def _members(s):
    """Human members of a space from spaces.list (membershipCount), or None when the API did not say."""
    mc = s.get("membershipCount")
    if not isinstance(mc, dict):
        return None
    return int(mc.get("joinedDirectHumanUserCount") or 0)


def space_lines(spaces, current=""):
    """Lines for `gchat-spaces`. 2026-12-11 (fresh-install test: two identical "Claude notes" offered): spaces that
    share a display name carry the id tail, the created date and the member count, and the space already in the
    config is marked and listed first, so the person can tell them apart."""
    names = {}
    for s in spaces:
        k = (s.get("displayName") or "").strip().lower()
        if k:
            names[k] = names.get(k, 0) + 1
    rows = []
    for s in spaces:
        disp = s.get("displayName") or "(direct message)"
        extra = []
        if names.get((s.get("displayName") or "").strip().lower(), 0) > 1:
            m = _members(s)
            extra.append("[...%s, created %s%s]" % (s["name"].rsplit("/", 1)[-1][-6:], (s.get("createTime") or "?")[:10],
                                                     "" if m is None else ", %d member%s" % (m, "" if m == 1 else "s")))
        if current and s["name"] == current:
            extra.append("(your notes space now)")
        rows.append((not (current and s["name"] == current),
                     "%-28s %-14s %s" % (s["name"], s.get("spaceType") or s.get("type") or "",
                                         " ".join([disp] + extra))))
    return [r for _, r in sorted(rows, key=lambda x: x[0])]


def cmd_gchat_spaces(a):
    g = _gchat()
    tok = None
    spaces = []
    while True:
        params = {"pageSize": 200}
        if tok:
            params["pageToken"] = tok
        r = g.api("GET", "spaces", params=params)
        spaces += r.get("spaces") or []
        tok = r.get("nextPageToken")
        if not tok:
            break
    for line in space_lines(spaces, _notes_space_now()):
        print(line)
    print("%d space(s)" % len(spaces))


def _humans(g, space):
    r = g.api("GET", space + "/members", params={"pageSize": 100})
    return [m["member"]["name"] for m in r.get("memberships") or []
            if (m.get("member") or {}).get("type") == "HUMAN"]


def _existing_notes_space(g, name):
    """A space named `name` that has only one human in it (an earlier setup's notes space), else None: running the
    setup twice must not leave two "Claude notes" spaces. The one already in config/people.json wins (2026-12-11)."""
    tok = None
    found = []
    while True:
        params = {"pageSize": 200, "filter": 'spaceType = "SPACE"'}
        if tok:
            params["pageToken"] = tok
        r = g.api("GET", "spaces", params=params)
        for s in r.get("spaces") or []:
            if (s.get("displayName") or "").strip().lower() == name.strip().lower():
                found.append(s["name"])
        tok = r.get("nextPageToken")
        if not tok:
            break
    cur = _notes_space_now()
    for sp in sorted(found, key=lambda x: x != cur):
        try:
            if len(_humans(g, sp)) == 1:
                return sp
        except Exception:
            pass
    return None


def cmd_gchat_notes(a):
    g = _gchat()
    if a.create and not a.yes:
        print("This would CREATE a new Google Chat space %r with only you in it. Ask the person first; if they say "
              "yes, run again with --yes (or pick an existing one-person space with --space spaces/...)." % a.create)
        return 3
    if a.create:
        space = _existing_notes_space(g, a.create)
        if space:
            print("reusing", space, repr(a.create), "(a space with that name and only you in it already exists)")
        else:
            s = g.api("POST", "spaces:setup", {"space": {"spaceType": "SPACE", "displayName": a.create}})
            space = s["name"]
            print("created", space, repr(a.create))
    elif a.space:
        space = a.space
    else:
        print("give --create \"<name>\" or --space spaces/...")
        return 2
    humans = _humans(g, space)
    if len(humans) != 1:
        print("%s has %d human member(s): a notes space must have only you in it" % (space, len(humans)))
        return 1
    d = _people()
    d.setdefault("owner", {})["user"] = humans[0]
    d.setdefault("chat_orders", {})["notes_space"] = space
    _write("people", d)
    print("notes space = %s, owner.user set (send `cc <task>` there to reach your Claude session)" % space)


# ------------------------------------------------------------------------------------------------ Teams
def cmd_teams_chats(a):
    ms = shutil.which("msteams") or os.path.expanduser("~/.local/bin/msteams")
    if not os.path.exists(ms):
        print("msteams is not installed (INSTALL_WITH_AI.md Round 3b)")
        return 1
    print("%-48s %s" % ("48:notes", "your own notes chat (use with: setup.py conn teams on --notes-chat 48:notes)"))
    for sub in (["favorites"], ["chats"]):
        rc, out = _run([ms, *sub, "--json"], 90)
        if rc:
            continue
        try:
            d = json.loads(out)
        except ValueError:
            continue
        items = next((v for v in d.values() if isinstance(v, list)), []) if isinstance(d, dict) else d
        for c in items[:50]:
            cid = c.get("conversationId") or c.get("id") or ""
            name = c.get("displayName") or c.get("topic") or c.get("title") or ""
            print("%-48s %s" % (cid, name))
        return 0
    print("could not list chats (try: msteams login)")
    return 1


MSTEAMS_PKG = "msteams-mcp"
MSTEAMS_DIR = os.path.expanduser("~/.local/share/agentlord/msteams")
MSTEAMS_BIN = os.path.expanduser("~/.local/bin/msteams")


def cmd_teams_install(a):
    """Install the Teams CLI (npm package msteams-mcp, user level, no sudo) into ~/.local/share/agentlord/msteams and
    link it as ~/.local/bin/msteams. Idempotent: an existing ~/.local/bin/msteams is kept. Then reports the sign-in."""
    if os.path.exists(MSTEAMS_BIN) or os.path.islink(MSTEAMS_BIN):
        print("msteams already installed:", MSTEAMS_BIN)
    else:
        npm = shutil.which("npm")
        if not npm:
            print("npm not found: install Node 20+ first (nvm, or the system package), then run this again")
            return 1
        os.makedirs(MSTEAMS_DIR, exist_ok=True)
        rc, out = _run([npm, "install", "--prefix", MSTEAMS_DIR, "--no-fund", "--no-audit", MSTEAMS_PKG], 600)
        exe = os.path.join(MSTEAMS_DIR, "node_modules", ".bin", "msteams")
        if rc or not os.path.exists(exe):
            print("npm install %s failed:\n%s" % (MSTEAMS_PKG, out[-1500:]))
            return 1
        os.makedirs(os.path.dirname(MSTEAMS_BIN), exist_ok=True)
        os.symlink(exe, MSTEAMS_BIN)
        print("installed %s -> %s" % (MSTEAMS_PKG, MSTEAMS_BIN))
    rc, out = _run([MSTEAMS_BIN, "--version"], 60)
    print("version:", (out.splitlines() or ["?"])[0][:80])
    signed = _teams_signed_in()
    print("Teams sign-in:", "signed in (no msteams login needed)" if signed else
          "not signed in: ask the person to run `! msteams login` in this chat and approve it")
    other = _other_keeper()
    if other:
        print("Another AgentLord install keeps this Teams login alive (Teams Login Keeper pid %s in %s). Use the same "
              "login and switch this install's keeper off now, before anything starts: "
              "`python3 core/needed.py off teams-keeper`" % other)
    return 0


def _other_keeper():
    """(pid, folder) of another install's Teams Login Keeper on this session while ours is still needed, else None."""
    sys.path.insert(0, os.path.join(ROOT, "core"))
    try:
        import needed
        if needed.off("teams-keeper"):
            return None
        o = needed.other_teams_keepers(ROOT)
        return o[0] if o else None
    except Exception:
        return None


def _teams_signed_in():
    rc, out = _run([MSTEAMS_BIN if os.path.exists(MSTEAMS_BIN) else "msteams", "status", "--json"], 60)
    try:
        j = json.loads(out)
    except ValueError:
        return False
    return bool(j.get("success") and ((j.get("messaging") or {}).get("available")
                                      or (j.get("session") or {}).get("exists")))


def cmd_warm(a):
    """Start the owner's own Claude session (MAIN) now, so the first `cc ...` from the notes space / Teams notes chat /
    Telegram is answered at once instead of waiting for Claude to boot."""
    sys.path.insert(0, os.path.join(ROOT, "core"))
    import bridge
    alias = bridge.DEFAULT_ALIAS
    name = bridge.SESSIONS[alias][0]
    if name in bridge.live_sessions():
        print(name, "already running")
        return 0
    err = bridge.start_session(bridge.load(bridge.STATE, {}), alias)
    if err:
        print("could not start", name + ":", err)
        return 1
    print(name, "started in", bridge.owner_cwd(bridge.SESSIONS[alias][2]), "(tmux session; first answers come fast now)")
    return 0


def _teams_id():
    import teams_id
    return teams_id


def cmd_teams_me(a):
    t = _teams_id()
    try:
        p = t.me()
    except Exception as e:
        print("could not read your Teams profile (%s); sign in first: msteams login" % str(e)[:120])
        return 1
    if not p.get("mri"):
        print("msteams me returned no MRI; sign in first: msteams login")
        return 1
    if not os.path.exists(os.path.join(CONF, "owner.json")):
        print("config/owner.json does not exist yet: run `setup.py owner \"<your name>\"` first")
        return 1
    d = t.save_owner(p)
    print("your Teams identity saved to config/owner.json: %s <%s> %s" % (d.get("name"), d.get("email", "?"), d.get("mri")))


def cmd_teams_person(a):
    t = _teams_id()
    ok, msg, res = t.add_person(a.query, key=a.key, level=a.level, rules=a.rules)
    print(msg)
    if not ok and res:
        for r in res:
            print("  %-36s %-34s %s" % (r.get("name", ""), r.get("email", ""), r.get("mri", "")))
        print("run again with the email of the right person")
    return 0 if ok else 1


def cmd_reply_style(a):
    import replystyle
    if a.what == "keep":
        for p in replystyle.write_defaults():
            print("wrote", os.path.relpath(p, ROOT))
        print("reply style kept (edit config/rules/reply-gchat.md / reply-teams.md any time)")
        return 0
    for c in replystyle.DEFAULTS:
        print("== %s (%s)" % (replystyle.LABEL[c], "default" if replystyle.is_default(c) else "your file"))
        print(replystyle.text(c))
        print()


def cmd_folder(a):
    """Create a worker folder (e.g. ~/agentlord-work) inside the home folder."""
    p = os.path.abspath(os.path.expanduser(a.path))
    home = os.path.expanduser("~")
    if not p.startswith(home + os.sep):
        print("only folders inside your home folder:", p)
        return 1
    os.makedirs(p, exist_ok=True)
    print("folder ready:", p)


def _workdirs():
    import workdirs
    return workdirs


def _badges(i):
    b = []
    if i.get("claude_md"):
        b.append("CLAUDE.md")
    if i.get("memory"):
        b.append("memory %d" % i["memory"])
    n = i["sessions"] if isinstance(i.get("sessions"), int) else sum((i.get("sessions") or {}).values())
    if n:
        b.append("%d past session%s" % (n, "" if n == 1 else "s"))
    return ", ".join(b) or "-"


def _home(p):
    h = os.path.expanduser("~")
    return "~" + p[len(h):] if p == h or p.startswith(h + os.sep) else p


def cmd_projects(a):
    w = _workdirs()
    c = w.candidates(depth=a.depth, launch_dir=os.environ.get("AGENTLORD_LAUNCH_DIR") or os.getcwd())
    if a.json:
        print(json.dumps(c, indent=1))
        return 0
    if not c:
        print("no candidates found (no project folders under ~ up to depth %d, no Claude history)" % a.depth)
        return 0
    more = len(c) - a.top if a.top and len(c) > a.top else 0
    for e in c[:a.top or None]:
        src = "+".join(e["sources"]) + (" (AgentLord itself: only if you really work here)" if e["agentlord"] else "")
        print("%-50s %-28s %s" % (_home(e["path"]), src, _badges(e)))
    if more:
        print("... %d more (--top 0 lists all)" % more)
    print("Offer the most likely ones with AskUserQuestion (multiSelect, max 4 options; Other = a typed path).")


def cmd_claude_dirs(a):
    w = _workdirs()
    folders = [os.path.expanduser(f) for f in a.folder or []]
    for d in w.config_dirs():
        ok, how = w.logged_in(d, fresh=True)
        hist = ["%s: %d" % (_home(f), w.info(f, d)["sessions"]) for f in folders]
        cur = " (this session)" if os.path.realpath(os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or
                                                                       "~/.claude")) == os.path.realpath(d) else ""
        print("%-34s %-14s %s%s" % (_home(d) + cur, "logged in" if ok else "NOT logged in",
                                    ("past sessions " + ", ".join(hist)) if hist else how, ""))


def _need_folder(p):
    p = os.path.abspath(os.path.expanduser(p))
    if not os.path.isdir(p):
        print("no such folder:", p, "(create it with: setup.py folder <path>)")
        return None
    return p


def _remember_dir(d):
    """A route's config folder also goes into owner.json claude_config_dirs, so the login check covers it."""
    if not d or not os.path.exists(os.path.join(CONF, "owner.json")):
        return
    o = _user("owner")
    ds = [os.path.expanduser(x) for x in o.get("claude_config_dirs") or []]
    ds = ds or [os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")]
    # 2026-12-11: compare real paths; the route's folder is often the default itself (was written twice)
    if os.path.realpath(os.path.expanduser(d)) not in [os.path.realpath(x) for x in ds]:
        ds = ds + [os.path.expanduser(d)]
    if ds != o.get("claude_config_dirs"):
        o["claude_config_dirs"] = ds
        _write("owner", o)


def cmd_workdir(a):
    w = _workdirs()
    d = w.load()
    cdir = os.path.normpath(os.path.expanduser(a.config_dir)) if a.config_dir else ""
    if cdir and not os.path.isdir(cdir):
        print("no such Claude config folder:", cdir)
        return 1
    if a.what == "show":
        df = d["default"]
        print("default: %s%s" % (_home(df["cwd"]) if df.get("cwd") else "(not set: the workspace folder)",
                                 ("  config " + _home(df["config_dir"])) if df.get("config_dir") else ""))
        for i, r in enumerate(d["routes"], 1):
            print("%d. %-40s -> %s%s   [%s]" % (i, w.who_label(r), _home(w._x(r["cwd"])),
                                               ("  config " + _home(r["config_dir"])) if r.get("config_dir") else "",
                                               _badges(w.info(r["cwd"], r.get("config_dir")))))
        print("file: config/workdirs.json")
        return 0
    if a.what == "remove":
        ok, msg = w.remove(int(a.path) - 1 if (a.path or "").isdigit() else -999)
        print(msg)
        return 0 if ok else 1
    p = _need_folder(a.path or "")
    if not p:
        return 1
    entry = {"cwd": _home(p)}
    if cdir:
        entry["config_dir"] = _home(cdir)
    if a.what == "default":
        d["default"] = entry
    else:
        for k, v in (("person", a.person), ("workspace", a.group), ("space", a.space), ("keywords", a.keyword)):
            if v:
                entry[k] = v if k == "keywords" else (v[0] if len(v) == 1 else v)
        if not any(entry.get(k) for k in w.KINDS):
            print("a route needs --person, --group, --space or --keyword (for everyone else use: workdir default)")
            return 1
        if a.label:
            entry["label"] = a.label
        d["routes"].append(entry)
    w.save(d)
    _remember_dir(cdir)
    i = w.info(p, cdir or None)
    print("wrote config/workdirs.json: %s -> %s [%s]" % ("everyone else" if a.what == "default" else w.who_label(entry),
                                                         _home(p), _badges(i)))
    if p == w._x(ROOT):
        print("note: that is the AgentLord folder itself; workers will run here")
    try:
        import claude_trust
        print(claude_trust.ensure_trusted(p, cdir or None)[1])
    except Exception:
        pass


def cmd_telegram_pair(a):
    import secrets as _s
    code = "pair-" + _s.token_hex(3)
    config.set_secret("TELEGRAM_PAIR_CODE", code)
    print("TELEGRAM_PAIR_CODE stored in config/env.secret; send this to your bot once:", code)


def cmd_secrets(a):
    path = os.path.join(CONF, "env.secret")
    if not os.path.exists(path):
        print("config/env.secret does not exist yet (copy config/env.example, then chmod 600)")
        return 1
    for k, v in sorted(config.env().items()):
        print("%-28s %s" % (k, "set" if v else "empty"))
    mode = stat.S_IMODE(os.stat(path).st_mode)
    print("mode %o%s" % (mode, "" if mode & 0o077 == 0 else "  (run: chmod 600 config/env.secret)"))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("check")
    x = sp.add_parser("deps")
    x.add_argument("--install", nargs="*", metavar="ID", help="run the automatic fixes (all missing, or these ids)")
    x = sp.add_parser("owner")
    x.add_argument("name")
    x.add_argument("--tz")
    x.add_argument("--claude-dir", action="append")
    x = sp.add_parser("brand")
    x.add_argument("title")
    x.add_argument("--sub")
    x = sp.add_parser("conn")
    x.add_argument("id", choices=["gchat", "teams", "telegram"])
    x.add_argument("state", choices=["on", "off"])
    x.add_argument("--alias")
    x.add_argument("--poll", type=int)
    x.add_argument("--notes-chat")
    x = sp.add_parser("safety")
    x.add_argument("--owner", choices=["bypass", "acceptEdits", "default", "plan"])
    x.add_argument("--teammate", choices=["bypass", "acceptEdits", "default", "plan"])
    x.add_argument("--remote", choices=["bypass", "acceptEdits", "default", "plan"])
    x.add_argument("--limits", choices=["suggested", "none"])
    x = sp.add_parser("gchat-cred")
    x.add_argument("path")
    sp.add_parser("gchat-spaces")
    x = sp.add_parser("gchat-notes")
    x.add_argument("--create")
    x.add_argument("--yes", action="store_true", help="the person agreed to create the space")
    x.add_argument("--space")
    sp.add_parser("teams-install")
    sp.add_parser("warm")
    sp.add_parser("claude-token")
    sp.add_parser("teams-chats")
    sp.add_parser("teams-me")
    x = sp.add_parser("teams-person")
    x.add_argument("query")
    x.add_argument("--key")
    x.add_argument("--level", choices=["read-only", "changes", "full"])
    x.add_argument("--rules")
    x = sp.add_parser("reply-style")
    x.add_argument("what", choices=["keep", "show"])
    x = sp.add_parser("projects")
    x.add_argument("--depth", type=int, default=3)
    x.add_argument("--top", type=int, default=15)
    x.add_argument("--json", action="store_true")
    x = sp.add_parser("claude-dirs")
    x.add_argument("--folder", action="append")
    x = sp.add_parser("workdir")
    x.add_argument("what", choices=["show", "default", "add", "remove"])
    x.add_argument("path", nargs="?")
    x.add_argument("--config-dir")
    x.add_argument("--person", action="append")
    x.add_argument("--group", action="append", choices=["work", "client", "me"],
                   help="workspace: work = Google Chat, client = Teams, me = your own tasks")
    x.add_argument("--space", action="append")
    x.add_argument("--keyword", action="append")
    x.add_argument("--label")
    sp.add_parser("telegram-pair")
    x = sp.add_parser("folder")
    x.add_argument("path")
    sp.add_parser("secrets")
    a = p.parse_args()
    return globals()["cmd_" + a.cmd.replace("-", "_")](a) or 0


if __name__ == "__main__":
    sys.exit(main())
