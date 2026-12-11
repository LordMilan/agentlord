"""Connectors and bots the person does not want ("Not needed").

A fresh install rarely uses everything: someone may skip Telegram, the phone peer or the remote machine. Those parts
must not look broken. Marking one "Not needed":
  - the dashboard shows a grey "Not needed" chip with an Enable button, never red/amber, and leaves it out of every
    count (Needs attention, verdict pill, radar, bots summary, push reds);
  - its bots stay idle at their lease gate (core/lease.py is_active() says no), the laptop dashboard disables their
    systemd --user unit and the phone watchdog keeps their .off flag, so nothing restarts them.

Marking a connector marks the bots that only exist for it (CONNECTOR_BOTS) as well; Enable undoes both.

Stored per host in config/local/needed.json (gitignored): {"not_needed": {"telegram": true, "bot-telegram": ...}}.
Keys are connector ids (gchat, teams, telegram, remote, phone) and canonical bot ids (the dashboard's BOT_NAMES keys).
Optional bots (OPTIONAL below) are off on a first setup until set up: "optional_on" in the same file.
CLI: python3 core/needed.py [list | off <id>... | on <id>... | optional-on <id> | optional-off <id>]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import config  # noqa: E402

NAME = "needed"

CONNECTORS = {
    "gchat": "Google Chat",
    "teams": "Teams",
    "telegram": "Telegram",
    "remote": "Remote machine",
    "phone": "Phone (backup host)",
}

# canonical bot id -> (label, laptop systemd unit, lease/phone service name)
BOTS = {
    "chat-orders": ("Task Runner", "bot-chat-orders", "chat-orders"),
    "gchat-bridge": ("Notes -> Claude", "bot-gchat", "gchat-bridge"),
    "alert-watcher": ("Alarm Triage", "bot-alert", "alert-watcher"),
    "teams-mediator": ("Teams Requests", "bot-teams-requests", "teams-requests"),
    "teams-keeper": ("Teams Login Keeper", "bot-teams", "teams-keeper"),
    "telegram": ("Telegram Remote", "bot-telegram", "telegram-bridge"),
    "scheduler": ("Scheduler", "bot-scheduler", "scheduler"),
    "claude-cred-push": ("Login Sync (push)", "claude-cred-push", None),
    "cred-sync": ("Login Sync", None, None),
    "bot-host": ("Host Lease", "bot-host", None),
    "order-sync": ("Order sync", None, None),
    "push": ("Push sender", None, None),
}

# OPTIONAL bots: not part of the core path, so a first setup never installs or starts them. Until the person sets one
# up (Settings > Bots > "Set up with Claude", which ends with `python3 core/needed.py optional-on <id>`) it shows a grey
# "Optional · off" chip, is never red and never counted. The two-computer ones count as set up as soon as a phone peer
# is configured (config/bot-host.json peers.phone) and the phone is not Not needed; Push as soon as VAPID keys exist.
# id -> {"purpose": one line for the card, "prompt": what the "Set up with Claude" chat is told}
_ASK = ("Interview me first with the AskUserQuestion tool (arrow-key options, a short description each): do I want it, "
        "and the details it needs. If I say no, run `python3 core/needed.py off {id}` and stop. Otherwise do the setup "
        "yourself, one step at a time, explaining each in one sentence; ask once before sudo or before creating a "
        "systemd unit. Never print tokens or keys. At the end run `python3 core/needed.py optional-on {id}`, start it, "
        "show me it runs (its log or status), and tell me where it shows in the dashboard.")
OPTIONAL = {
    "alert-watcher": {
        "purpose": "Triages alarm cards posted in a Google Chat space and posts a short verdict.",
        "script": "bots/alert_watcher.py",  # not shipped: the card says "Claude writes it for you" until it exists
        "prompt": "Set up Alarm Triage (bot id alert-watcher) for AgentLord on this computer. What it is for: it reads "
                  "alarm cards (e.g. CloudWatch / monitoring alerts) posted into a Google Chat space, has Claude look "
                  "into each one, and replies in the alarm thread with a short verdict (urgent or not, and why). What "
                  "it needs: Google Chat already connected (Settings > Connections), the alarm space id, and read "
                  "access for Claude to whatever the alarms are about (e.g. a cloud CLI login). AgentLord ships no "
                  "alert-watcher script yet: if bots/alert_watcher.py is missing, tell me and offer to write it "
                  "(poll the space with core/gchat.py, lease-gated like bots/chat_orders.py, a systemd unit "
                  "deploy/laptop/systemd/bot-alert.service and a line in scripts/agentlord.sh wanted(), plus a unit "
                  "test in core/tests). " + _ASK},
    "push": {
        "purpose": "Browser / phone-app notifications when something needs you.",
        "prompt": "Set up Push notifications (bot id push) for AgentLord. What it is for: the dashboard sends one Web "
                  "Push to my browsers / installed app when a worker waits for me (batched, quiet hours). What it "
                  "needs: python cryptography (`pip install --user cryptography`), VAPID keys generated with "
                  "`python3 core/webpush.py genkeys` into config/env.secret (never print them), then I open the dashboard "
                  "app, Settings > Notifications > Allow and press Send test. " + _ASK},
    "bot-host": {
        "purpose": "Only with a second computer (the phone module): decides which one runs the bots.",
        "prompt": "Set up Host Lease (bot id bot-host) for AgentLord. What it is for: with TWO computers (this one + "
                  "the optional phone module) it decides which one runs the bots, with a heartbeat and failover. On "
                  "one computer it is not needed at all. What it needs: the second computer set up per the phone "
                  "guide, `peers.phone` in config/bot-host.json (ssh alias + repo dir there), the unit "
                  "deploy/laptop/systemd/bot-host.service, and `python3 core/bot_host.py init`. " + _ASK},
    "order-sync": {
        "purpose": "Only with a second computer: copies orders and transcripts between the two.",
        "prompt": "Set up Order sync (bot id order-sync) for AgentLord. What it is for: with two computers it copies "
                  "ended orders, task files and worker transcripts to the other one so chats open there too. It runs "
                  "inside Host Lease, so Host Lease must be set up first (offer that). What it needs: config/bot-host.json "
                  "`sync.enabled: true` and a working `peers.phone`; check with `python3 core/bot_host.py status`. "
                  + _ASK},
    "cred-sync": {
        "purpose": "Only with a second computer: keeps the Claude logins the same on both.",
        "prompt": "Set up Login Sync (bot id cred-sync) for AgentLord. What it is for: with two computers it keeps the "
                  "Claude logins the same on both (the newer token wins). What it needs: a working ssh link to the "
                  "other computer (config/bot-host.json peers.phone) and the same Claude config folders on both "
                  "(config/owner.json claude_config_dirs). " + _ASK},
    "claude-cred-push": {
        "purpose": "Only with a second computer: pushes fresh Claude logins to it.",
        "prompt": "Set up Login Sync, push side (bot id claude-cred-push) for AgentLord. What it is for: pushes fresh "
                  "Claude logins from this computer to the second one when that one cannot pull them. What it needs: "
                  "Login Sync (cred-sync) and a working peers.phone in config/bot-host.json; a systemd --user unit "
                  "claude-cred-push. " + _ASK},
}
for _k, _v in OPTIONAL.items():
    _v["prompt"] = _v["prompt"].replace("{id}", _k)
TWO_HOST = ("bot-host", "order-sync", "cred-sync", "claude-cred-push")

# bots that only make sense with their connector. chat-orders is NOT one of them: it is the dashboard's task runner
# (New task / Continue) on every install and only also watches Google Chat when that is set up (2026-12-11, a
# Teams-only install: `needed off gchat` idled it, and every dashboard task timed out on "Starting worker").
CONNECTOR_BOTS = {
    "gchat": ["gchat-bridge", "alert-watcher"],
    "teams": ["teams-mediator", "teams-keeper"],
    "telegram": ["telegram"],
    "phone": ["claude-cred-push", "cred-sync"],
    "remote": [],
}

# bots every install needs: never Not needed (an old needed.json entry for one is ignored, `off` is refused)
CORE_BOTS = ("chat-orders",)

# every other name a bot is known by (unit, phone service, lease gate, log stem) -> canonical id
ALIASES = {}
for _k, (_l, _unit, _svc) in BOTS.items():
    ALIASES[_k] = _k
    if _unit:
        ALIASES[_unit] = _k
    if _svc:
        ALIASES[_svc] = _k
ALIASES.update({"teams-requests": "teams-mediator", "bridge": "telegram", "telegram-bridge": "telegram",
                "bot-telegram": "telegram"})


def canon(name):
    """Canonical id of a connector or bot (unit / service / gate names accepted); None when unknown."""
    n = str(name or "").strip()
    for suf in (".service", ".py", ".log", ".off"):
        if n.endswith(suf):
            n = n[: -len(suf)]
    n = n.replace("_", "-")
    if n in CONNECTORS:
        return n
    if n.startswith("claude-cred-sync"):
        return "cred-sync"
    return ALIASES.get(n)


def _raw():
    try:
        d = (config.load_json(NAME, {}) or {}).get("not_needed") or {}
    except Exception:
        d = {}
    return {k: bool(v) for k, v in d.items() if isinstance(k, str)}


def off_set():
    """Every id marked Not needed (connectors and bots), canonical ids. CORE_BOTS never (an install from before
    2026-12-11 may still carry "chat-orders": true from `needed off gchat`)."""
    return {k for k, v in _raw().items() if v and k not in CORE_BOTS}


def off(name):
    """True when this connector / bot (any of its names) is marked Not needed."""
    k = canon(name)
    return bool(k) and k in off_set()


def bots_of(conn):
    return list(CONNECTOR_BOTS.get(conn) or [])


def unit_of(bot):
    b = BOTS.get(canon(bot) or "")
    return b[1] if b else None


def set_needed(name, needed):
    """Mark one connector or bot Needed/Not needed (a connector also its own bots). Returns (ok, msg, changed ids)."""
    k = canon(name)
    if not k:
        return False, "unknown connector or bot: %s" % name, []
    if not needed and k in CORE_BOTS:
        return False, "%s is the dashboard's task runner (New task / Continue): every install needs it" % BOTS[k][0], []
    ids = [k] + (bots_of(k) if k in CONNECTORS else [])
    note = ""
    if needed and "teams-keeper" in ids and k != "teams-keeper" and keeper_elsewhere():
        # 2026-12-11: Enable on the Teams card must not bring back a SECOND keeper on a shared Teams session (two
        # keepers log each other out); only an explicit "Enable" on the keeper itself turns it on
        ids.remove("teams-keeper")
        note = " (Teams Login Keeper stays off: another AgentLord keeps this Teams login alive)"
    config.save_local(NAME, {"not_needed": {i: (not needed) for i in ids}})
    lab = CONNECTORS.get(k) or BOTS[k][0]
    return True, "%s: %s%s" % (lab, "enabled" if needed else "marked Not needed", note), ids


def keeper_elsewhere():
    """True when another install's Teams Login Keeper shares this Teams session (other_teams_keepers)."""
    try:
        return bool(other_teams_keepers())
    except Exception:
        return False


