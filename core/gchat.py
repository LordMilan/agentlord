#!/usr/bin/env python3
"""Google Chat side of the bridge: the owner's private notes space is a channel to Claude.

As a module: token refresh + api() for gchat-bridge.py.
As a script: gchat.py < text  posts Claude's Markdown reply to the space (used by tg-hook.sh).
Messages are posted as the owner's Google account with a MARK prefix, which is how the bridge tells
Claude's replies apart from the owner's own messages in the same space.

Settings (config/people.json, gitignored): "owner": {"user": "users/<id>", "credentials": "<path to the OAuth
user file>"}, "chat_orders": {"notes_space": "spaces/<id>"}. The env var GCHAT_CREDENTIALS overrides the path.
"""
import json
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
import os as _os0

_CORE = _os0.path.dirname(_os0.path.realpath(__file__))  # core/, also when imported via ../gchat.py
if _CORE not in sys.path:
    sys.path.insert(0, _CORE)

# IPv6 is unreachable on some phones (see bridge.py)
_getaddrinfo = socket.getaddrinfo
socket.getaddrinfo = lambda host, port, family=0, *a, **kw: _getaddrinfo(host, port, socket.AF_INET, *a, **kw)

def _settings():
    try:
        import config
        return config.load_json("people", {}) or {}
    except Exception:
        return {}


_S = _settings()
_O = _S.get("owner") or {}
CRED = _os0.path.expanduser(_os0.environ.get("GCHAT_CREDENTIALS") or _O.get("credentials")
                            or "~/.google_workspace_mcp/credentials/owner.json")
SPACE = (_S.get("chat_orders") or {}).get("notes_space") or ""  # the owner's private notes space (only member: owner)
OWNER = _O.get("user") or ""  # the owner's Chat user id (users/<id>)
MARK = "🤖"


def _revoked_alert():
    """Google revoked the refresh token (every Chat bot stops, so tell the owner).
    Telegram the owner at most once every 3 h; the fix is a browser re-consent (scripts/gchat-reauth.py)."""
    import os, time
    mark = CRED + ".revoked-alert"
    try:
        if time.time() - os.path.getmtime(mark) < 3 * 3600:
            return
    except OSError:
        pass
    open(mark, "w").close()
    try:
        import bridge
        bridge.send(bridge.load(bridge.CONFIG, {}), "Google Chat login for the bots is REVOKED (invalid_grant): "
                    "the Google Chat bots are down. Re-authorize with scripts/gchat-reauth.py.")
    except Exception:
        pass


def refresh():
    with open(CRED) as f:
        c = json.load(f)
    data = urllib.parse.urlencode({"client_id": c["client_id"], "client_secret": c["client_secret"],
                                   "refresh_token": c["refresh_token"], "grant_type": "refresh_token"}).encode()
    try:
        with urllib.request.urlopen("https://oauth2.googleapis.com/token", data, timeout=20) as r:
            c["token"] = json.load(r)["access_token"]
    except urllib.error.HTTPError as e:
        if e.code == 400:
            _revoked_alert()
        raise
    with open(CRED, "w") as f:
        json.dump(c, f, indent=2)
    return c["token"]


def _record_post(res, poster):
    """Log every message we post (id, host, who) so the dashboard can tell bot posts from the owner's own."""
    try:
        import os as _o, time as _t, sys as _s
        from paths import ROOT as d  # runtime root (reorg 2026-12-07)
        try:
            import lease
            host = lease.HOST
        except Exception:
            host = "phone" if _o.path.isdir("/data/data/com.termux") or "PREFIX" in _o.environ else "laptop"
        with open(_o.path.join(d, "chat-posted-%s.jsonl" % host), "a") as f:
            f.write(json.dumps({"name": res.get("name"), "t": int(_t.time()), "host": host,
                                "by": poster or _o.environ.get("GCHAT_POSTER") or "bot"}) + "\n")
    except Exception:
        pass


def api(method, path, body=None, params=None, poster=None):
    """Call the Chat API as the owner, refreshing the token once on 401."""
    url = "https://chat.googleapis.com/v1/" + path + ("?" + urllib.parse.urlencode(params) if params else "")
    for attempt in range(2):
        with open(CRED) as f:
            token = json.load(f)["token"]
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None,
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                res = json.load(r)
            if method == "POST" and path.endswith("/messages") and isinstance(res, dict) and res.get("name"):
                _record_post(res, poster)
            return res
        except urllib.error.HTTPError as e:
            if e.code == 401 and attempt == 0:
                refresh()
                continue
            raise


def to_chat(md):
    """Claude Markdown -> Google Chat's subset (*bold*, _italic_, `code`, ```blocks```)."""
    out = []
    for line in md.split("\n"):
        line = re.sub(r"^#{1,6}\s+(.*)", r"*\1*", line)
        line = re.sub(r"\*\*(.+?)\*\*", r"*\1*", line)
        line = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"<\2|\1>", line)
        out.append(line)
    return "\n".join(out)


def post(text, thread=None):
    """Post Claude's reply, as a reply in `thread` (a spaces/.../threads/... name) when given."""
    text = to_chat(text.strip() or "(done)")
    parts, cur = [], ""
    for line in text.split("\n"):
        if cur and len(cur) + len(line) + 1 > 3800:
            parts.append(cur)
            cur = ""
        cur = f"{cur}\n{line}" if cur else line
    parts.append(cur)
    for p in parts:
        body = {"text": f"{MARK} {p}"}
        params = None
        if thread:
            body["thread"] = {"name": thread}
            params = {"messageReplyOption": "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"}
        api("POST", f"{SPACE}/messages", body, params=params)


if __name__ == "__main__":
    # gchat.py [thread-name] < text
    post(sys.stdin.read(), sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else None)
