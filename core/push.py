#!/usr/bin/env python3
"""Web Push for "Needs you" (2026-12-07). Subscriptions, dedupe, the 60 s batch window, quiet hours and the daily
radar reds; the HTTP part is core/webpush.py. Only the lease holder sends (the dashboard servers run Notifier in
a background thread and check lease.is_active() first).

Files (both gitignored; core/order_sync.py merges them between the hosts every cycle, so whichever host is
active can send and never repeats what the other one already sent):
  config/local/push-subs.json  {key: {"t", "sub": {endpoint, keys{p256dh, auth}}, "host", "ua"} | {"t", "removed"}}
  run/push-sent.json           {dedupe key: {"t": sent at}}   needs: "<name>@<host>:<ask hash>", reds: "red:<id>"
Config: config/push.json + config/local/push.json (quiet hours, reds on/off, batch window).
Payloads are tiny and hold no secrets: title, body, url (a dashboard hash), tag.
"""
import hashlib
import json
import os
import re
import time

import config
from paths import ROOT

SUBS = os.path.join(ROOT, "config", "local", "push-subs.json")
SENT = os.path.join(ROOT, "run", "push-sent.json")
LOG = os.path.join(ROOT, "push.log")
DEFAULTS = {"enabled": True, "batch_s": 60, "quiet": {"enabled": False, "start": "23:00", "end": "07:00"},
            "reds": {"access": True, "system": True}, "red_every_s": 86400, "keep_sent_days": 7}


def conf():
    c = json.loads(json.dumps(DEFAULTS))
    try:
        over = config.load_json("push", {}) or {}
    except Exception:
        over = {}
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(c.get(k), dict):
            c[k].update(v)
        else:
            c[k] = v
    return c


def _load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=0, sort_keys=True)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def log(*a):
    try:
        with open(LOG, "a") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a) + "\n")
    except OSError:
        pass


# ---------- subscriptions ----------

def sub_key(endpoint):
    return hashlib.sha256(str(endpoint).encode()).hexdigest()[:16]


def valid_sub(sub):
    try:
        ep, k = sub["endpoint"], sub["keys"]
        return (isinstance(ep, str) and ep.startswith("https://") and len(ep) < 1000 and
                isinstance(k.get("p256dh"), str) and isinstance(k.get("auth"), str) and len(k["p256dh"]) < 200
                and len(k["auth"]) < 100)
    except Exception:
        return False


def subscribe(sub, host, ua="", path=SUBS):
    if not valid_sub(sub):
        return False, "bad subscription"
    d = _load(path, {})
    k = sub_key(sub["endpoint"])
    d[k] = {"t": time.time(), "sub": {"endpoint": sub["endpoint"], "keys": {"p256dh": sub["keys"]["p256dh"],
                                                                           "auth": sub["keys"]["auth"]}},
            "host": host, "ua": str(ua)[:80]}
    _save(path, d)
    return True, "subscribed (%d device(s))" % len(active_subs(path))


def unsubscribe(endpoint, path=SUBS, why="unsubscribed"):
    d = _load(path, {})
    k = sub_key(endpoint)
    if k not in d or d[k].get("removed"):
        return False, "not subscribed"
    d[k] = {"t": time.time(), "removed": True, "why": why}  # tombstone, so the sync removes it on the other host
    _save(path, d)
    return True, why


def active_subs(path=SUBS):
    return {k: v for k, v in _load(path, {}).items() if isinstance(v, dict) and not v.get("removed") and v.get("sub")}


def find(endpoint, path=SUBS):
    return active_subs(path).get(sub_key(endpoint))


def send_all(data, only=None, sender=None, path=SUBS):
    """Send to every active subscription (or only the one with endpoint `only`). 404/410 drop it.
    Returns [(key, status, text)]."""
    if sender is None:
        import webpush
        sender = webpush.send
    out = []
    for k, v in active_subs(path).items():
        if only and v["sub"]["endpoint"] != only:
            continue
        st, txt = sender(v["sub"], data, topic=data.get("tag"))
        out.append((k, st, txt[:120]))
        if st in (404, 410):
            unsubscribe(v["sub"]["endpoint"], path, why="gone (%d from the push service)" % st)
        log("push", data.get("tag"), "->", k, st, txt[:80] if st not in (200, 201) else "")
    return out