def conn_of(bot):
    """The connector a bot exists for (None for core bots like the scheduler)."""
    k = canon(bot)
    for c, bs in CONNECTOR_BOTS.items():
        if k in bs:
            return c
    return None


def _optional_on():
    try:
        d = (config.load_json(NAME, {}) or {}).get("optional_on") or {}
    except Exception:
        d = {}
    return {k for k, v in d.items() if v}


def _auto_on(k):
    """An optional bot counts as set up without the switch: the two-computer ones once a phone peer is configured
    (and not Not needed), Push once VAPID keys exist."""
    try:
        if k in TWO_HOST:
            import lease
            return lease.has_peer("phone") and "phone" not in off_set()
        if k == "push":
            return bool(config.get("VAPID_PUBLIC_KEY"))
    except Exception:
        return False
    return False


def unbuilt(root=None):
    """OPTIONAL bots whose script is not in this folder yet (Set up with Claude writes it). 2026-12-11: the fresh
    install offered Alarm Triage as if it could simply be switched on."""
    root = root or os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    return sorted(k for k, v in OPTIONAL.items() if v.get("script") and not os.path.exists(os.path.join(root, v["script"])))


def optional_off(name):
    """True for an OPTIONAL bot nobody has set up yet (grey "Optional · off", never started, never counted)."""
    k = canon(name)
    return bool(k) and k in OPTIONAL and k not in _optional_on() and not _auto_on(k)


