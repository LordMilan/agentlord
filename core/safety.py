"""Worker safety: permission mode, bubblewrap sandbox with folder access
lists and hard limits (a PreToolUse hook, core/guard.py), per profile.

Profiles:
  owner     the owner's own dashboard tasks + sessions (New task, Continue, scheduled orders, Telegram sessions)
  teammate  ORDER workers started from a teammate's Chat ask
  remote    workers on the remote machine (stored only; enforcement there comes later)

Settings are owner-local: config/safety.json (optional) deep-merged with config/local/safety.json (this host,
gitignored; the dashboard writes there and mirrors to the other host).

DEFAULTS ("workers ask permission by default"): teammate and remote workers start in Claude Code's "default"
permission mode (every tool use that needs a permission is asked, and shows up as Needs you), the owner's own
sessions in "acceptEdits" (file edits allowed, shell commands still asked). No sandbox, no limits. Switch a profile
to "bypass" (--dangerously-skip-permissions) in Settings > Safety only if you accept what that means.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import time

import config
from paths import ROOT

HOME = os.path.expanduser("~")
PROFILES = ("owner", "teammate", "remote")
MODES = ("bypass", "acceptEdits", "default", "plan")
KINDS = ("command", "path")
HOOK_MATCHER = "Bash|Write|Edit|MultiEdit|NotebookEdit"
GATE_DIR = os.path.join(ROOT, "run", "safety-gate")
SETTINGS_DIR = os.path.join(ROOT, "run", "safety")
GUARD = os.path.join(ROOT, "core", "guard.py")
CLAUDE = os.path.join(HOME, ".local", "bin", "claude")
_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")

DEFAULT_PROFILE = {"permission": "default", "sandbox": False, "folders": {"rw": [], "ro": [], "hidden": []},
                   "limits": [], "gate_minutes": 30}
DEFAULT_PERMISSION = {"owner": "acceptEdits", "teammate": "default", "remote": "default"}
DEFAULTS = {p: dict(json.loads(json.dumps(DEFAULT_PROFILE)), permission=DEFAULT_PERMISSION[p]) for p in PROFILES}

# Shown in the UI as "Use suggested"; never applied by themselves.
SUGGESTED = {
    "owner": {
        "rw": ["~/projects", "~/.aws/sso/cache", "~/.aws/cli/cache"],
        "ro": ["~/.aws/config", "~/.config/gh", "~/.ssh"],
        "hidden": ["~/.password-store", "~/.gnupg", "~/.secrets"],
    },
    "teammate": {
        "rw": ["~/work", "~/.aws/sso/cache", "~/.aws/cli/cache"],
        "ro": ["~/.aws/config", "~/.config/gh"],
        "hidden": ["~/.password-store", "~/.gnupg", "~/.secrets", "~/.aws/credentials", "~/.ssh"],
    },
    "remote": {
        "rw": ["~/work"],
        "ro": [],
        "hidden": ["~/.ssh", "~/.aws/credentials"],
    },
}
SUGGESTED_LIMITS = [
    {"pattern": r"\b(terraform|terragrunt|tofu)\b.*\b(destroy|apply)\b.*\b(prod|production)\b",
     "reason": "apply/destroy in a prod env needs the owner", "kind": "command"},
    {"pattern": r"\brm\s+-[a-z]*r[a-z]*f?\s+(/|~|\$HOME)(\s|$)", "reason": "recursive delete of / or home", "kind": "command"},
    {"pattern": r"\bgit\s+push\b.*(--force\b|\s-f\b)", "reason": "force push", "kind": "command"},
    {"pattern": r"\bsecretsmanager\s+(get-secret-value|put-secret-value|delete-secret)\b",
     "reason": "secret access", "kind": "command"},
    {"pattern": r"(\.password-store|\.gnupg|/\.ssh/id_|\.secrets/|\.credentials\.json)", "reason": "secret files",
     "kind": "path"},
]

# Always visible inside the sandbox (only those that exist). The worker's cwd + Claude config dir are added per launch.
ALWAYS_RW = [os.path.join(ROOT, "orders"), os.path.join(ROOT, "run")]
ALWAYS_RO = ["~/.local", "~/bin", "~/.nvm", "~/.gitconfig",
             os.path.join(ROOT, "core"), os.path.join(ROOT, "scripts"), os.path.join(ROOT, "config")]
# helper entry points at the repo root the worker prompts may call (only those that exist are bound)
HELPERS = ["order-board.py", "tgsend.py", "tg-send.py", "gchat.py", "bridge.py"]
# inside the rw run/ folder these stay read-only: the owner's gate and the generated hook settings
ALWAYS_RO_LAST = [GATE_DIR, SETTINGS_DIR]


def _x(p):
    return os.path.normpath(os.path.expanduser(str(p).strip()))


def _copy(d):
    return json.loads(json.dumps(d))


def _clean_profile(p, name=None):
    out = _copy(DEFAULTS.get(name, DEFAULT_PROFILE))
    if not isinstance(p, dict):
        return out
    if p.get("permission") in MODES:
        out["permission"] = p["permission"]
    out["sandbox"] = bool(p.get("sandbox"))
    f = p.get("folders") or {}
    for k in ("rw", "ro", "hidden"):
        v = f.get(k) if isinstance(f, dict) else None
        out["folders"][k] = [str(x) for x in v if isinstance(x, str) and x.strip()] if isinstance(v, list) else []
    lim = []
    for r in p.get("limits") or []:
        if isinstance(r, dict) and r.get("pattern"):
            lim.append({"pattern": str(r["pattern"]), "reason": str(r.get("reason") or "blocked by the owner's limit"),
                        "kind": r.get("kind") if r.get("kind") in KINDS else "command"})
    out["limits"] = lim
    try:
        out["gate_minutes"] = max(1, min(1440, int(p.get("gate_minutes") or 30)))
    except (TypeError, ValueError):
        pass
    return out


def load():
    """{profile: settings} with defaults filled in. A broken file = defaults (never blocks a launch)."""
    try:
        d = config.load_json("safety", {}) or {}
    except Exception:
        d = {}
    pr = d.get("profiles") if isinstance(d, dict) else None
    pr = pr if isinstance(pr, dict) else {}
    return {name: _clean_profile(pr.get(name), name) for name in PROFILES}


def profile(name):
    return load().get(name if name in PROFILES else "teammate")


def is_default(p, name="teammate"):
    return _clean_profile(p, name) == DEFAULTS.get(name, DEFAULT_PROFILE)


# --------------------------------------------------------------------------------------------------------------
# launch
# --------------------------------------------------------------------------------------------------------------
def settings_path(name):
    return os.path.join(SETTINGS_DIR, "settings-%s.json" % name)


REPLY_HOOK = os.path.join(ROOT, "hooks", "tg-hook.sh")


def self_allow(owner=True):
    """2026-12-10: allow rules for the read-only / self tools a worker runs on this install, so they never stop on a
    permission prompt: the order board (list, note, done, tell), the setup checks, and (owner's own workers only) GETs to
    the local dashboard API. Absolute paths (a worker may start in another folder) plus the plain form for the app
    folder. POSTs to the dashboard still ask (see ASK_RULES)."""
    board = os.path.join(ROOT, "order-board.py")
    out = []
    for b in (board, "order-board.py"):
        out += ["Bash(python3 %s %s:*)" % (b, v) for v in ("list", "note", "done", "tell")]
    for sp in (os.path.join(ROOT, "scripts", "setup.py"), "scripts/setup.py"):
        out += ["Bash(python3 %s check:*)" % sp, "Bash(python3 %s show:*)" % sp, "Bash(python3 %s --help)" % sp]
    if owner:
        for h in ("http://localhost:", "http://127.0.0.1:"):
            out += ['Bash(curl -s -H "X-Dash: 1" %s*)' % h, 'Bash(curl -s -m 10 -H "X-Dash: 1" %s*)' % h,
                    'Bash(curl -sS -H "X-Dash: 1" %s*)' % h]
    return out


def own_task_allow(name, root=None):
    """2026-12-11: Claude flags that let worker <name> read its OWN task files (orders/<name>-*.md, written by
    chat-orders: "Read <file> now and follow it exactly") without a permission prompt. Before, every worker that asks
    (teammates by default, or the owner's "Ask for everything") stopped first on "Read file ... Do you want to
    proceed?" for its own task. Only that order's files: other orders stay unreadable without asking."""
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", str(name or "")):
        return []
    d = os.path.join(root or ROOT, "orders")
    return ["--allowedTools", "Read(/%s/%s-*.md)" % (d, name)]  # "//abs/path" = an absolute path in a Claude rule


# A dashboard POST changes settings: always ask, even when an allow rule above matches the prefix.
ASK_RULES = ["Bash(curl * -d *)", "Bash(curl * --data*)", "Bash(curl * -X POST*)", "Bash(curl -X POST*)"]


def write_settings(name, limits=True, reply=False):
    """The --settings file for a worker. limits: core/guard.py as the PreToolUse hook. reply: hooks/tg-hook.sh as the
    Stop / Notification / StopFailure hook, which posts the answer back to where the prompt came from (Google Chat
    notes space, Telegram); used by the owner's own sessions (core/bridge.py). The hooks ride on --settings, so the
    person's own Claude config is never edited. Returns its path."""
    os.makedirs(SETTINGS_DIR, exist_ok=True)
    hooks = {}
    if limits:
        hooks["PreToolUse"] = [{"matcher": HOOK_MATCHER, "hooks": [
            {"type": "command", "command": "python3 " + shlex.quote(GUARD), "timeout": 15}]}]
    if reply:
        for ev, arg in (("Stop", "stop"), ("Notification", "notify"), ("StopFailure", "fail")):
            hooks[ev] = [{"hooks": [{"type": "command", "command": "bash %s %s" % (shlex.quote(REPLY_HOOK), arg),
                                     "timeout": 30}]}]
    path = settings_path(name + ("-reply" if reply else ""))
    tmp = path + ".tmp"
    data = {"hooks": hooks}
    if name == "owner":  # 2026-12-10: the owner's workers never stop on the read-only self tools
        data["permissions"] = {"allow": self_allow(owner=True), "ask": ASK_RULES}
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)
    return path


def claude_args(name, prof=None, reply=False):
    """Claude flags for the profile: permission mode (+ --settings with the guard hook when it has limits, and the
    reply hooks when `reply`)."""
    p = prof or profile(name)
    out = ["--dangerously-skip-permissions"] if p["permission"] == "bypass" else ["--permission-mode", p["permission"]]
    # 2026-12-10: the owner's own workers in a prompting mode get the self-tool allow rules (write_settings)
    if p["limits"] or reply or (name == "owner" and p["permission"] != "bypass"):
        out += ["--settings", write_settings(name, limits=bool(p["limits"]), reply=reply)]
    return out


def bwrap_path():
    return shutil.which("bwrap") or ("/usr/bin/bwrap" if os.path.exists("/usr/bin/bwrap") else None)


def _too_broad(path):
    return path in ("/", HOME, os.path.dirname(HOME))


def wrap(name, cwd, config_dir, prof=None):
    """bubblewrap argv prefix for the profile, or [] when its sandbox is off.
    / read-only, home hidden (tmpfs), then only the allowed folders bound back; network kept; own PID namespace."""
    p = prof or profile(name)
    if not p["sandbox"]:
        return []
    bw = bwrap_path() or "bwrap"
    a = [bw, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--bind", "/tmp", "/tmp", "--tmpfs", HOME]
    binds = []  # (path, rw)
    cwd_x = _x(cwd) if cwd else ""
    if cwd_x and not _too_broad(cwd_x):
        binds.append((cwd_x, True))
    if config_dir:
        binds.append((_x(config_dir), True))
    binds += [(_x(x), True) for x in ALWAYS_RW] + [(_x(x), False) for x in ALWAYS_RO]
    binds += [(_x(x), True) for x in p["folders"]["rw"] if not _too_broad(_x(x))]
    binds += [(_x(x), False) for x in p["folders"]["ro"] if not _too_broad(_x(x))]
    seen, uniq = {}, []
    for path, rw in binds:  # a later entry for the same path wins (profile lists override the defaults)
        seen[path] = rw
    for path, rw in binds:
        if path in seen:
            uniq.append((path, seen.pop(path)))
    uniq.sort(key=lambda b: b[0].count("/"))  # parents first, so a child bind overrides its parent
    for path, rw in uniq:
        if os.path.lexists(path):
            a += ["--bind" if rw else "--ro-bind", path, path]
    for h in HELPERS:  # keep the root entry points as symlinks so their realpath still finds core/
        hp = os.path.join(ROOT, h)
        if os.path.islink(hp):
            a += ["--symlink", os.readlink(hp), hp]
        elif os.path.exists(hp):
            a += ["--ro-bind", hp, hp]
    for path in ALWAYS_RO_LAST:
        os.makedirs(path, exist_ok=True)
        a += ["--ro-bind", path, path]
    for h in p["folders"]["hidden"]:
        hx = _x(h)
        if os.path.isdir(hx):
            a += ["--tmpfs", hx]
        elif os.path.lexists(hx):
            a += ["--ro-bind", "/dev/null", hx]
    if cwd_x:
        a += ["--chdir", cwd_x]
    return a + ["--unshare-pid", "--die-with-parent", "--"]


def accept_bypass(config_dir):
    """2026-12-10: the owner chose bypass for their own profile: pre-accept Claude Code's one-time "Bypass Permissions
    mode" warning in that config dir (core/claude_trust.py ensure_bypass_accepted). Never called for teammate or
    remote profiles. Returns (ok, msg), never raises."""
    try:
        import claude_trust
        return claude_trust.ensure_bypass_accepted(config_dir)
    except Exception as e:
        return False, str(e)


def launch_line(name, cwd, config_dir, extra=(), pre=(), claude=None, prof=None, reply=False):
    """The shell command line that starts Claude for the profile (used in the run-*.sh / resume scripts).
    Example (teammate default): `<claude> [pre] --permission-mode default [extra]`."""
    p = prof or profile(name)
    try:  # 2026-12-10: a bot-started worker must never hang on "Do you trust this folder?"
        import claude_trust
        claude_trust.ensure_trusted(cwd, config_dir)
    except Exception:
        pass
    if name == "owner" and p["permission"] == "bypass":
        accept_bypass(config_dir)  # 2026-12-10: never exit at the one-time bypass warning (owner's choice only)
    w = wrap(name, cwd, config_dir, p)
    if w and not bwrap_path():
        return "echo %s; false" % shlex.quote("Sandbox is on for profile %s but bubblewrap (bwrap) is not installed "
                                              "on this computer; the worker was not started." % name)
    argv = w + [claude or CLAUDE] + list(pre) + claude_args(name, p, reply=reply) + list(extra)
    return " ".join(shlex.quote(str(x)) for x in argv)


def summary(name, prof=None):
    """One line for headers: 'teammate: bypass, sandboxed, 3 limits'."""
    p = prof or profile(name)
    bits = [p["permission"]]
    if p["sandbox"]:
        bits.append("sandboxed")
    if p["limits"]:
        bits.append("%d limit%s" % (len(p["limits"]), "" if len(p["limits"]) == 1 else "s"))
    return "%s: %s" % (name, ", ".join(bits))


# --------------------------------------------------------------------------------------------------------------
# gate (owner opens the limits of one session for gate_minutes; core/guard.py honours it)
# --------------------------------------------------------------------------------------------------------------
def gate_open(session):
    """Touch run/safety-gate/<session>: the guard lets that session through for its profile's gate_minutes."""
    if not _NAME.match(session or ""):
        return False, "bad session name"
    os.makedirs(GATE_DIR, exist_ok=True)
    with open(os.path.join(GATE_DIR, session), "w") as f:
        f.write(str(int(time.time())))
    return True, "limits open for %s" % session


def gate_close(session):
    if not _NAME.match(session or ""):
        return False, "bad session name"
    try:
        os.remove(os.path.join(GATE_DIR, session))
    except FileNotFoundError:
        pass
    return True, "limits closed for %s" % session


def gates():
    """{session: seconds since opened} of every gate file."""
    out = {}
    try:
        for f in os.listdir(GATE_DIR):
            if _NAME.match(f):
                out[f] = int(time.time() - os.path.getmtime(os.path.join(GATE_DIR, f)))
    except OSError:
        pass
    return out


# --------------------------------------------------------------------------------------------------------------
# dashboard: view / save / test
# --------------------------------------------------------------------------------------------------------------
def view():
    return {"profiles": load(), "defaults": DEFAULTS, "suggested": SUGGESTED, "suggested_limits": SUGGESTED_LIMITS,
            "modes": list(MODES), "bwrap": bwrap_path(), "gates": gates(), "home": HOME,
            "always": {"rw": ALWAYS_RW, "ro": ALWAYS_RO, "helpers": HELPERS},
            "summary": {n: summary(n, p) for n, p in load().items()}}


def validate(name, p):
    """(clean profile, None) or (None, error)."""
    if name not in PROFILES:
        return None, "unknown profile %r" % name
    if not isinstance(p, dict):
        return None, "profile must be an object"
    if p.get("permission") not in MODES:
        return None, "permission must be one of " + ", ".join(MODES)
    f = p.get("folders") or {}
    if not isinstance(f, dict):
        return None, "folders must be an object"
    for k in ("rw", "ro", "hidden"):
        v = f.get(k, [])
        if not isinstance(v, list) or len(v) > 60:
            return None, "folders.%s must be a list (max 60)" % k
        for x in v:
            if not isinstance(x, str) or not x.strip():
                return None, "folders.%s: empty path" % k
            x = x.strip()
            if not (x.startswith("/") or x == "~" or x.startswith("~/")):
                return None, "folders.%s: %r must be absolute or start with ~/" % (k, x)
            if ".." in x.split("/") or any(c in x for c in "\n\r\0"):
                return None, "folders.%s: %r is not allowed" % (k, x)
            if k != "hidden" and _too_broad(_x(x)):
                return None, "folders.%s: %r would expose the whole home or / (list the folders inside it)" % (k, x)
    if p.get("sandbox") and not [x for x in f.get("rw", []) if x.strip()]:
        return None, "sandbox on needs at least one read-write folder"
    lim = p.get("limits") or []
    if not isinstance(lim, list) or len(lim) > 100:
        return None, "limits must be a list (max 100)"
    for i, r in enumerate(lim, 1):
        if not isinstance(r, dict) or not str(r.get("pattern") or "").strip():
            return None, "limit %d: empty pattern" % i
        try:
            re.compile(r["pattern"], re.I)
        except re.error as e:
            return None, "limit %d: bad regex (%s)" % (i, e)
        if r.get("kind", "command") not in KINDS:
            return None, "limit %d: kind must be command or path" % i
    try:
        g = int(p.get("gate_minutes", 30))
    except (TypeError, ValueError):
        return None, "gate_minutes must be a number"
    if not 1 <= g <= 1440:
        return None, "gate_minutes must be 1..1440"
    q = _copy(p)
    q["folders"] = {k: [x.strip() for x in f.get(k, [])] for k in ("rw", "ro", "hidden")}
    q["limits"] = [{"pattern": r["pattern"].strip(), "reason": str(r.get("reason") or "").strip()
                    or "blocked by the owner's limit", "kind": r.get("kind") or "command"} for r in lim]
    q["gate_minutes"] = g
    return _clean_profile(q, name), None


def owner_config_dirs():
    """The Claude config dirs the owner's workers use (config.claude_dirs(), else the default ~/.claude)."""
    try:
        ds = [d for d in config.claude_dirs() if d]
    except Exception:
        ds = []
    return ds or [os.path.join(HOME, ".claude")]


def save(body):
    """body: {"profile": name, "data": {...}} or {"profiles": {name: {...}}}; {"profile": name, "reset": 1} = defaults.
    Returns (ok, msg)."""
    items = {}
    if isinstance(body.get("profiles"), dict):
        items = body["profiles"]
    elif body.get("profile"):
        items = {body["profile"]: DEFAULTS.get(body["profile"], DEFAULT_PROFILE) if body.get("reset") else body.get("data")}
    if not items:
        return False, "nothing to save"
    clean = {}
    for n, p in items.items():
        c, err = validate(n, p)
        if err:
            return False, "%s: %s" % (n, err)
        clean[n] = c
    config.save_local("safety", {"profiles": clean})
    if (clean.get("owner") or {}).get("permission") == "bypass":
        for d in owner_config_dirs():
            accept_bypass(d)
    return True, "saved " + "; ".join(summary(n, c) for n, c in clean.items())


PROBES = ["~", "~/projects", "~/work", "~/.aws", "~/.aws/credentials", "~/.ssh",
          "~/.password-store", "~/.gnupg", "~/.secrets", "~/.config/gh",
          os.path.join(ROOT, "orders"), os.path.join(ROOT, "run"), GATE_DIR,
          os.path.join(ROOT, "config"), "~/.gitconfig", "/tmp"]

_PROBE_PY = r"""
import os, stat, sys
mnt = {}
for l in open("/proc/self/mountinfo"):
    a = l.split(" - ")
    mnt[a[0].split()[4].replace("\\040", " ")] = a[1].split()[0]
home = os.path.expanduser("~")
hdev = os.stat(home).st_dev if os.path.isdir(home) else None
for p in sys.argv[1:]:
    if not os.path.lexists(p):
        st = "not visible"
    elif stat.S_ISCHR(os.stat(p).st_mode) and p != "/dev/null":
        st = "hidden (empty file)"
    elif mnt.get(p) == "tmpfs" and p != "/tmp":
        st = "hidden (empty)" if os.path.isdir(p) and not os.listdir(p) else "tmpfs: writes are thrown away"
    elif p not in mnt and hdev is not None and mnt.get(home) == "tmpfs" and os.stat(p).st_dev == hdev:
        st = "empty placeholder on the hidden home"
    else:
        st = "read-write" if os.access(p, os.W_OK) else "read-only"
    print("%-44s %s" % (p, st))
"""


def test_sandbox(name, body=None, cwd=None, config_dir=None):
    """Run a short probe inside the profile's sandbox (or the unsaved settings in body) and return a readable report."""
    if body:
        p, err = validate(name, body)
        if err:
            return False, err
    else:
        p = profile(name)
    if not p["sandbox"]:
        return True, "Sandbox is OFF for %s: a worker sees everything you can. Turn it on (and Test) to see the limits." % name
    if not bwrap_path():
        return False, "bubblewrap (bwrap) is not installed on this computer"
    cdir = config_dir or next((d for d in config.claude_dirs() + [HOME + "/.claude"] if os.path.isdir(d)), None)
    cwd = cwd or next((_x(x) for x in p["folders"]["rw"] if os.path.isdir(_x(x))), "/tmp")
    probes = []
    for x in PROBES + p["folders"]["rw"] + p["folders"]["ro"] + p["folders"]["hidden"] + [cwd, cdir or ""]:
        if x and _x(x) not in probes:
            probes.append(_x(x))
    argv = wrap(name, cwd, cdir, p) + ["/bin/bash", "-c",
                                       'python3 -c "$0" "$@"; echo; for c in claude git aws node; do '
                                       'printf "%-8s " $c; v=$(command -v $c) && ($c --version 2>&1 | head -1) || echo "not on PATH"; done',
                                       _PROBE_PY] + probes
    env = dict(os.environ, CLAUDE_CONFIG_DIR=cdir or "", AGENT_PROFILE=name)
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=60, env=env)
    except subprocess.TimeoutExpired:
        return False, "the probe timed out after 60 s"
    head = "Profile %s, sandbox ON, cwd %s, Claude config %s\n\n" % (name, cwd, cdir)
    out = (r.stdout or "") + (("\n" + r.stderr.strip()) if r.stderr.strip() else "")
    return r.returncode == 0, head + out.strip()


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "test":
        ok, rep = test_sandbox(sys.argv[2] if len(sys.argv) > 2 else "teammate")
        print(rep)
    else:
        print(json.dumps(view(), indent=1))
