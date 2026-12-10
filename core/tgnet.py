"""Telegram Bot API calls that survive the phone's flaky network.

Timeouts, connection resets, DNS failures and Telegram 5xx/429 are retried. A message that
still can't go out is parked in outbox/ and bridge.py sends it once polling works again,
so a network drop delays replies instead of losing them.
"""
import http.client
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

OUTBOX = os.path.join(os.path.expanduser("~"), "claude-telegram", "outbox")


def transient(e):
    """True for errors worth retrying; False when Telegram refused the request itself."""
    if isinstance(e, urllib.error.HTTPError):
        return e.code == 429 or e.code >= 500
    return isinstance(e, (OSError, http.client.HTTPException))  # URLError, timeouts, resets


def _retry_after(e):
    try:
        return int(json.loads(e.read())["parameters"]["retry_after"])
    except Exception:
        return None


def call(token, method, net_timeout=20, tries=3, **params):
    data = urllib.parse.urlencode(params).encode()
    url = f"https://api.telegram.org/bot{token}/{method}"
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, data=data, timeout=net_timeout) as r:
                return json.load(r)
        except Exception as e:
            if attempt == tries - 1 or not transient(e):
                raise
            wait = 2 * 3 ** attempt  # 2s, 6s, 18s
            if isinstance(e, urllib.error.HTTPError) and e.code == 429:
                wait = min(_retry_after(e) or wait, 60)
            time.sleep(wait)


def park(params):
    os.makedirs(OUTBOX, exist_ok=True)
    path = os.path.join(OUTBOX, f"{time.time_ns()}.json")
    with open(path + ".tmp", "w") as f:
        json.dump(params, f)
    os.chmod(path + ".tmp", 0o600)
    os.replace(path + ".tmp", path)


def send_message(token, keep=True, tries=3, net_timeout=20, **params):
    """sendMessage; if the network stays down, park it in the outbox (keep=False drops it).
    Raises only when Telegram rejects the message (e.g. HTTP 400 for bad HTML)."""
    try:
        return call(token, "sendMessage", net_timeout=net_timeout, tries=tries, **params)
    except Exception as e:
        if not transient(e):
            raise
        if keep:
            park(params)
        return None


def flush_outbox(token):
    """Send parked messages oldest first; stop at the first one that still can't go out."""
    try:
        names = sorted(n for n in os.listdir(OUTBOX) if n.endswith(".json"))
    except FileNotFoundError:
        return
    for name in names:
        path = os.path.join(OUTBOX, name)
        try:
            with open(path) as f:
                params = json.load(f)
            call(token, "sendMessage", tries=1, **params)
        except Exception as e:
            if transient(e):
                return
            print("outbox: dropped", name, e, flush=True)
        os.remove(path)
