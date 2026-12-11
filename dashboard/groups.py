"""Settings > Connections and Settings > Groups: a READ-ONLY view of what the Chat bots are connected to, who they
answer, the rules the workers get and what a worker can really reach.

Everything is derived live from the config and bot code on THIS host (each dashboard builds its own):
  - config/workspaces.json (one group per workspace: label, start folder, rules via config.rules_text) and
    config/connections.json (aliases); chat-orders.py is parsed with `ast` (never imported, so nothing starts) for
    PR_RULES / OWNER_RULES and the claude command line of start_worker
  - config/people.json for names, chat-orders-replies.json for the reply switches
  - the Google credential file: present / refresh token present / last refresh time only (never a token value)
  - ~/.aws/config sso-session names + the expiry of their cached login (never the token), `gh auth status`
    account names, gcloud's account name, the Claude config dirs of config/owner.json
Cached 60 s. No secrets leave this module: tests grep the JSON for token-looking strings.
"""
import ast
import calendar
import configparser
import hashlib
import json
import os
import re
import subprocess
import sys
import time

DASH = os.path.dirname(os.path.abspath(__file__))
BOT = os.path.dirname(DASH)
HOME = os.path.expanduser("~")
if os.path.join(BOT, "core") not in sys.path:
    sys.path.insert(0, os.path.join(BOT, "core"))
import config  # noqa: E402
import conns  # noqa: E402
import needed  # noqa: E402  core/needed.py: connectors marked Not needed


def _cred_file():
    """Google Chat OAuth file, same lookup as core/gchat.py: GCHAT_CREDENTIALS, else people.json owner.credentials,
    else ~/.google_workspace_mcp/credentials/owner.json."""
    o = (config.load_json("people", {}) or {}).get("owner") or {}
    return os.path.expanduser(os.environ.get("GCHAT_CREDENTIALS") or o.get("credentials")
                              or "~/.google_workspace_mcp/credentials/owner.json")


CRED = _cred_file()
_cache = {"t": 0, "host": None, "v": None}
BOTS_USING_CHAT = [("bots/chat_orders.py", "chat-orders", "turns teammates' asks into workers"),
                   ("bots/gchat_bridge.py", "gchat-bridge", "your notes space <-> your own Claude session"),
                   ]


def _read(path, default=None):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return default