# ---------- needs-you notifications ----------

def _hhmm(s):
    h, m = str(s).split(":")
    return int(h) * 60 + int(m)


def quiet_now(c, now=None):
    q = c.get("quiet") or {}
    if not q.get("enabled"):
        return False
    t = config.local_dt(now or time.time())  # owner's timezone (config/owner.json)
    cur, a, b = t.hour * 60 + t.minute, _hhmm(q.get("start", "23:00")), _hhmm(q.get("end", "07:00"))
    return a <= cur < b if a <= b else (cur >= a or cur < b)


def dur(s):
    s = max(0, int(s or 0))
    return "%ds" % s if s < 60 else "%dm" % (s // 60) if s < 3600 else "%dh%02d" % (s // 3600, s % 3600 // 60)


def need_key(w):
    q = " ".join(str(w.get("question") or w.get("ask") or "").split())[:400]
    return "%s@%s:%s" % (w.get("name"), w.get("host") or "", hashlib.sha1(q.encode()).hexdigest()[:10])


def _who(w):
    if w.get("kind") == "session":
        return w.get("name") or "Claude"
    return (str(w.get("who") or "?").split() or ["?"])[0]


def _title(w, short_title=None):
    t = w.get("title")
    if not t and short_title:
        t = short_title(w.get("question") or w.get("ask") or "")
    return t or w.get("name") or ""


def _need(w):
    """What is needed, in one line (the title says what you need, not the chat title)."""
    q = " ".join(str(w.get("question") or "").split())
    q = re.sub(r"^(waiting (on|for) (%s|you|the owner)|needs? you|question)\s*[:\-]\s*" % re.escape(config.owner_name()),
               "", q, flags=re.I)
    return q or _title(w) or "Needs your answer"


def _fit(p, cap=3600):
    """Web Push payloads must stay under ~4 KB after encryption: trim the body (then the title) by bytes."""
    while len(json.dumps(p).encode()) > cap and len(p.get("body", "")) > 40:
        p["body"] = p["body"][:int(len(p["body"]) * 0.85)].rstrip() + "…"
    while len(json.dumps(p).encode()) > cap and len(p.get("title", "")) > 20:
        p["title"] = p["title"][:int(len(p["title"]) * 0.85)].rstrip() + "…"
    return p


def payload_for(items, now=None, short_title=None):
    return _fit(_payload_for(items, now, short_title))


def _payload_for(items, now=None, short_title=None):
    """One notification for one or more Needs-you items. Title = what is needed; body = who, which chat, how long."""
    now = now or time.time()
    def wait_of(w):
        v = w.get("live_s")
        return now - (w.get("act") or w.get("t") or now) if v is None else v
    if len(items) == 1:
        w = items[0]
        host = w.get("host") or ""
        # as many chars as possible: full ask in the body (Android expands it), meta line last;
        # Web Push payloads are capped near 4 KB, so the body stays under ~2500 chars
        meta = "%s · %s · waiting %s" % (_who(w), _title(w, short_title), dur(wait_of(w)))
        return {"title": _need(w)[:200],
                "body": (_need(w)[:2400] + "\n— " + meta)[:2500],
                "url": "/#chats/chat/%s%s" % (w.get("name"), ("@" + host) if host else ""),
                "tag": "needs", "name": w.get("name"), "host": host}  # name/host: OK / Clear buttons act on it
    first = items[0]
    lines = ["%d. %s: %s (%s, waiting %s)" % (i + 1, _who(w), _need(w)[:600], _title(w, short_title), dur(wait_of(w)))
             for i, w in enumerate(items[:8])]
    return {"title": ("%d things need you: %s" % (len(items), _need(first)))[:200],
            "body": "\n".join(lines)[:2500],
            "url": "/#needs", "tag": "needs"}


class Notifier:
    """State machine for one host: call tick() every ~30 s with the current Needs-you items (+ radar reds).
    A new item waits batch_s, so several arriving together become ONE push; items cleared or seen meanwhile
    (they leave the list: dashboards drop dismissed ones) are never pushed."""

    def __init__(self, sent_path=SENT, sender=None, subs_path=SUBS, short_title=None):
        self.pending = {}  # key -> (first seen, item)
        self.sent_path, self.sender, self.subs_path, self.short_title = sent_path, sender, subs_path, short_title

    def _sent(self):
        return _load(self.sent_path, {})

    def _mark(self, keys, now):
        s = self._sent()
        c = conf()
        for k in keys:
            s[k] = {"t": now}
        keep = c.get("keep_sent_days", 7) * 86400
        s = {k: v for k, v in s.items() if now - (v.get("t") or 0) < keep}
        _save(self.sent_path, s)

    def tick(self, needs, reds=(), now=None):
        """Returns the payloads sent this tick (for logs/tests)."""
        now = now or time.time()
        c = conf()
        if not c.get("enabled", True):
            return []
        sent = self._sent()
        cur = {need_key(w): w for w in needs}
        for k in list(self.pending):
            if k not in cur:
                self.pending.pop(k)  # cleared / seen / answered before the batch went out
        for k, w in cur.items():
            if k not in sent and k not in self.pending:
                self.pending[k] = (now, w)
            elif k in self.pending:
                self.pending[k] = (self.pending[k][0], w)
        out = []
        quiet = quiet_now(c, now)
        if self.pending and not quiet and now - min(t for t, _ in self.pending.values()) >= c.get("batch_s", 60):
            items = [w for _, w in sorted(self.pending.values(), key=lambda x: x[0])]
            p = payload_for(items, now, self.short_title)
            send_all(p, sender=self.sender, path=self.subs_path)
            self._mark(list(self.pending), now)
            self.pending = {}
            out.append(p)
        due = [r for r in reds if now - (sent.get("red:" + r["id"], {}).get("t") or 0) >= c.get("red_every_s", 86400)]
        if due and not quiet:
            body = "; ".join(r["text"] for r in due)
            p = {"title": config.owner_name() + " · Alert", "body": body[:180], "url": "/#home", "tag": "red"}
            send_all(p, sender=self.sender, path=self.subs_path)
            self._mark(["red:" + r["id"] for r in due], now)
            out.append(p)
        return out


def reds_from(groups_data, down=(), now=None):
    """Red radar items worth a daily push: ACCESS (AWS login rejected (an expired one renews by itself: no push), Google Chat credential revoked,
    every Claude worker account logged out) and SYSTEM (lease bots down). Mirrors dashboard/home.py hxAttn()."""
    now = now or time.time()
    c = conf()
    out = []
    if (c.get("reds") or {}).get("access", True):
        g = groups_data or {}
        acc = ((g.get("groups") or [{}])[0] or {}).get("access") or {}
        for x in acc.get("aws") or []:
            key = x.get("key") or x.get("login")
            end = x.get("end") or None
            left = (end - now) if end else (9 * 3600 if x.get("live") else -1)
            if x.get("rejected"):  # 2026-12-07: only a human-needed state pushes; an expired login renews by itself
                out.append({"id": "aws:%s:rejected" % key, "text": "AWS %s: password rejected, auto-login paused" % key})
        gc = next((x for x in g.get("connections") or [] if x.get("id") == "gchat"), None)
        if gc and gc.get("revoked") and not gc.get("not_needed"):
            out.append({"id": "gchat", "text": "Google Chat credential %s" % ("revoked" if gc.get("revoked") else "not connected")})
        cl = (acc.get("claude") or {}).get("accounts") or []
        if cl and not any(a.get("live") for a in cl):
            out.append({"id": "claude:all", "text": "every Claude worker account is logged out (/login)"})
    if (c.get("reds") or {}).get("system", True):
        for name in down or ():
            out.append({"id": "down:%s" % name, "text": "bot down: %s" % name})
    return out
