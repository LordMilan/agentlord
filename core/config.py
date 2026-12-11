"""Secrets and JSON config for the bots. See config/README.md.

- config/env.secret: KEY=value lines, secrets only (gitignored, mode 600). Process environment variables of the
  same name win, so a test can override one value.
- config/<name>.json: your own settings (gitignored; only config/*.example.json is tracked).
- config/local/<name>.json: per-host overrides, deep-merged over config/<name>.json. Everything the dashboard
  creates or edits is written there (save_local), never into a tracked file.

Credentials that belong to other tools stay where they are and are only referenced by path (Google OAuth file in
~/.google_workspace_mcp, Claude config dirs, ~/.aws, ssh keys).
"""
import json
import os
import time

from paths import CONFIG, LOCAL

ENV_FILE = os.path.join(CONFIG, "env.secret")
_env_cache = {"mtime": None, "data": {}}


def _parse(path):
    out = {}
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                    v = v[1:-1]
                out[k.strip()] = v
    except OSError:
        pass
    return out


def env():
    """All KEY=value pairs of config/env.secret (re-read when the file changes)."""
    try:
        m = os.path.getmtime(ENV_FILE)
    except OSError:
        m = None
    if m != _env_cache["mtime"]:
        _env_cache["mtime"], _env_cache["data"] = m, _parse(ENV_FILE)
    return _env_cache["data"]


def get(key, default=None):
    v = os.environ.get(key)
    if v not in (None, ""):
        return v
    v = env().get(key)
    return default if v in (None, "") else v


def set_secret(key, value):
    """Write one KEY=value into env.secret (used once, when a Telegram bot is first paired)."""
    lines, done = [], False
    try:
        with open(ENV_FILE) as f:
            lines = f.read().splitlines()
    except OSError:
        pass
    for i, line in enumerate(lines):
        if line.split("=", 1)[0].strip() == key:
            lines[i], done = f"{key}={value}", True
    if not done:
        lines.append(f"{key}={value}")
    tmp = ENV_FILE + ".tmp"
    with open(tmp, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, ENV_FILE)


def telegram(prefix="TELEGRAM"):
    """{"token", "pair_code", "chat_id"} of a Telegram bot: TELEGRAM (the main bridge) or another prefix (a second bot)."""
    chat = get(f"{prefix}_CHAT_ID")
    try:
        chat = int(chat) if chat else None
    except ValueError:
        chat = None
    return {"token": get(f"{prefix}_BOT_TOKEN"), "pair_code": get(f"{prefix}_PAIR_CODE"), "chat_id": chat}


def _merge(base, over):
    if isinstance(base, dict) and isinstance(over, dict):
        out = dict(base)
        for k, v in over.items():
            out[k] = _merge(base.get(k), v)
        return out
    return over


def _load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def path(name):
    return os.path.join(CONFIG, name + ".json")


def local_path(name):
    return os.path.join(LOCAL, name + ".json")


def load_json(name, default=None):
    """config/<name>.json deep-merged with the host's config/local/<name>.json. Raises on a broken file."""
    base, over = _load(path(name)), _load(local_path(name))
    if base is None and over is None:
        return default
    return _merge(base or {}, over) if over is not None else base


def save_local(name, updates):
    """Merge `updates` into config/local/<name>.json (this host only, gitignored)."""
    os.makedirs(LOCAL, exist_ok=True)
    cur = _load(local_path(name)) or {}
    cur = _merge(cur, updates)
    tmp = local_path(name) + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cur, f, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, local_path(name))
    return cur


# ---------------------------------------------------------------------------------------------------------------
# Owner (config/owner.json): display name, IANA timezone, Claude config dirs. Generic defaults in code only.
DEFAULT_OWNER = {"name": "Owner", "timezone": "UTC", "claude_config_dirs": []}


def owner():
    try:
        d = load_json("owner", {}) or {}
    except Exception:
        d = {}
    out = dict(DEFAULT_OWNER)
    out.update({k: v for k, v in d.items() if v not in (None, "")})
    out["name"] = str(out.get("name") or "Owner").strip() or "Owner"
    return out


def owner_name():
    """The owner's display name. Also the label written into transcripts/boards ("<name> (from the dashboard): ...")
    and read back by the dashboard, so writer and reader always agree."""
    return owner()["name"]


def tz_name():
    return str(owner().get("timezone") or "UTC")


def tz():
    """zoneinfo of the owner's timezone (UTC when unknown)."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(tz_name())
    except Exception:
        import datetime
        return datetime.timezone.utc


def local_dt(t=None):
    import datetime
    return datetime.datetime.fromtimestamp(time.time() if t is None else t, tz())


def local_day(t=None):
    """YYYY-MM-DD in the owner's timezone."""
    return local_dt(t).strftime("%Y-%m-%d")