def set_optional(name, on):
    k = canon(name)
    if k not in OPTIONAL:
        return False, "not an optional bot: %s" % name
    config.save_local(NAME, {"optional_on": {k: bool(on)}})
    if on:
        config.save_local(NAME, {"not_needed": {k: False}})
    return True, "%s: %s" % (BOTS[k][0], "set up (on)" if on else "back to optional (off)")


def quiet(name, conn_status=None, installed=True):
    """Why a stopped bot is NOT a problem, or None: "not_needed" (marked by the person), "not_set_up" (its connector
    was never set up: no login / token on this computer), "not_installed" (no service unit here)."""
    if off(name):
        return "not_needed"
    if optional_off(name):
        return "optional"
    c = conn_of(name)
    if c and (conn_status or {}).get(c) in ("not_set_up", "not_needed"):
        return (conn_status or {}).get(c)
    if not installed:
        return "not_installed"
    return None


def other_teams_keepers(root=None, ps_out=None, home_of=None):
    """Teams Login Keepers of OTHER AgentLord installs on this computer that share this user's Teams session
    (~/.teams-mcp-server, the same file, a symlink to it counts): [(pid, where)]. Two keepers refreshing one session
    log each other out (rotating refresh tokens), so a second one must stay off (`needed.py off teams-keeper`).
    Linux reads each process's folder and HOME from /proc; elsewhere every other keeper counts. 2026-12-11."""
    import subprocess
    root = os.path.realpath(root or os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
    if ps_out is None:
        try:
            ps_out = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True, timeout=10).stdout
        except Exception:
            return []
    mine = os.path.realpath(os.path.expanduser("~/.teams-mcp-server"))

    def _home(pid):
        try:
            with open("/proc/%d/environ" % pid, "rb") as f:
                for e in f.read().split(b"\0"):
                    if e.startswith(b"HOME="):
                        return e[5:].decode("utf-8", "replace")
        except Exception:
            return None
    home_of = home_of or _home
    out = []
    for line in ps_out.splitlines():
        pid, _, args = line.strip().partition(" ")
        if "teams_keeper.py" not in args or not pid.isdigit() or int(pid) == os.getpid():
            continue
        pid = int(pid)
        script = next((a for a in args.split() if a.endswith("teams_keeper.py")), "")
        try:
            where = os.path.realpath(os.readlink("/proc/%d/cwd" % pid))
        except Exception:
            where = ""
        full = os.path.realpath(os.path.join(where, script)) if where and not os.path.isabs(script) else \
            os.path.realpath(script) if script else ""
        if full.startswith(root + os.sep):
            continue  # this install's own keeper
        h = home_of(pid)
        if h and os.path.realpath(os.path.join(h, ".teams-mcp-server")) != mine:
            continue  # another user / sandbox with its own session
        out.append((pid, os.path.dirname(os.path.dirname(full)) if full else where or "?"))
    return out


