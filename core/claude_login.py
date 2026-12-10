"""Is a Claude Code config dir logged in? Checked before ANY worker starts, so a message never spins up a Claude
session that has no login (it would sit at the sign-in screen and the asker would wait forever).

Which dir a worker uses: config.claude_dirs() = config/owner.json "claude_config_dirs" if set, else the
CLAUDE_CONFIG_DIR of the bot/dashboard process, else ~/.claude.

check(dir) -> (ok, how), cached (ok 5 min, not ok 30 s):
  1. CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY in this process's environment -> ok (Claude uses them first)
  2. `claude auth status --json` with that config dir: no tokens spent, ~0.2 s, and it also sees the macOS
     Keychain (where Claude keeps the login on a Mac)
  3. fallback when that command is missing (older Claude Code): <dir>/.credentials.json with an OAuth token, else
     (macOS) .claude.json with an "oauthAccount"

The default dir ~/.claude is special: when CLAUDE_CONFIG_DIR is NOT set, Claude reads ~/.claude.json and the
plain Keychain entry; exporting CLAUDE_CONFIG_DIR=~/.claude makes it look elsewhere (a separate .claude.json and,
on macOS, a different Keychain entry), i.e. "not logged in". env_line() therefore unsets it for that case.

Not logged in -> flag(): a "Needs you" card in the dashboard (run/claude-login-needs.json) telling the owner which
dir to log in; nothing is posted to the asker.
"""
import json
import os
import platform
import shlex
import shutil
import subprocess
import time

from paths import ROOT

HOME = os.path.expanduser("~")
DEFAULT_DIR = os.path.join(HOME, ".claude")
NEEDS = os.path.join(ROOT, "run", "claude-login-needs.json")
_cache = {}
OK_TTL, BAD_TTL = 300, 30


def _x(d):
    return os.path.normpath(os.path.expanduser(str(d or DEFAULT_DIR)))


def is_default(d):
    """True when `d` is ~/.claude and this process did not set CLAUDE_CONFIG_DIR (so Claude's own default applies)."""
    return _x(d) == _x(DEFAULT_DIR) and not os.environ.get("CLAUDE_CONFIG_DIR")


def env_for(d, base=None):
    """Environment to run Claude with config dir `d` (see is_default)."""
    env = dict(os.environ if base is None else base)
    if is_default(d):
        env.pop("CLAUDE_CONFIG_DIR", None)
    else:
        env["CLAUDE_CONFIG_DIR"] = _x(d)
    return env


def env_line(d):
    """The shell line for a launcher script."""
    return "unset CLAUDE_CONFIG_DIR" if is_default(d) else "export CLAUDE_CONFIG_DIR=%s" % shlex.quote(_x(d))


def claude_bin():
    p = os.path.join(HOME, ".local", "bin", "claude")
    return p if os.path.exists(p) else shutil.which("claude")