def tz_abbr(t=None):
    """Short label of the owner's timezone (e.g. UTC, CET); falls back to the IANA name."""
    a = local_dt(t).tzname() or ""
    return a if a and not a.startswith(("+", "-")) else tz_name()


def claude_dirs():
    """Claude Code config dirs to use, in order (config/owner.json claude_config_dirs; default: CLAUDE_CONFIG_DIR
    or ~/.claude)."""
    ds = []
    for x in owner().get("claude_config_dirs") or []:  # 2026-12-11: same folder twice (by real path) counts once
        x = os.path.expanduser(str(x)) if x else ""
        if x and os.path.realpath(x) not in [os.path.realpath(y) for y in ds]:
            ds.append(x)
    if not ds:
        ds = [os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")]
    return ds


def claude_dir(acc=None):
    """A Claude config dir by account id: "1" = the first of claude_dirs(), "2" the second, ...; a path is returned
    as is; None/unknown = the first."""
    ds = claude_dirs()
    a = str(acc or "").strip()
    if a.startswith(("/", "~")):
        return os.path.expanduser(a)
    try:
        return ds[int(a) - 1]
    except (ValueError, IndexError):
        return ds[0]


def claude_accounts():
    """Account ids ("1", "2", ...) for claude_dirs()."""
    return [str(i + 1) for i in range(len(claude_dirs()))]


# ---------------------------------------------------------------------------------------------------------------
# Workspaces (config/workspaces.json): where tasks from a connection run and under which rules.
DEFAULT_WORKSPACES = {
    "work": {"label": "WORK", "connection": "gchat", "cwd": "~", "executor": "local", "rules_file": ""},
    "client": {"label": "CLIENT", "connection": "teams", "cwd": "~", "executor": "local", "rules_file": "",
               "session_prefix": "CLIENT-teams-", "remote": {"host": "", "dir": "~/agentlord-remote"}},
    "me": {"label": "ME", "connection": "telegram", "cwd": "~", "executor": "local", "rules_file": ""},
}
DEFAULT_RULES = """Rules:
- Acknowledge the asker first with a short "On it" and an estimate.
- Ask the owner before any production change, any delete, or anything you cannot undo.
- Never print secrets (tokens, keys, passwords) in a reply, a log or a file you share.
- When you learn something that will help next time, write a lesson (see the lessons block).
- For anything that must happen later or repeatedly, use a durable schedule, not a sleep in this session.
"""


def workspaces():
    try:
        d = (load_json("workspaces", {}) or {}).get("workspaces") or {}
    except Exception:
        d = {}
    out = {k: dict(v) for k, v in DEFAULT_WORKSPACES.items()}
    for k, v in d.items():
        if isinstance(v, dict):
            out[k] = _merge(out.get(k) or {}, v)
    return out


def workspace(wid):
    return workspaces().get(wid) or {"label": str(wid).upper(), "cwd": "~", "executor": "local", "rules_file": ""}


def workspace_cwd(wid):
    return os.path.expanduser(str(workspace(wid).get("cwd") or "~"))


def rules_text(wid, default=None):
    """Worker rules of a workspace: its "rules" text, else the file named by "rules_file" (relative to config/),
    else config/rules/<wid>.md, else the generic default."""
    w = workspace(wid)
    if w.get("rules"):
        return str(w["rules"])
    for f in (w.get("rules_file"), os.path.join("rules", wid + ".md")):
        if not f:
            continue
        p = f if os.path.isabs(f) else os.path.join(CONFIG, f)
        try:
            with open(os.path.expanduser(p)) as fh:
                return fh.read()
        except OSError:
            pass
    return DEFAULT_RULES if default is None else default


def sessions():
    """Named owner Claude sessions (Telegram /use NAME, dashboard Sessions): config/workspaces.json "sessions",
    e.g. {"MAIN": {"cwd": "~", "account": "1", "workspace": "me"}}. Default: one MAIN session in ~."""
    try:
        d = (load_json("workspaces", {}) or {}).get("sessions") or {}
    except Exception:
        d = {}
    return d or {"MAIN": {"cwd": "~", "account": "1", "workspace": "me"}}


CLAUDE_KEYS = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")


def load_claude_env():
    """A Claude login kept in config/env.secret (CLAUDE_CODE_OAUTH_TOKEN from `claude setup-token`, or
    ANTHROPIC_API_KEY) goes into this process's environment, so the login check (core/claude_login.py) and every
    child process see it. A value already set wins. Workers in tmux get it from scripts/claude-env.sh."""
    try:
        e = env()
    except Exception:
        return
    for k in CLAUDE_KEYS:
        if e.get(k) and not os.environ.get(k):
            os.environ[k] = e[k]


load_claude_env()
