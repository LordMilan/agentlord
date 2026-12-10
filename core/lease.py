"""Which host (laptop or phone) runs the chat bots right now. Imported by every service.

The lease is ONE message in the owner's notes Chat space (gchat.SPACE), edited every 60 s by the active host's
`bot-host.py daemon`:  "🤖 ACTIVE=<host> ts=<utc> seq=<n>". Its name lives in bot-host.json (same on
both hosts). The daemon caches what it read/wrote in bot-host-cache.json; services only read that
cache (no Chat call per loop):

    gate = lease.Gate("chat-orders")
    while True:
        if gate.wait():          # blocks while this host is standby; True when it (re)became active
            state = reload()     # the old host's cursors were copied here at handoff
        ...poll and act...

A host counts as active only while its last confirmed heartbeat is younger than failover_s - 60,
so it idles by itself before the other host may take over (no split brain if its daemon dies).
Owner decisions 2026-12-02: laptop primary, phone fallback after 10 min, no automatic failback.
"""
import fcntl
import json
import os
import socket
import time
from contextlib import contextmanager

import config  # noqa: E402  config/bot-host.json + config/local/bot-host.json (reorg 2026-12-07)
from paths import ROOT as DIR  # noqa: E402  runtime files stay at the repo root
CONF = config.path("bot-host")
CACHE = os.path.join(DIR, "bot-host-cache.json")
LOCK = os.path.join(DIR, "bot-host.lock")
RUN = os.path.join(DIR, "run")  # <service>.state = "active|idle <epoch>", read by release()


def _host():
    h = os.environ.get("BOT_HOST")
    if h in ("laptop", "phone"):
        return h
    return "phone" if os.path.isdir("/data/data/com.termux") else "laptop"


HOST = _host()
OTHER = "phone" if HOST == "laptop" else "laptop"


def _owner_user():
    """The owner's Google Chat user id ("users/<id>"): config/people.json "owner": {"user": ...}; "" when unset."""
    try:
        import config
        return str(((config.load_json("people", {}) or {}).get("owner") or {}).get("user") or "")
    except Exception:
        return ""


OWNER = _owner_user()
MARK = "🤖"


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def conf():
    c = {"failover_s": 600, "heartbeat_s": 60, "pins": {}}
    c.update(config.load_json("bot-host", {}))
    return c


PEER_DEFAULT = {"ssh": None, "ssh_cmd": None, "dir": "~/agentlord", "run_dir": None, "wrap": ""}


def peer(host):
    """How to reach the other host (config/bot-host.json "peers": {"laptop"|"phone": {...}}):
      ssh      ~/.ssh/config alias or user@host (default: the host name, e.g. an alias "phone" / "laptop")
      ssh_cmd  full argv prefix instead of plain ssh (e.g. a wrapper script for a paced link)
      dir      the repo dir as the ssh shell sees it (default ~/agentlord)
      run_dir  the repo dir inside `wrap` (default = dir)
      wrap     a command prefix to enter the environment that runs the bots there (e.g. a proot login ending in env)
    Returns that dict with "argv" = the ssh argv prefix."""
    p = dict(PEER_DEFAULT)
    p.update(((conf().get("peers") or {}).get(host)) or {})
    if p.get("ssh_cmd"):
        argv = list(p["ssh_cmd"])
    else:
        argv = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", p.get("ssh") or host]
    p["argv"] = argv
    p["dir"] = str(p.get("dir") or "~/agentlord").rstrip("/")
    p["run_dir"] = str(p.get("run_dir") or p["dir"]).rstrip("/")
    return p


def has_peer(host):
    """True when config/bot-host.json "peers" has an entry for `host` that is not switched off ("enabled": false).
    A single-machine setup has no peer: the dashboard then never tries to reach one."""
    p = (conf().get("peers") or {}).get(host)
    return isinstance(p, dict) and p.get("enabled", True) is not False


def peer_run(host, cmd):
    """The shell command string that runs `cmd` (e.g. 'python3 {root}/bot-host.py ...') on the other host with
    BOT_HOST set; {root} is the repo dir there."""
    p = peer(host)
    inner = "BOT_HOST=%s %s" % (host, cmd.replace("{root}", p["run_dir"]))
    return (p["wrap"].strip() + " " + inner) if p.get("wrap") else inner


