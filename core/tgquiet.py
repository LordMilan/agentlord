"""Telegram only for "needs the owner" cases (no notification for every chat). Worker updates (started / progress / done) are dropped and logged to run/tg-muted.log;
questions, approvals, blockers and failures still go through. The dashboard shows every chat anyway."""
import os
import re
import time

NEED = re.compile(r"\?|\b(needs? (you|your|the owner)|waiting (on|for) (you|the owner)|approv|blocked|stuck|can'?t continue|"
                  r"cannot continue|failed|failure|error|down\b|expired|rejected|revoked|log ?in|sign ?in|urgent|"
                  r"permission|decide|decision|confirm)", re.I)
WORKER = re.compile(r"^\s*\[(ORDER|TEAMS)[^\]]*\]")
LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "run", "tg-muted.log")


def _owner_need():
    try:
        import config
        n = re.escape(config.owner_name())
    except Exception:
        n = "owner"
    return re.compile(r"\b(needs? %s|waiting (on|for) %s)\b" % (n, n), re.I)


def needs_me(text):
    return bool(NEED.search(text or "") or _owner_need().search(text or ""))


def allow(text):
    """True = send. Only worker messages ([ORDER-x] / [TEAMS...]) are filtered."""
    if not WORKER.match(text or "") or needs_me(text):
        return True
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join((text or "").split())[:400] + "\n")
    except OSError:
        pass
    return False
