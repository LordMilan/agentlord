"""Connections (config/connections.json): alias, poll interval and on/off switch per connector.

Read through config.load_json("connections"), so per-host overrides in config/local/connections.json (written by
the dashboard) merge over the user's file. Tracked code only holds generic defaults.
"""
import re

import config

DEFAULTS = {
    "gchat": {"alias": "WORK", "label": "Google Chat", "workspace": "work", "poll_s": 20, "enabled": False},
    "teams": {"alias": "CLIENT", "label": "Microsoft Teams", "workspace": "client", "poll_s": 60, "enabled": False},
    "telegram": {"alias": "ME", "label": "Telegram", "workspace": "me", "poll_s": 0, "enabled": False},
}


def all():  # noqa: A001 - module-level helper, read as conns.all()
    try:
        d = (config.load_json("connections", {}) or {}).get("connections") or {}
    except Exception:
        d = {}
    out = {k: dict(v) for k, v in DEFAULTS.items()}
    for k, v in d.items():
        if isinstance(v, dict):
            out[k] = dict(out.get(k) or {}, **v)
    return out


def get(cid):
    return all().get(cid) or {"alias": str(cid).upper(), "label": str(cid), "poll_s": 60, "enabled": False}


def alias(cid):
    return str(get(cid).get("alias") or str(cid).upper())


def poll_s(cid, default=60):
    try:
        v = int(get(cid).get("poll_s") or 0)
    except (TypeError, ValueError):
        v = 0
    return v if v > 0 else default


def enabled(cid):
    return bool(get(cid).get("enabled"))


def set_local(cid, **kw):
    """Dashboard edits (alias, poll_s, enabled) go to config/local/connections.json only."""
    return config.save_local("connections", {"connections": {cid: kw}})


POLL_MIN, POLL_MAX = 5, 600


def poll(cid, default=20):
    """Poll interval in seconds, clamped to POLL_MIN..POLL_MAX (read at every bot loop: no restart needed)."""
    try:
        return max(POLL_MIN, min(POLL_MAX, int(get(cid).get("poll_s") or default)))
    except Exception:
        return default


def save(body):
    """Dashboard Settings > Connections. body: {id, alias?, poll_s?} or {id, reset: true}. Returns (ok, msg)."""
    cid = str(body.get("id") or "")
    if cid not in DEFAULTS:
        return False, "unknown connection " + cid
    if body.get("reset"):
        set_local(cid, alias=DEFAULTS[cid]["alias"], poll_s=DEFAULTS[cid]["poll_s"])
        return True, "%s back to default (%s)" % (cid, DEFAULTS[cid]["alias"])
    upd = {}
    if "alias" in body:
        a = " ".join(str(body.get("alias") or "").split()).upper()
        if not re.match(r"^[A-Z0-9][A-Z0-9 ._-]{0,15}$", a):
            return False, "alias: 1-16 letters/digits (space . _ - allowed)"
        upd["alias"] = a
    if "poll_s" in body and DEFAULTS[cid].get("poll_s"):
        try:
            p = int(body.get("poll_s"))
        except Exception:
            return False, "poll interval must be a number of seconds"
        if not POLL_MIN <= p <= POLL_MAX:
            return False, "poll interval: %d-%d seconds" % (POLL_MIN, POLL_MAX)
        upd["poll_s"] = p
    if not upd:
        return False, "nothing to change"
    set_local(cid, **upd)
    v = get(cid)
    return True, "%s: alias %s%s" % (cid, v["alias"], (", every %d s" % v["poll_s"]) if v.get("poll_s") else "")


def aliases():
    return {k: alias(k) for k in all()}
