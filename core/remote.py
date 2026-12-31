"""Remote machine where the client workspace's workers run (Settings > Connections > Remote machine).

config/local/remote.json (gitignored, per host; the dashboard writes it and mirrors a change to the other host).
Three ways to reach the machine:
  ssh        plain SSH to a hostname or IP (also a Tailscale 100.x address); user, key path, port   (default)
  ssh-alias  an existing Host entry in ~/.ssh/config (anything ssh already knows how to reach)
  aws-ssm    AWS Systems Manager: instance id (mi-... / i-...), user, key, AWS profile + region; no open port
Optional wake: an AWS WorkSpace id (+ profile, region) that is started first when it is stopped.
Only the key PATH is stored, never the key itself. claude_config_dir (optional): the Claude Code config dir to use on
that machine; empty = Claude's own default there (~/.claude).

Nothing is configured out of the box (empty host). For backwards compatibility a host set in
config/workspaces.json (workspaces.client.remote.host) is used as an ssh alias when remote.json has no host.
deploy/workspace/remote-agent.sh is the executor script on that machine; the bots run it through ssh_base().
"""
import os
import re
import subprocess

import config

DEFAULT = {"method": "ssh", "host": "", "user": "", "key": "", "port": 22, "dir": "",
           "aws_profile": "", "aws_region": "", "wake_workspace_id": "", "wake_profile": "", "wake_region": "",
           "claude_config_dir": ""}
METHODS = ("ssh", "ssh-alias", "aws-ssm")
DEFAULT_DIR = "~/agentlord-remote"
_HOST = re.compile(r"^[A-Za-z0-9._:-]{1,253}$")
_USER = re.compile(r"^[A-Za-z0-9._@\\-]{0,128}$")
_NAME = re.compile(r"^[A-Za-z0-9._-]{0,64}$")
_DIR = re.compile(r"^[A-Za-z0-9._~/-]{0,200}$")


def _workspace_remote():
    try:
        return config.workspace("client").get("remote") or {}
    except Exception:
        return {}


def load():
    """Saved settings with defaults filled in (never raises)."""
    try:
        d = config.load_json("remote", {}) or {}
    except Exception:
        d = {}
    out = dict(DEFAULT)
    out.update({k: v for k, v in d.items() if k in DEFAULT and v is not None})
    if out["method"] not in METHODS:
        out["method"] = "ssh"
    if not out["host"]:
        legacy = _workspace_remote()
        if legacy.get("host"):
            out.update(method="ssh-alias", host=str(legacy["host"]))
    if not out["dir"]:
        out["dir"] = str(_workspace_remote().get("dir") or DEFAULT_DIR)
    return out


def configured(r=None):
    return bool((r or load()).get("host"))


def agent_dir():
    """Folder on the remote machine that holds remote-agent.sh and the worker state."""
    return (load().get("dir") or DEFAULT_DIR).rstrip("/")


# Every call rides a shared, long-lived ssh master. ssh's own ControlMaster=auto silently opens a brand new
# connection whenever the master is busy, full (sshd MaxSessions, 10 channels by default) or gone; with the aws-ssm
# method that is a new SSM session each time, and a poll loop can open hundreds an hour (enough to trip a security
# alert). So callers run with ControlMaster=no + ProxyCommand=false: a call that cannot use a master fails instead of
# opening a new session. Each master is (re)started at most once per MASTER_GAP seconds. Where a master cannot run
# (some proot / container hosts), direct sessions are allowed at most once per DIRECT_GAP seconds.
# REMOTE_MUX=0 in the environment restores plain direct sessions.
MASTER_GAP, DIRECT_GAP = 60, 60
_RUN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "run")
POOL = 2   # shared masters; sshd allows 10 channels on each (MaxSessions), so a burst overflows to the 2nd
SPILL = 7  # live clients on a master before the next call goes to the other one