def summary():
    """For /api/status and the dashboard: {"connectors": [...], "bots": [...]} of the ids marked Not needed."""
    s = off_set()
    return {"connectors": sorted(k for k in s if k in CONNECTORS), "bots": sorted(k for k in s if k in BOTS),
            "optional_off": sorted(k for k in OPTIONAL if optional_off(k)), "unbuilt": unbuilt()}


def main(argv):
    if not argv or argv[0] == "list":
        s = off_set()
        for k, lab in CONNECTORS.items():
            print("connector %-10s %-22s %s" % (k, lab, "NOT NEEDED" if k in s else "needed"))
        for k, b in BOTS.items():
            print("bot       %-16s %-22s %s" % (k, b[0], "NOT NEEDED" if k in s else "optional, off" if optional_off(k)
                                                    else "needed"))
        return 0
    if argv[0] in ("optional-on", "optional-off") and len(argv) > 1:
        ok, msg = set_optional(argv[1], argv[0] == "optional-on")
        print(msg)
        return 0 if ok else 1
    if argv[0] in ("off", "on") and len(argv) > 1:
        rc = 0
        for n in argv[1:]:
            ok, msg, _ = set_needed(n, argv[0] == "on")
            print(msg)
            rc |= 0 if ok else 1
        return rc
    print(__doc__.strip().splitlines()[-1])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