def _status(d):
    """`claude auth status --json` -> True / False, or None when the command is not available."""
    cl = claude_bin()
    if not cl:
        return None
    try:
        r = subprocess.run([cl, "auth", "status", "--json"], capture_output=True, text=True, timeout=20,
                           env=env_for(d), stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    try:
        j = json.loads(r.stdout)
    except ValueError:
        return None  # older Claude Code: no `auth status`
    return bool(j.get("loggedIn")) if isinstance(j, dict) and "loggedIn" in j else None


def _files(d):
    """(ok, how) from the files in the dir (fallback)."""
    try:
        with open(os.path.join(d, ".credentials.json")) as f:
            o = json.load(f).get("claudeAiOauth") or {}
    except (OSError, ValueError, AttributeError):
        o = {}
    if o.get("refreshToken") and (o.get("refreshTokenExpiresAt") or 0) and o["refreshTokenExpiresAt"] / 1000 < time.time():
        return False, "the login in %s/.credentials.json has expired" % d
    if o.get("accessToken") or o.get("refreshToken"):
        return True, "credentials file"
    if platform.system() == "Darwin":  # the token is in the Keychain; .claude.json says who is signed in
        cj = os.path.join(HOME, ".claude.json") if is_default(d) else os.path.join(d, ".claude.json")
        try:
            with open(cj) as f:
                acct = (json.load(f) or {}).get("oauthAccount")
            if acct:
                return True, "macOS Keychain (.claude.json has an account)"
        except (OSError, ValueError):
            pass
    return False, "no Claude login found in %s" % d


TOKEN_KEYS = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")


def check(d=None, fresh=False):
    """(ok, how) for config dir `d` (default: the first configured dir)."""
    if d is None:
        import config
        d = config.claude_dir("1")
    d = _x(d)
    hit = _cache.get(d)
    if hit and not fresh and time.time() - hit[0] < (OK_TTL if hit[1] else BAD_TTL):
        return hit[1], hit[2]
    if any(os.environ.get(k) for k in TOKEN_KEYS):
        res = (True, "token in the environment")
    elif not os.path.isdir(d) and not is_default(d):
        res = (False, "the folder %s does not exist" % d)
    else:
        st = _status(d)
        res = (True, "claude auth status") if st else \
            (False, "claude auth status: not logged in") if st is False else _files(d)
    _cache[d] = (time.time(), res[0], res[1])
    return res


def hint(d):
    d = _x(d)
    run = "claude" if is_default(d) else "CLAUDE_CONFIG_DIR=%s claude" % d
    return ("Claude is not logged in for %s: run `%s` and /login, or pick the right folder in config/owner.json "
            "(claude_config_dirs) / Settings." % (d, run))


def first_ok(dirs):
    """The first dir of `dirs` with a login, else None."""
    for d in dirs:
        if check(d)[0]:
            return d
    return None


# ---------------------------------------------------------------------------------------------------------------
# Needs you
def _load():
    try:
        with open(NEEDS) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(d):
    os.makedirs(os.path.dirname(NEEDS), exist_ok=True)
    with open(NEEDS + ".tmp", "w") as f:
        json.dump(d, f, indent=1)
    os.replace(NEEDS + ".tmp", NEEDS)


def flag(d, where="this computer", who="", why=""):
    """Record (once per dir + place) that a worker could not start because of the login."""
    d = _x(d) if where == "this computer" else str(d)
    k = "%s|%s" % (where, d)
    n = _load()
    e = n.get(k) or {"since": int(time.time()), "dir": d, "where": where, "waiting": []}
    e["t"] = int(time.time())
    e["why"] = why or e.get("why") or ""
    e["hint"] = hint(d) if where == "this computer" else (
        "Claude is not logged in on %s for %s: ssh there, run `claude` and /login (or set the right folder in "
        "Settings > Connections > Remote machine)." % (where, d))
    if who and who not in e["waiting"]:
        e["waiting"] = (e["waiting"] + [who])[-10:]
    n[k] = e
    _save(n)
    return e


def clear(d=None, where="this computer"):
    n = _load()
    if d is None:
        keys = [k for k, v in n.items() if v.get("where") == where and check(v["dir"])[0]] \
            if where == "this computer" else []
    else:
        keys = ["%s|%s" % (where, _x(d) if where == "this computer" else d)]
    hit = [k for k in keys if n.pop(k, None) is not None]
    if hit:
        _save(n)
    return hit


def clear_where(where):
    """Drop every login problem recorded for a place (e.g. the remote machine, once a session started there)."""
    n = _load()
    hit = [k for k, v in n.items() if v.get("where") == where]
    for k in hit:
        n.pop(k)
    if hit:
        _save(n)
    return hit


def needs():
    """Open login problems; local ones that are fixed by now are dropped."""
    n = _load()
    if any(v.get("where") == "this computer" for v in n.values()):
        clear()
        n = _load()
    return n


def guard(d, who="", why=""):
    """Before starting a worker: (True, "") or (False, hint) after flagging it for the owner."""
    ok, how = check(d)
    if ok:
        return True, ""
    flag(d, who=who, why=how)
    return False, hint(d)


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
    import config
    for d in (sys.argv[1:] or config.claude_dirs()):
        ok, how = check(d, fresh=True)
        print("%-50s %s (%s)" % (_x(d), "logged in" if ok else "NOT logged in", how))