def _opts(r):
    """ssh -o options + target for the configured machine (no mux/timeout flags)."""
    if r["method"] == "ssh-alias":
        return [r["host"]]
    o = ["-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=30", "-p", str(int(r.get("port") or 22))]
    if r.get("key"):
        o += ["-i", os.path.expanduser(r["key"]), "-o", "IdentitiesOnly=yes"]
    if r["method"] == "aws-ssm":
        pc = "aws ssm start-session --target %h --document-name AWS-StartSSHSession --parameters portNumber=%p"
        if r.get("aws_profile"):
            pc += " --profile " + r["aws_profile"]
        if r.get("aws_region"):
            pc += " --region " + r["aws_region"]
        o += ["-o", "ProxyCommand=" + pc]
    return o + [(r["user"] + "@" if r.get("user") else "") + r["host"]]


def _paths(r):
    return ["~/.ssh/cm-agentlord-%r@%h:%p", "~/.ssh/cmb-agentlord-%r@%h:%p"][:POOL]


def _clients(path):
    """How many of our ssh clients use this master right now (from /proc; 0 where there is no /proc)."""
    n = 0
    try:
        pids = os.listdir("/proc")
    except OSError:
        return 0
    for pid in pids:
        if not pid.isdigit():
            continue
        try:
            with open("/proc/%s/cmdline" % pid, "rb") as f:
                a = f.read().split(b"\0")
        except Exception:
            continue
        if not a or os.path.basename(a[0].decode(errors="ignore")) != "ssh" or b"-M" in a or b"-O" in a:
            continue
        cp = [x for x in a if x.startswith(b"ControlPath=")]
        if cp and cp[0][12:].decode(errors="ignore") == path:
            n += 1
    return n


def master_up(r=None, path=None):
    r = r or load()
    path = path or _paths(r)[0]
    try:
        return subprocess.run(["ssh", "-O", "check", "-o", "ControlPath=" + path] + _opts(r),
                              capture_output=True, timeout=10).returncode == 0
    except Exception:
        return False


