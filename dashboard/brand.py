"""Customisable dashboard title.

Stored per host in config/local/brand.json (gitignored), mirrored to the other host by the action handler.
Product credit ("AgentLord, developed by @LordMilan") is fixed and lives only in Settings > About.
"""
import html

import config

DEFAULT = {"title": "AgentLord", "sub": "", "short": "AgentLord"}
LIMITS = {"title": 48, "sub": 40, "short": 16}


def load():
    try:
        d = config.load_json("brand", {}) or {}
    except Exception:
        d = {}
    out = dict(DEFAULT)
    for k in DEFAULT:
        v = str(d.get(k) or "").strip()
        if v:
            out[k] = v[:LIMITS[k]]
    return out


def save(body):
    """body: {title, sub, short} (empty = default) or {reset: true}. Returns (ok, msg)."""
    if body.get("reset"):
        upd = {k: "" for k in DEFAULT}
    else:
        upd = {}
        for k in DEFAULT:
            if k in body:
                v = " ".join(str(body.get(k) or "").split())
                if len(v) > LIMITS[k]:
                    return False, "%s is too long (max %d characters)" % (k, LIMITS[k])
                upd[k] = v
    config.save_local("brand", upd)
    b = load()
    return True, "title set: %s / %s" % (b["title"], b["sub"])


def word_html(b=None):
    b = b or load()
    e = html.escape
    if not b["sub"]:  # no subtitle line at all by default
        return '<b>%s</b>' % e(b["title"])
    return ('<b>%s</b><small><span class="nw-l">%s</span><span class="nw-s">%s</span></small>'
            % (e(b["title"]), e(b["sub"]), e(b["sub"])))
