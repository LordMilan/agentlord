"""Pinned messages: pin any chat message, give it a title, see all pins on one page.

A pin = a COPY of one chat message (text capped at MAX_TEXT) plus where it came from (chat name, host, label,
platform), the message id and time, and a title the owner can edit. The copy means a pin survives the source chat being
trimmed, archived or deleted. Nothing is stored that the message itself did not show.

Stored in run/pins.json on each host (gitignored runtime dir). Both dashboards write their own copy and mirror every
change to the other host at once (op "put" = upsert of the whole pin, op "unpin" by id), the same way lessons.py does;
the file is also a bot-host handover file, so the active host's copy follows the lease.

Dashboard action 'pin' (both servers, POST /api/action):
  {op:"add", chat, host?, label?, platform?, mid, t?, who?, text, title?}  -> the pin (same chat+mid = the existing pin)
  {op:"title", id, title}                                                  -> title edited ("" = the default preview)
  {op:"unpin", id} or {op:"unpin", chat, mid}                              -> removed
  {op:"put", pin:{...}}                                                    -> the other host's mirror (newer wins)
GET /api/pins -> {"pins": [...newest first]}
"""
import json
import os
import re
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "run", "pins.json")
MAX_TEXT = 20000      # characters of the message copy
MAX_TITLE = 120
DEFAULT_TITLE = 60    # the prefilled title: first 60 characters of the message
MAX_PINS = 2000
_lock = threading.Lock()
_ID = re.compile(r"P\d{10,16}")


def _load():
    try:
        d = json.load(open(PATH))
        return d if isinstance(d, dict) and isinstance(d.get("pins"), list) else {"pins": []}
    except Exception:
        return {"pins": []}


def _save(d):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
    os.chmod(tmp, 0o600)
    os.replace(tmp, PATH)


def _one_line(s, n):
    return " ".join(str(s or "").split())[:n]


def default_title(text):
    t = _one_line(re.sub(r"[*_`#>]+", "", str(text or "")), 400)
    return t if len(t) <= DEFAULT_TITLE else t[:DEFAULT_TITLE - 1].rstrip() + "\u2026"


def _title(v, text):
    t = _one_line(v, 10 * MAX_TITLE)
    if len(t) > MAX_TITLE:
        raise ValueError("title too long (max %d characters)" % MAX_TITLE)
    return t or default_title(text)


def _clean_pin(x):
    """Validate + normalise a pin dict (new or mirrored). Raises ValueError."""
    if not isinstance(x, dict):
        raise ValueError("bad pin")
    chat = _one_line(x.get("chat"), 200)
    mid = str(x.get("mid") or "").strip()[:300]
    text = str(x.get("text") or "")
    if not chat:
        raise ValueError("chat is required")
    if not mid:
        raise ValueError("message id is required")
    if not text.strip():
        raise ValueError("empty message")
    text = text[:MAX_TEXT]
    try:
        t = float(x.get("t") or 0)
    except (TypeError, ValueError):
        t = 0
    host = str(x.get("host") or "")
    return {"chat": chat, "host": host if host in ("laptop", "phone", "") else "",
            "label": _one_line(x.get("label"), 200), "platform": _one_line(x.get("platform"), 40),
            "mid": mid, "t": t, "who": _one_line(x.get("who"), 120), "text": text,
            "truncated": bool(x.get("truncated")) or len(str(x.get("text") or "")) > MAX_TEXT,
            "title": _title(x.get("title"), text)}


def all_pins():
    return _load()["pins"]


def find(chat, mid):
    return next((p for p in all_pins() if p["chat"] == chat and p["mid"] == mid), None)


def add(fields):
    """-> (pin, new). Pinning the same message twice returns the existing pin (its title updated when one is given)."""
    x = _clean_pin(fields)
    with _lock:
        d = _load()
        old = next((p for p in d["pins"] if p["chat"] == x["chat"] and p["mid"] == x["mid"]), None)
        now = int(time.time())
        if old:
            if str(fields.get("title") or "").strip():
                old["title"], old["updated"] = x["title"], now
                _save(d)
            return old, False
        if len(d["pins"]) >= MAX_PINS:
            raise ValueError("too many pins (max %d): unpin some first" % MAX_PINS)
        ms = int(time.time() * 1000)
        ids = {p["id"] for p in d["pins"]}
        while "P%d" % ms in ids:
            ms += 1
        x.update(id="P%d" % ms, created=now, updated=now)
        d["pins"].append(x)
        _save(d)
        return x, True


def retitle(pid, title):
    with _lock:
        d = _load()
        for p in d["pins"]:
            if p["id"] == pid:
                p["title"] = _title(title, p["text"])
                p["updated"] = int(time.time())
                _save(d)
                return p
    raise KeyError("unknown pin " + str(pid)[:40])


def unpin(pid=None, chat=None, mid=None):
    with _lock:
        d = _load()
        hit = [p for p in d["pins"] if (pid and p["id"] == pid) or (not pid and chat and p["chat"] == chat and p["mid"] == mid)]
        if not hit:
            raise KeyError("unknown pin " + str(pid or mid or "")[:40])
        d["pins"] = [p for p in d["pins"] if p not in hit]
        _save(d)
        return hit[0]


def put(x):
    """Upsert a whole pin by id (the other host's mirror of an add / title edit); an older copy never wins."""
    if not isinstance(x, dict) or not _ID.fullmatch(str(x.get("id", ""))):
        raise ValueError("bad pin")
    y = _clean_pin(x)
    y.update(id=x["id"], created=int(x.get("created") or time.time()), updated=int(x.get("updated") or time.time()))
    with _lock:
        d = _load()
        old = next((p for p in d["pins"] if p["id"] == y["id"] or (p["chat"] == y["chat"] and p["mid"] == y["mid"])), None)
        if old and old.get("updated", 0) > y["updated"]:
            return old
        d["pins"] = [p for p in d["pins"] if p is not old] + [y]
        d["pins"].sort(key=lambda p: p.get("created", 0))
        _save(d)
        return y


def view():
    return {"pins": sorted(all_pins(), key=lambda p: (p.get("created", 0), p["id"]), reverse=True),
            "max_title": MAX_TITLE, "max_text": MAX_TEXT}


def handle(body):
    """Dashboard action 'pin' -> (ok, msg, pin or None, mirror body or None)."""
    op = body.get("op")
    try:
        if op == "add":
            x, new = add(body)
            return True, "pinned" if new else "already pinned", x, {"action": "pin", "op": "put", "pin": x}
        if op == "title":
            x = retitle(str(body.get("id") or ""), body.get("title"))
            return True, "title saved", x, {"action": "pin", "op": "put", "pin": x}
        if op == "unpin":
            x = unpin(str(body.get("id") or "") or None, str(body.get("chat") or "") or None, str(body.get("mid") or "") or None)
            return True, "unpinned", x, {"action": "pin", "op": "unpin", "id": x["id"]}
        if op == "put":
            return True, "mirrored", put(body.get("pin")), None
    except KeyError as e:
        return False, (e.args[0] if e.args else "not found"), None, None
    except ValueError as e:
        return False, str(e) or "bad input", None, None
    return False, "unknown op", None, None