def _stamp(name, gap):
    """True (and stamp it) when the last `name` event is older than gap seconds. Shared by all processes."""
    import fcntl
    import time
    os.makedirs(_RUN, exist_ok=True)
    f = os.path.join(_RUN, "remote-" + name + ".ts")
    with open(f + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            last = float(open(f).read().strip() or 0)
        except Exception:
            last = 0
        if time.time() - last < gap:
            return False
        with open(f, "w") as out:
            out.write("%f" % time.time())
        return True


def _turn():
    """Shared call counter (file + lock), so parallel callers alternate between the masters."""
    import fcntl
    os.makedirs(_RUN, exist_ok=True)
    f = os.path.join(_RUN, "remote-turn")
    with open(f + ".lock", "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            n = int(open(f).read().strip() or 0) + 1
        except Exception:
            n = 1
        with open(f, "w") as out:
            out.write(str(n % 1000000))
        return n


def ensure_master(r=None, wait=40, path=None):
    """Start this shared master when it is not running (max once per MASTER_GAP s each). Returns master_up()."""
    import time
    r = r or load()
    path = path or _paths(r)[0]
    if master_up(r, path):
        return True
    nomux = os.path.join(_RUN, "remote-nomux")
    try:
        if time.time() - os.path.getmtime(nomux) < 3600:
            return False  # masters don't work on this host: don't keep opening sessions for them
    except OSError:
        pass
    proc = None
    if _stamp("master%d" % _paths(r).index(path), MASTER_GAP):
        try:  # no -f: we keep the pid, so a master that never answers can be killed (no stray sessions)
            proc = subprocess.Popen(["ssh", "-M", "-N", "-o", "BatchMode=yes", "-o", "ConnectTimeout=30",
                                     "-o", "ControlMaster=yes", "-o", "ControlPath=" + path, "-o", "ControlPersist=no",
                                     "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=4"] + _opts(r),
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    start_new_session=True)
        except Exception:
            return False
    t = time.time() + (max(wait, 45) if proc else wait)
    while time.time() < t:  # another caller (or we) is starting it: wait for it instead of opening our own
        if master_up(r, path):
            return True
        if proc and proc.poll() is not None:
            break  # our master exited (unreachable, or not logged in): it left nothing open
        time.sleep(1)
    if proc and proc.poll() is None:
        proc.kill()  # connected but its socket never answered: masters don't work on this host
        with open(nomux, "w") as out:
            out.write("1")
    return False


def ssh_base(timeout=60, r=None):
    """ssh argv up to and including the target; append the remote command.

    Uses a shared master only. Without one, a direct session is allowed at most once per DIRECT_GAP s
    (other calls get an argv that fails at once with 'no shared connection')."""
    r = r or load()
    base = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=%d" % timeout]
    if os.environ.get("REMOTE_MUX") == "0":
        return base + ["-o", "ControlMaster=no", "-o", "ControlPath=none"] + _opts(r)
    paths = _paths(r)
    pick = paths[0]
    if len(paths) > 1 and (_clients(paths[0]) >= SPILL or _turn() % 2):
        pick = paths[1]  # every other call (and every call while #1 is busy) goes to #2: 20 channels, no race
    if ensure_master(r, wait=min(40, max(5, timeout)), path=pick) or (
            pick != paths[0] and master_up(r, paths[0]) and (pick := paths[0])):
        # ProxyCommand=false: if the master refuses the channel, fail instead of opening a new session
        return base + ["-o", "ControlMaster=no", "-o", "ControlPath=" + pick, "-o", "ProxyCommand=false"] + _opts(r)
    if _stamp("direct", DIRECT_GAP):
        return base + ["-o", "ControlMaster=no", "-o", "ControlPath=none"] + _opts(r)
    return ["sh", "-c", "cat >/dev/null 2>&1; echo 'remote: no shared connection to the remote machine yet "
            "(new sessions are rate-limited); try again in a minute' >&2; exit 255"]


def wake_args():
    """(workspace_id, ["--profile", p, "--region", r]) or (None, None) when no wake is configured."""
    r = load()
    if not r.get("wake_workspace_id"):
        return None, None
    a = []
    if r.get("wake_profile"):
        a += ["--profile", r["wake_profile"]]
    if r.get("wake_region"):
        a += ["--region", r["wake_region"]]
    return r["wake_workspace_id"], a


def save(body):
    """Validate and store. Returns (ok, msg)."""
    if body.get("reset"):
        config.save_local("remote", {k: ("ssh" if k == "method" else 22 if k == "port" else "") for k in DEFAULT})
        return True, "remote machine cleared (not configured)"
    r = load()
    for k in DEFAULT:
        if k in body:
            r[k] = body[k] if k == "port" else " ".join(str(body.get(k) or "").split())
    if r["method"] not in METHODS:
        return False, "unknown method"
    if not r["host"] or not _HOST.match(r["host"]):
        return False, "host: a hostname, IP, instance id or ssh alias"
    if not _USER.match(r.get("user") or ""):
        return False, "user: letters, digits, . _ @ - only"
    if not _DIR.match(r.get("dir") or ""):
        return False, "folder: letters, digits, . _ ~ / - only"
    if not _DIR.match(r.get("claude_config_dir") or ""):
        return False, "Claude config folder: letters, digits, . _ ~ / - only"
    try:
        r["port"] = int(r.get("port") or 22)
        assert 1 <= r["port"] <= 65535
    except Exception:
        return False, "port: 1-65535"
    for k in ("aws_profile", "aws_region", "wake_workspace_id", "wake_profile", "wake_region"):
        if not _NAME.match(r.get(k) or ""):
            return False, k.replace("_", " ") + ": letters, digits, . _ - only"
    if r["method"] != "ssh-alias":
        if not r.get("key"):
            return False, "key file path is needed (or use an ssh alias)"
        kp = os.path.expanduser(r["key"])
        if not os.path.isfile(kp):
            return False, "key file not found on this computer: " + r["key"]
        if os.stat(kp).st_mode & 0o077:
            return False, "key file must be private: chmod 600 " + r["key"]
        if not r.get("user"):
            return False, "user is needed"
    if r["method"] == "aws-ssm" and not re.match(r"^(mi|i)-[0-9a-f]{8,17}$", r["host"]):
        return False, "AWS SSM host must be an instance id (mi-... or i-...)"
    config.save_local("remote", r)
    return True, "remote machine saved (%s %s)" % (r["method"], r["host"])


def test(body=None):
    """One ssh round trip with the saved (or given, unsaved) settings: reachable? claude + tmux there?"""
    r = load()
    if body:
        r.update({k: v for k, v in body.items() if k in DEFAULT})
    if not r.get("host"):
        return False, "no remote machine set up yet"
    # a direct session on purpose: it checks settings that may not be saved yet (one call, by hand)
    cmd = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=25"] + _opts(r) + ["PATH=$HOME/.local/bin:$HOME/.npm-global/bin:$HOME/.claude/local:/usr/local/bin:$PATH; "
                              "echo AGENT_OK; uname -s; command -v claude >/dev/null && echo HAS_CLAUDE; "
                              "command -v tmux >/dev/null && echo HAS_TMUX; "
                              + _login_probe(r.get("claude_config_dir") or "")]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return False, "no answer in 60 s (machine asleep or stopped? network/Tailscale up?)"
    out = (p.stdout or "") + (p.stderr or "")
    if "AGENT_OK" not in out:
        tail = " ".join(out.strip().splitlines()[-2:])[:200]
        return False, "could not connect: " + (tail or "ssh exit %d" % p.returncode)
    miss = [x for x, t in (("claude", "HAS_CLAUDE"), ("tmux", "HAS_TMUX")) if t not in out]
    osn = (out.split("AGENT_OK", 1)[1].strip().splitlines() or ["?"])[0]
    login = "" if "HAS_CLAUDE" not in out else ("; Claude is logged in there" if "CLAUDE_LOGIN_OK" in out else
                                                 "; Claude is NOT logged in there: ssh in, run `claude` and /login")
    return True, "connected (%s)" % osn + ("; missing on the machine: " + ", ".join(miss) if miss else "; claude and tmux found") + login


def _login_probe(cc):
    """Shell snippet printing CLAUDE_LOGIN_OK when Claude on that machine is logged in (no tokens spent)."""
    pre = ("CLAUDE_CONFIG_DIR=%s " % cc) if cc else "env -u CLAUDE_CONFIG_DIR "
    return ('[ -n "${CLAUDE_CODE_OAUTH_TOKEN:-}${ANTHROPIC_API_KEY:-}" ] && echo CLAUDE_LOGIN_OK || '
            '{ %sclaude auth status --json 2>/dev/null </dev/null | grep -q \'"loggedIn": *true\' && echo CLAUDE_LOGIN_OK; }; true' % pre)


def worker_env(local):
    """Env prefix (shell words) for deploy/workspace/remote-agent.sh and teams-tx.py: which Claude config dir the
    Teams workers use. Local executor: the first configured dir (config/owner.json claude_config_dirs, else this
    process's CLAUDE_CONFIG_DIR, else Claude's own default); remote: remote.json claude_config_dir (empty = that
    machine's default)."""
    import shlex
    if local:
        import claude_login
        d = config.claude_dir("1")
        return "" if claude_login.is_default(d) else "AGENT_CLAUDE_CONFIG=%s " % shlex.quote(os.path.expanduser(d))
    cc = load().get("claude_config_dir") or ""
    return ("AGENT_CLAUDE_CONFIG=%s " % cc) if cc else ""
