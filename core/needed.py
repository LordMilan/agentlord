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
CLI: python3 core/needed.py [list | off <id>... | on <id>...]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import config  # noqa: E402

NAME = "needed"

CONNECTORS = {
    "gchat": "Google Chat",
    "teams": "Microsoft Teams",
    "telegram": "Telegram",
    "remote": "Remote machine",
    "phone": "Phone (backup host)",
}

# canonical bot id -> (label, laptop systemd unit, lease/phone service name)
BOTS = {
    "chat-orders": ("Team Requests", "bot-chat-orders", "chat-orders"),
    "gchat-bridge": ("Notes -> Claude", "bot-gchat", "gchat-bridge"),
    "alert-watcher": ("Alarm Triage", "bot-alert", "alert-watcher"),
    "teams-mediator": ("Teams Requests", "bot-teams-requests", "teams-requests"),
    "teams-keeper": ("Teams Login Keeper", "bot-teams", "teams-keeper"),
    "telegram": ("Telegram Remote", "bot-telegram", "telegram-bridge"),
    "scheduler": ("Scheduler", "bot-scheduler", "scheduler"),
    "claude-cred-push": ("Login Sync (push)", "claude-cred-push", None),
    "cred-sync": ("Login Sync", None, None),
}

# bots that only make sense with their connector
CONNECTOR_BOTS = {
    "gchat": ["chat-orders", "gchat-bridge", "alert-watcher"],
    "teams": ["teams-mediator", "teams-keeper"],
    "telegram": ["telegram"],
    "phone": ["claude-cred-push", "cred-sync"],
    "remote": [],
}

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
    """Every id marked Not needed (connectors and bots), canonical ids."""
    return {k for k, v in _raw().items() if v}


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
    ids = [k] + (bots_of(k) if k in CONNECTORS else [])
    config.save_local(NAME, {"not_needed": {i: (not needed) for i in ids}})
    lab = CONNECTORS.get(k) or BOTS[k][0]
    return True, "%s: %s" % (lab, "enabled" if needed else "marked Not needed"), ids


def conn_of(bot):
    """The connector a bot exists for (None for core bots like the scheduler)."""
    k = canon(bot)
    for c, bs in CONNECTOR_BOTS.items():
        if k in bs:
            return c
    return None


def quiet(name, conn_status=None, installed=True):
    """Why a stopped bot is NOT a problem, or None: "not_needed" (marked by the person), "not_set_up" (its connector
    was never set up: no login / token on this computer), "not_installed" (no service unit here)."""
    if off(name):
        return "not_needed"
    c = conn_of(name)
    if c and (conn_status or {}).get(c) in ("not_set_up", "not_needed"):
        return (conn_status or {}).get(c)
    if not installed:
        return "not_installed"
    return None


def summary():
    """For /api/status and the dashboard: {"connectors": [...], "bots": [...]} of the ids marked Not needed."""
    s = off_set()
    return {"connectors": sorted(k for k in s if k in CONNECTORS), "bots": sorted(k for k in s if k in BOTS)}


def main(argv):
    if not argv or argv[0] == "list":
        s = off_set()
        for k, lab in CONNECTORS.items():
            print("connector %-10s %-22s %s" % (k, lab, "NOT NEEDED" if k in s else "needed"))
        for k, b in BOTS.items():
            print("bot       %-16s %-22s %s" % (k, b[0], "NOT NEEDED" if k in s else "needed"))
        return 0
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