def _load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _ago(epoch):
    if not epoch:
        return None
    s = int(time.time() - epoch)
    if s < 0:
        return "just now"
    return ("%d s ago" % s if s < 60 else "%d min ago" % (s // 60) if s < 3600 else
            "%d h ago" % (s // 3600) if s < 86400 else "%d days ago" % (s // 86400))


def _local(epoch):
    """'05 Dec 14:30 UTC' in the owner's timezone (config/owner.json)."""
    return config.local_dt(epoch).strftime("%d %b %H:%M") + " " + config.tz_abbr(epoch) if epoch else None


# ---------------------------------------------------------------------------------------------------------------
# chat-orders.py, parsed (never imported)
# ---------------------------------------------------------------------------------------------------------------
def parse_chat_orders():
    src = _read(os.path.join(BOT, "bots", "chat_orders.py"), "")
    out = {"found": bool(src)}
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return out
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
            continue
        name, v = node.targets[0].id, node.value
        if name in out:  # RULES = people.expand(RULES): keep the first, literal one
            continue
        if isinstance(v, ast.Constant) and isinstance(v.value, str):
            out[name] = v.value
        elif isinstance(v, ast.List) and all(isinstance(e, ast.Constant) for e in v.elts):
            out[name] = [e.value for e in v.elts]
        elif isinstance(v, ast.JoinedStr) and name == "CWD":
            out[name] = "".join(HOME if isinstance(p, ast.FormattedValue) else p.value for p in v.values)
    m = re.search(r"def start_worker\(.*?\n(?=def )", src, re.S)
    sw = m.group(0) if m else ""
    out["skip_permissions"] = "--dangerously-skip-permissions" in sw
    out["cmd_line"] = "claude --dangerously-skip-permissions" if out["skip_permissions"] else "claude"
    if "safety.launch_line" in sw:  # the teammate profile of core/safety.py decides (Settings > Safety)
        try:
            import safety
            tp = safety.profile("teammate")
            out["skip_permissions"] = tp["permission"] == "bypass"
            out["permission"] = tp["permission"]
            out["cmd_line"] = ("bwrap ... " if tp["sandbox"] else "") + "claude " + " ".join(
                a for a in safety.claude_args("teammate", tp) if not a.endswith(".json"))
            out["safety"] = safety.summary("teammate", tp)
        except Exception as e:
            out["safety"] = "could not read the safety settings: %s" % e
    return out


def people_data():
    return _load_json(os.path.join(BOT, "config", "people.json"), {})


def readable(text, ppl, owner_id):
    """Prompt text as the worker sees it, but with names instead of Chat user IDs and single braces."""
    names = {k: v.get("name", k) for k, v in (ppl.get("people") or {}).items()}
    by_id = {v.get("user"): v.get("name") for v in (ppl.get("people") or {}).values()}
    if owner_id:
        by_id[owner_id] = config.owner_name()
    t = re.sub(r"<@(\w+)>", lambda m: "@" + names.get(m.group(1), m.group(1)), text)
    t = re.sub(r"<(users/\d+)>", lambda m: "@" + by_id[m.group(1)] if m.group(1) in by_id else "@someone", t)
    t = re.sub(r"users/\d{6,}", lambda m: by_id.get(m.group(0), "a Chat user"), t)
    return reflow(t.replace("{{", "{").replace("}}", "}").strip("\n"))


def reflow(t):
    """Same words, but the source's hard 110-column line breaks are joined so the text wraps on a phone.
    Blank lines, "- " bullets, indented lines (code) and lines after a ":" heading keep their breaks."""
    out = []
    for ln in t.split("\n"):
        prev = out[-1] if out else ""
        if (out and ln.strip() and prev.strip() and not ln.startswith((" ", "-", "\t")) and not prev.startswith("  ")
                and not prev.rstrip().endswith(":") and not re.match(r"^(From|Thread|Message):", ln)):
            out[-1] = prev.rstrip() + " " + ln.strip()
        elif out and ln.startswith("  ") and not ln.lstrip().startswith(("-", "python3", "gchat", "params", "gh ", "aws ", "then ")) \
                and prev.lstrip().startswith("-") and not prev.rstrip().endswith(":"):
            out[-1] = prev.rstrip() + " " + ln.strip()  # continuation of a bullet
        else:
            out.append(ln)
    return "\n".join(out)


def _owner_id():
    """The owner's Google Chat user id (people.json owner.user), if set."""
    o = people_data().get("owner")
    return (o.get("user") if isinstance(o, dict) else None) or None


# ---------------------------------------------------------------------------------------------------------------
# connections
# ---------------------------------------------------------------------------------------------------------------
def _gchat_account(cred):
    """What "Signed in as" shows: the credential file's name when it is an address (an older install named it after
    the account), else the owner's name; never the internal file name "google-owner" (2026-12-11)."""
    base = os.path.basename(cred)[:-5] if cred.endswith(".json") else ""
    if "@" in base:
        return base
    name = str(config.owner().get("name") or "").strip()
    return (name + " (your Google account)") if name and name != "Owner" else (base or None)


def google_chat(co, ppl):
    CRED = _cred_file()  # read each time: the installer may set people.json owner.credentials after the dashboard started
    c = {"id": "gchat", "name": "Google Chat", "kind": "chat", "connected": False,
         "account": _gchat_account(CRED), "how": "Google API (OAuth credentials)"}
    st = None
    try:
        st = os.stat(CRED)
    except OSError:
        pass
    c["credential_file"] = st is not None
    if st:
        d = _load_json(CRED, {})
        c["has_refresh"] = bool(d.get("refresh_token"))
        c["last_refresh"] = _local(st.st_mtime)
        c["last_refresh_ago"] = _ago(st.st_mtime)
        c["scopes"] = len(d.get("scopes") or [])
        revoked = os.path.exists(CRED + ".revoked-alert") and time.time() - os.path.getmtime(CRED + ".revoked-alert") < 6 * 3600
        c["connected"] = c["has_refresh"] and not revoked
        c["revoked"] = bool(revoked)  # 2026-12-07: Home attention radar (Access sector)
        c["state"] = ("Login revoked by Google: re-authorize (scripts/gchat-reauth.py)" if revoked else
                      "Signed in; the access key renews itself every hour" if c["has_refresh"] else
                      "No refresh key in the credential file: re-authorize")
    else:
        c["state"] = "Credential file missing on this computer"
    c["bots"] = [{"name": n, "what": w} for f, n, w in BOTS_USING_CHAT if os.path.exists(os.path.join(BOT, f))]
    sec = ppl.get("chat_orders") or {}
    c["watching"] = {"spaces": len(sec.get("spaces") or {}), "dms": len(sec.get("dms") or []),
                     "extra": ["your notes space (gchat-bridge)"] if os.path.exists(os.path.join(BOT, "bots", "gchat_bridge.py")) else []}
    c["alias"] = conns.alias("gchat")
    return c


def telegram():
    cfg = config.telegram("TELEGRAM")  # TELEGRAM_* in config/env.secret (values never leave this function)
    return {"id": "telegram", "name": "Telegram", "kind": "chat", "connected": bool(cfg.get("token")), "alias": conns.alias("telegram"),
            "how": "Telegram bot (bridge.py)",
            "state": "Bot linked to your own Telegram chat only" if cfg.get("chat_id") else "Bot token set, no owner chat yet",
            "details": ["Workers send you progress and questions here (tgsend.py)",
                        "You can talk to any session: /sessions, /use, /new"]}


def teams(root=None, session=None):
    """msteams CLI on the laptop, kept signed in by bots/teams_keeper.py (run/teams-login.json)."""
    root = root or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    session = session or os.path.expanduser("~/.teams-mcp-server/session-state.json")
    try:
        st = json.load(open(os.path.join(root, "run", "teams-login.json")))
    except Exception:
        st = {}
    if not st and os.path.exists(session):
        # 2026-12-11: signed in, but this install's keeper never wrote its state: it is marked Not needed (another
        # install on this computer keeps the same login alive) or has not checked yet. The card said "Not set up"
        # while Teams answered in the notes chat. File checks only: running msteams here could refresh the tokens.
        off = needed.off("teams-keeper")
        st = {"state": "ok", "_how": "msteams CLI (login kept alive by another install's keeper)" if off else
              "msteams CLI (Teams Login Keeper has not checked yet)"}
    if not st:
        return {"id": "teams", "name": "Teams", "kind": "chat", "connected": False, "soon": True, "alias": conns.alias("teams"),
                "how": "msteams CLI (laptop only)", "state": "Not set up on this computer"}
    out = st.get("state") == "needs_login"
    # 2026-12-11: with this install's keeper marked Not needed, the login is renewed by the other install's keeper
    kept = "Another AgentLord's Teams Login Keeper renews the login (this one's is Not needed: two would log each other " \
        "out)" if needed.off("teams-keeper") else "Teams Login Keeper checks every 5 min and renews by itself"
    return {"id": "teams", "name": "Teams", "kind": "chat", "connected": not out,
            "alias": conns.alias("teams"), "executor": "remote" if _teams_where().startswith("on the remote") else "local",
            "how": st.get("_how") or "msteams CLI (Teams Login Keeper)",
            "state": ("Signed out: approve %s in Authenticator" % st["number"]) if out and st.get("number") else
                     "Signed out: sign-in page open" if out else "Signed in",
            "details": [kept,
                        "When Microsoft wants a real sign-in: %s with the Authenticator number" % ("Needs you" if needed.off("telegram") else "Telegram + Needs you"),
                        "Teammate asks: Teams Requests reads them every %d s and hands them to a Claude worker" % conns.poll_s("teams", 60),
                        "Tasks run: " + _teams_where(),
                        "Your Teams identity: " + _teams_me()]}


def _teams_where():
    try:
        import remote
        if str(config.workspace("client").get("executor") or "local") == "remote" and remote.configured():
            return "on the remote machine " + str(remote.load().get("host") or "")
    except Exception:
        pass
    return "on this computer (nothing remote needed)"


def _teams_me():
    t = config.owner().get("teams") if isinstance(config.owner().get("teams"), dict) else {}
    return (str(t.get("name") or "") + " (matched by id)") if t.get("mri") else "not saved yet (setup.py teams-me)"


# ---------------------------------------------------------------------------------------------------------------
# access: what a worker can really reach (it runs as this Linux user with every permission prompt skipped)
# ---------------------------------------------------------------------------------------------------------------
def repos(root):
    main, copies = [], 0
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return main, copies
    for n in names:
        g = os.path.join(root, n, ".git")
        if os.path.isdir(g):
            main.append(n)
        elif os.path.isfile(g):  # a worktree
            copies += 1
    return main, copies


def other_folders(wid):
    """Start folders of the OTHER workspaces: a worker that runs as you can reach them too."""
    out, mine = [], config.workspace_cwd(wid)
    for k, w in config.workspaces().items():
        p = config.workspace_cwd(k)
        if k != wid and p != mine and p != HOME and os.path.isdir(p):
            out.append({"path": p.replace(HOME, "~", 1), "what": "%s workspace" % (w.get("label") or k)})
    return out


def aws_orgs():
    c = configparser.RawConfigParser()
    try:
        c.read(HOME + "/.aws/config")
    except configparser.Error:
        return [], 0
    sessions, counts, accts = [], {}, {}
    for s in c.sections():
        if s.startswith("sso-session "):
            sessions.append(s.split(" ", 1)[1])
        elif s.startswith("profile "):
            k = c[s].get("sso_session")
            if k:
                counts[k] = counts.get(k, 0) + 1
                accts.setdefault(k, set()).add(c[s].get("sso_account_id"))
    out = []
    ls = _load_json(os.path.join(HOME, ".aws/aws-login-state.json"), {}) or {}  # org -> last full login (aws-login)
    for s in sessions:
        exp = None
        d = _load_json(os.path.join(HOME, ".aws/sso/cache", hashlib.sha1(s.encode()).hexdigest() + ".json"), {})
        try:
            exp = calendar.timegm(time.strptime(d.get("expiresAt", "")[:19], "%Y-%m-%dT%H:%M:%S"))
        except ValueError:
            pass
        label, what, org = s, "%d profile(s)" % counts.get(s, 0), s
        rejected = os.path.exists(os.path.join(BOT, "aws-login-%s.rejected" % org))
        # radar: when the login really ends. The cached token lasts ~1 h and the CLI renews it with the
        # refresh token inside the 8 h Identity Center session that aws-login records; never a token value here.
        t0 = ls.get(org) if isinstance(ls.get(org), (int, float)) else None
        end = max(exp or 0, (t0 + 8 * 3600) if t0 and d.get("refreshToken") else 0) or None
        # "live" and "state" use the same rule as the radar (last full login + 8 h, else the cached
        # token's own expiry), not the ~1 h cached token alone: the uplinks panel said EXPIRED for live sessions
        live = bool(end and end > time.time())
        out.append({"key": org, "end": end, "rejected": rejected,
                    "org": label, "what": what, "login": s, "accounts": len(accts.get(s, set()) - {None}),
                    "profiles": counts.get(s, 0),
                    "live": live,
                    "state": ("logged in, %s left" % _left(end)) if live else
                             ("login expired %s; automatic login is paused (password rejected)" % (_ago(end) or ""))
                             if rejected else
                             ("login expired %s; a worker can log in again by itself (aws-login %s, no prompt for you)"
                              % (_ago(end) or "", org)) if end else "never logged in on this computer"})
    static = 0
    cr = configparser.RawConfigParser()
    try:
        cr.read(HOME + "/.aws/credentials")
        static = len(cr.sections())
    except configparser.Error:
        pass
    return out, static


def _left(exp):
    s = int(exp - time.time())
    return "%d h %d min" % (s // 3600, s % 3600 // 60) if s >= 3600 else "%d min" % (s // 60)


def gh_accounts():
    try:
        r = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True, timeout=12)
        txt = r.stdout + r.stderr
    except Exception:
        return []
    out = []
    for blk in re.split(r"\n(?=\s*[✓X!] )", txt):
        m = re.search(r"account (\S+)", blk)
        if m:
            out.append({"name": m.group(1), "active": "Active account: true" in blk})
    return out


def gcloud_account():
    t = _read(HOME + "/.config/gcloud/configurations/config_default", "") or ""
    m = re.search(r"^account\s*=\s*(\S+)", t, re.M)
    return m.group(1) if m else None


def claude_account(acc):
    cdir = config.claude_dir(acc)
    d = _load_json(os.path.join(cdir, ".claude.json"), {}) or _load_json(HOME + "/.claude.json", {})
    o = d.get("oauthAccount") or {}
    cr = _load_json(os.path.join(cdir, ".credentials.json"), {}).get("claudeAiOauth") or {}
    exp = (cr.get("refreshTokenExpiresAt") or 0) / 1000 or None
    try:  # the real check (also the macOS Keychain): core/claude_login.py, cached
        import claude_login
        live, how = claude_login.check(cdir)
    except Exception as e:
        live, how = bool(cr.get("refreshToken")) and (exp or 0) > time.time(), "file check (%s)" % e
    return {"slot": acc, "login": o.get("emailAddress"), "live": live, "exp": exp, "dir": cdir, "how": how}


# limits written in the worker rules; each must still be found in the rule text (honest check, shown in the UI)
LIMITS = [
    ("approval", "Production changes need your OK first.", "RULES", "production change"),
    ("approval", "Deletes, and anything that cannot be undone, need your OK first.", "RULES", "delete"),
    ("rule", "The asker gets a short acknowledgement first.", "RULES", "acknowledge"),
    ("rule", "Never print secrets (tokens, keys, passwords).", "RULES", "never print secrets"),
    ("rule", "Lessons are written down for next time.", "RULES", "lesson"),
    ("rule", "Later or repeated work uses a durable schedule.", "RULES", "schedule"),
    ("rule", "PR review asks: approve only, do not merge unless asked.", "PR_RULES", "merge"),
]


def _rules_for(wid, co):
    """{RULES, PR_RULES, OWNER_RULES} texts for a workspace (config first; chat-orders.py literals as fallback)."""
    out = {"RULES": config.rules_text(wid)}
    for k in ("PR_RULES", "OWNER_RULES"):
        if isinstance(co.get(k), str):
            out[k] = co[k]
    return out


def _access(wid, w, co, host, accs, orgs, static, gh):
    used = next((a for a in accs if a["live"]), None)
    cwd = config.workspace_cwd(wid)
    main, copies = repos(cwd)
    remote = w.get("executor") == "remote"
    start = cwd.replace(HOME, "~", 1)
    a = {
        "start_folder": ("%s on the remote executor (%s)" % (((w.get("remote") or {}).get("dir") or "~"),
                                                              (w.get("remote") or {}).get("host") or "not set")) if remote else start,
        "claude": {"accounts": accs, "used": used and used["slot"], "order": [x["slot"] for x in accs]},
        "permission_mode": ("All permission prompts skipped (--dangerously-skip-permissions)" if co.get("skip_permissions")
                            else {"acceptEdits": "File edits allowed, commands ask (Settings > Safety)",
                                  "plan": "Plan mode: read only until you approve (Settings > Safety)"}.get(
                                co.get("permission"), "Asks before each tool use (Settings > Safety)")),
        "runs_as": ("your user on the remote executor" if remote else
                    "%s on the %s" % (os.environ.get("USER") or os.path.basename(HOME), host)),
        "summary": ("Workers of this workspace run on the remote executor over ssh, not on this computer: only what "
                    "that machine holds is reachable." if remote else
                    "A worker starts in %s, but nothing limits it to that folder: it runs as you%s, so it can reach "
                    "everything you can on this %s (turn on the sandbox in Settings > Safety to limit it)." % (
                        start, ", with every permission prompt skipped" if co.get("skip_permissions") else
                        " and asks before tool uses that need a permission", host))
        if co.get("skip_permissions") or remote else "Workers ask before each tool use.",
        "repos": {"root": start, "label": "Repos", "main": [] if remote else main, "copies": 0 if remote else copies},
        "other_folders": [] if remote else other_folders(wid),
        "aws": [] if remote else orgs, "aws_static_profiles": 0 if remote else static,
        "github": [] if remote else gh,
        "gcloud": "" if remote else gcloud_account(),
        "chat": ("Posts and reads Google Chat as %s (any space you are in)" % os.path.basename(_cred_file())[:-5])
        if w.get("connection") == "gchat" else "Does not post in Google Chat",
        "telegram": "Messages you on Telegram",
        "fast_path": "", "conflicts": [],
        "note": ("These limits are instructions to Claude, not technical restrictions. The system itself "
                 "does not stop a worker from doing any of it."),
    }
    rt = _rules_for(wid, co)
    a["limits"] = [{"kind": kd, "text": t, "source": {"RULES": "Workspace rules", "PR_RULES": "PR reviews"}[src],
                    "found": q.lower() in (rt.get(src) or "").lower()} for kd, t, src, q in LIMITS if rt.get(src)]
    return a


def _group(wid, w, co, host, ppl, rs, accs, orgs, static, gh, owner):
    cid = w.get("connection") or ""
    alias = w.get("label") or (conns.alias(cid) if cid else wid.upper())
    platform = {"gchat": "Google Chat", "teams": "Microsoft Teams", "telegram": "Telegram"}.get(cid, cid or "Dashboard")
    members, spaces, triggers = [], [], []
    rp, rg = rs.get("people") or {}, rs.get("groups") or {}
    if cid == "gchat":
        P, sec = ppl.get("people") or {}, ppl.get("chat_orders") or {}
        for k in list(dict.fromkeys(list(sec.get("senders") or []) + list(sec.get("dms") or []))):
            nm = (P.get(k) or {}).get("name", k)
            p = rp.get(nm, {})
            dm_on, grp_on = p.get("dm", True), p.get("dm", True) or p.get("group", True)
            members.append({"name": nm, "dm_watched": k in (sec.get("dms") or []), "sender": k in (sec.get("senders") or []),
                            "dm_reply": dm_on and k in (sec.get("dms") or []), "group_reply": grp_on})
        spaces = [{"name": n, "reply": rg.get(sid, True)} for sid, n in (sec.get("spaces") or {}).items()]
        triggers = ["A member writes in their DM with you (no @mention needed)",
                    "A member @mentions you in a watched space",
                    "Anyone else @mentions you in a watched space (when \"Other teammates\" is on)",
                    "A teammate @mentions you with a GitHub PR link: review, approve, reply \"Approved\"",
                    "Plain thanks / ok / \"will do\" messages are ignored"]
    elif cid == "teams":
        for k, v in (w.get("people") or {}).items():
            members.append({"name": (v or {}).get("name", k), "note": "%s · Teams" % alias})
        pre = w.get("session_prefix") or "TEAMS-"
        triggers = ["A Teams message from a listed person: Teams Requests (every %d s) hands it to that person's own "
                    "Claude session (%s<name>)" % (conns.poll_s("teams", 60), pre),
                    "Not while you are chatting there yourself",
                    "Your reply as Claude on a Teams chat in the dashboard is typed into that session"]
    else:
        members = [{"name": config.owner_name(), "note": "owner (Telegram + dashboard)"}]
        triggers = ["A Telegram message to your bot goes to the active session (/use NAME to switch)",
                    "Telegram /new <name> starts one of your named sessions",
                    "Dashboard New task starts an ORDER worker with no teammate rules"]
    rules = []
    rt = _rules_for(wid, co)
    for key, title, when in [("RULES", "Workspace rules", "Every worker started in this workspace."),
                             ("PR_RULES", "PR reviews", "Added when the message carries a GitHub PR link."),
                             ("OWNER_RULES", "Your own tasks", "Workers you start from this dashboard (New task).")]:
        if rt.get(key) and (key == "RULES" or cid == "gchat"):
            rules.append({"key": key, "title": title, "when": when, "text": readable(rt[key], ppl, owner)})
    if cid in ("gchat", "teams"):
        try:  # default reply style (core/replystyle.py), editable: config/rules/reply-<conn>.md
            import replystyle
            rules.append({"key": "REPLY", "title": replystyle.LABEL[cid],
                          "when": "Every %s reply a worker writes. %s" % (
                              "Google Chat" if cid == "gchat" else "Teams",
                              "The default (change it: edit config/rules/reply-%s.md, or ask Claude)." % cid
                              if replystyle.is_default(cid) else "Your own text: config/rules/reply-%s.md." % cid),
                          "text": replystyle.text(cid, config.owner_name())})
        except Exception:
            pass
    if cid in ("gchat", "teams"):
        try:  # the per-person Permissions block (core/perms.py), as the workers get it today
            import importlib
            import perms as _perms
            importlib.reload(_perms)
            txt = "\n\n".join("== %s ==%s" % (m["name"], _perms.block(m["name"], wid).rstrip()) for m in members)
            rules.insert(1, {"key": "PERMS", "title": "Permissions (per person, from your switches)",
                             "when": "Added at the end of every teammate worker's instructions, read from the switches when "
                                     "the ask starts. Change them in the Permissions tab.", "text": txt})
        except Exception as e:
            rules.insert(1, {"key": "PERMS", "title": "Permissions", "when": "could not read: %s" % e, "text": ""})
    return {"id": wid, "conn": cid, "name": alias, "short": alias, "platform": platform,
            "members": members, "spaces": spaces, "others_group": rs.get("others_group", True) if cid == "gchat" else False,
            "triggers": triggers, "rules": rules,
            "access": _access(wid, w, co, host, accs, orgs, static, gh)}


def build(host):
    co = parse_chat_orders()
    ppl = people_data()
    owner = _owner_id()
    rs = _load_json(os.path.join(BOT, "chat-orders-replies.json"), None) or {}
    accs = [claude_account(a) for a in config.claude_accounts()]
    orgs, static = aws_orgs()
    gh = gh_accounts()
    W = config.workspaces()
    order = sorted(W, key=lambda k: {"gchat": 0, "teams": 1}.get(W[k].get("connection"), 2))  # chat team first
    groups = [_group(k, W[k], co, host, ppl, rs, accs, orgs, static, gh, owner) for k in order]
    rem = __import__("remote").load()
    rem = dict(rem or {}, not_needed=needed.off("remote"))
    return {"host": host, "built": int(time.time()), "built_local": _local(time.time()),
            "remote": rem,
            "connections": [_presence(dict(c, **{k: v for k, v in conns.get(c["id"]).items() if k in ("alias", "poll_s", "enabled")},
                                           defaults=conns.DEFAULTS.get(c["id"], {})))
                            for c in (google_chat(co, ppl), teams(), telegram())],
            "needed": needed.summary(),
            "groups": groups}


def _presence(c):
    """status = connected | broken | not_set_up | not_needed. Only "broken" (set up once, now failing) is a problem;
    a connector never set up, or one marked Not needed, is grey and never counted as needing attention."""
    cid = c["id"]
    set_up = {"gchat": bool(c.get("credential_file")), "teams": not c.get("soon"),
              "telegram": bool(c.get("connected"))}.get(cid, bool(c.get("connected")))
    c["set_up"] = set_up
    c["not_needed"] = needed.off(cid)
    c["status"] = ("not_needed" if c["not_needed"] else "connected" if c.get("connected") else
                   "broken" if set_up else "not_set_up")
    return c


def invalidate():
    _cache["v"] = None


def cached(host):
    if _cache["v"] is None or _cache["host"] != host or time.time() - _cache["t"] > 60:
        _cache.update(t=time.time(), host=host, v=build(host))
    return _cache["v"]


if __name__ == "__main__":
    import sys
    print(json.dumps(build(sys.argv[1] if len(sys.argv) > 1 else "laptop"), indent=1))
