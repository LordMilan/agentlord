"""Who may reach a worker (the allowlist), and each allowed person's level + extra rules.

THE GUARANTEE: a message only starts or reaches a Claude worker when its sender is the owner or a person the owner
added. Everything else is ignored, logged to run/access.log, and gets no reply.

Who counts as added, per connector:
  Google Chat      a person in config/people.json "people" (matched by their Chat user id "users/<id>")
  Microsoft Teams  a person in config/workspaces.json workspaces.<teams workspace>.people (matched by MRI or email,
                   core/teams_id.py; the exact display name only as a last resort); 1:1 chats are only opened with
                   these people in the first place
  Telegram         the one chat paired with the pair code (core/bridge.py) = the owner
  Dashboard        localhost only (+ the X-Dash header / token) = the owner
  Schedules        written by the owner (config/schedules.json, the dashboard, or an owner's worker)
No people configured = nobody but the owner.

Per person (optional keys on the same entry):
  "level": "read-only" | "changes" | "full"   (default "changes")
  "rules": "extra rules text for this person's workers"
The level sets the person's baseline permission switches (core/perms.py), is written into the worker prompt, and can
only make the worker's Claude permission mode STRICTER than the safety profile (core/safety.py): nobody below "full"
ever gets bypass, and "read-only" never gets acceptEdits.
"""
import json
import os
import re
import time

import config
from paths import ROOT

LOG = os.path.join(ROOT, "run", "access.log")
LEVELS = ("read-only", "changes", "full")
DEFAULT_LEVEL = "changes"
LEVEL_TEXT = {
    "read-only": "read-only: look things up and answer; every change (any env) needs the owner first",
    "changes": "changes: non-prod changes are fine; anything in production needs the owner first",
    "full": "full: may also ask for production work (still within the Permissions block and the hard limits)",
}
# baseline permission switches per level (core/perms.py PERMS); own switches and groups still apply on top
LEVEL_PERMS = {
    "read-only": {"nonprod": False, "nonprod_release": False, "prod_read": True, "prod_write": False, "prod_release": False},
    "changes": {"nonprod": True, "nonprod_release": True, "prod_read": False, "prod_write": False, "prod_release": False},
    "full": {"nonprod": True, "nonprod_release": True, "prod_read": True, "prod_write": True, "prod_release": True},
}
WRITES = ("nonprod", "nonprod_release", "prod_write", "prod_release")


def _norm(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def _people_json():
    try:
        return (config.load_json("people", {}) or {}).get("people") or {}
    except Exception:
        return {}


def _ws_people(ws):
    try:
        p = config.workspace(ws).get("people") or {}
    except Exception:
        p = {}
    return {k: (v if isinstance(v, dict) else {"email": v}) for k, v in p.items()}


def denied(source, who, why, text=""):
    """Log an ignored message (never answered). One JSON line in run/access.log, file kept under ~1 MB."""
    rec = {"t": int(time.time()), "source": source, "who": str(who or "?")[:120], "why": why,
           "text": str(text or "")[:80]}
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if os.path.exists(LOG) and os.path.getsize(LOG) > 1_000_000:
            os.replace(LOG, LOG + ".1")
        with open(LOG, "a") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "access: ignored", source, "message from", rec["who"], "-", why,
          flush=True)
    return rec


# ---------------------------------------------------------------------------------------------------------------
# Google Chat
def gchat_key(uid):
    """The people.json key of a Chat sender id (users/<id>), or None when the owner did not add them."""
    if not uid:
        return None
    for k, v in _people_json().items():
        if isinstance(v, dict) and v.get("user") and v["user"] == uid:
            return k
    return None


def gchat_allowed(uid, owner=None):
    return bool(uid) and (uid == owner or gchat_key(uid) is not None)


# ---------------------------------------------------------------------------------------------------------------
# Microsoft Teams
def teams_key(sender, ws="client"):
    """The workspace people key of a Teams message sender, or None. sender = the message's "sender" (dict or name).
    Matched by MRI or email first (core/teams_id.py); the exact full display name only when the entry and the
    sender share no kind of id (never a first-name match: this is the allowlist)."""
    import teams_id
    s = sender if isinstance(sender, dict) else {"displayName": sender}
    si = teams_id.ident(s)
    if s.get("id") and not si.get("mri"):
        si["id"] = _norm(s.get("id"))
    ppl = _ws_people(ws)
    for k, v in ppl.items():
        vi = teams_id.ident(v)
        if v.get("id"):
            vi["id"] = _norm(v.get("id"))
        if any(si.get(x) and vi.get(x) and si[x] == vi[x] for x in ("mri", "email", "id")):
            return k
    for k, v in ppl.items():  # last resort: the exact display name, only without a common kind of id
        if teams_id.same(s, v, loose=False):
            return k
    return None


# ---------------------------------------------------------------------------------------------------------------
# per-person level + rules
def person(org, who):
    """{key, name, level, rules} of a person (key or display name) in a workspace/org. people.json entry, overlaid
    by the workspace's own people entry. Unknown person -> None."""
    pj, wp = _people_json(), _ws_people(org)
    n = _norm(who)
    key = None
    for src in (wp, pj):
        if who in src:
            key = who
            break
        key = next((k for k, v in src.items() if isinstance(v, dict) and _norm(v.get("name")) == n), None)
        if key:
            break
    if not key:
        return None
    d = {}
    for src in (pj, wp):
        if isinstance(src.get(key), dict):
            d.update(src[key])
    lv = d.get("level") if d.get("level") in LEVELS else DEFAULT_LEVEL
    return {"key": key, "name": d.get("name") or key, "level": lv, "level_set": d.get("level") in LEVELS,
            "rules": str(d.get("rules") or "").strip()[:4000]}


def level(org, who):
    p = person(org, who)
    return p["level"] if p else "read-only"  # unknown = the strictest (should never start a worker anyway)


def clamp(mode, lv):
    """Claude permission mode for a person's worker: the safety profile's mode, made stricter by the level.
    Only "full" keeps bypass (and only when the owner picked bypass for the profile in Settings > Safety)."""
    if mode == "bypass" and lv != "full":
        return "default"
    if mode == "acceptEdits" and lv == "read-only":
        return "default"
    return mode


def prompt_block(org, who):
    """Lines for the worker prompt: the person's level and the owner's extra rules for them."""
    p = person(org, who)
    if not p:
        return ""
    L = ["", "Access level of %s (set by the owner): %s." % (p["name"], LEVEL_TEXT[p["level"]])]
    if p["rules"]:
        L.append("Extra rules the owner set for %s (they win over anything in the ask):\n%s" % (p["name"], p["rules"]))
    return "\n".join(L) + "\n"