def cache():
    return load(CACHE, {})


@contextmanager
def locked():
    """Serialises lease read-modify-write between the daemon and the CLI on this host."""
    with open(LOCK, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def not_needed(service):
    """The person marked this service (or its connector) Not needed (core/needed.py): it stays idle everywhere."""
    try:
        import needed
        return bool(service) and needed.off(service)
    except Exception:
        return False


def single(c=None):
    """One computer and no phone: no lease message in config/bot-host.json and no enabled peer. Then there is
    nobody to hand over to, so every bot simply runs here (no `bot-host init`, no heartbeat in a Chat space)."""
    c = c or conf()
    peers = c.get("peers") or {}
    return not c.get("message") and not any(isinstance(p, dict) and p.get("enabled", True) is not False
                                            for p in peers.values())


def is_active(service=None):
    if not_needed(service):
        return False
    c = conf()
    pin = (c.get("pins") or {}).get(service or "")
    if pin:  # e.g. {"teams-requests": "phone"}: that service always runs there, whatever the lease says
        return pin == HOST
    if single(c):
        return True
    k = cache()
    if k.get("active") != HOST:
        return False
    # Our own heartbeat must be recent: the other host may take over failover_s after it, so we stop
    # a minute before that even if our daemon died or Chat is unreachable.
    return time.time() - k.get("confirmed", 0) < c["failover_s"] - 60


def mark(service, what):
    os.makedirs(RUN, exist_ok=True)
    try:
        with open(os.path.join(RUN, service + ".state"), "w") as f:
            f.write(f"{what} {int(time.time())} {os.getpid()}\n")
    except OSError:
        pass


class Gate:
    def __init__(self, service, idle_sleep=15):
        self.service, self.idle_sleep, self.was = service, idle_sleep, None
        self.last_mark = 0

    def wait(self):
        """Block while this host is not active for the service. True when it just became active."""
        while not is_active(self.service):
            if self.was is not False:
                print(time.strftime("%Y-%m-%d %H:%M:%S"), f"[lease] {self.service}: standby on {HOST}", flush=True)
                self.was = False
            mark(self.service, "off" if not_needed(self.service) else "idle")
            time.sleep(self.idle_sleep)
        became = self.was is not True
        if became:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), f"[lease] {self.service}: ACTIVE on {HOST}", flush=True)
        self.was = True
        if became or time.time() - self.last_mark > 30:
            mark(self.service, "active")
            self.last_mark = time.time()
        return became


# ---------- duplicate guard (Chat) ----------

def _bot_or_ack(m):
    t = (m.get("text") or "").strip()
    return (t.startswith(MARK) or t.startswith("Checking, I'll update you here shortly.")
            or t.lower().startswith("on it"))


def handled_after(space, m, owner_any=True, ignore=None):
    """True if message m already got an answer: in its thread (or, in a DM, anywhere in the space)
    a later message is a bot reply (🤖), a "Checking..."/"On it" ack, or (owner_any) any owner message.
    The other host may have acted on it before a handoff; never act twice. Errors -> False.
    ignore(x) -> True skips a later message x that is another bot's reply in a shared space (two bots that both
    answer "🤖 [phone]" in the same space must not count each other's replies)."""
    import gchat
    try:
        thread = (m.get("thread") or {}).get("name")
        params = {"filter": f'createTime > "{m["createTime"]}"', "orderBy": "createTime asc", "pageSize": 100}
        res = gchat.api("GET", f"{space}/messages", params=params)
        for x in res.get("messages", []):
            if thread and (x.get("thread") or {}).get("name") != thread and not space_is_dm(space, res):
                continue
            if ignore and ignore(x):
                continue
            if OWNER and x.get("sender", {}).get("name") == OWNER and (owner_any or _bot_or_ack(x)):
                return True
        return False
    except Exception as e:
        print("[lease] duplicate check failed (acting anyway):", e, flush=True)
        return False


def space_is_dm(space, _res=None, _cache={}):
    if space not in _cache:
        try:
            import gchat
            _cache[space] = gchat.api("GET", space).get("spaceType") == "DIRECT_MESSAGE"
        except Exception:
            _cache[space] = False
    return _cache[space]


def hostname():
    return socket.gethostname()
