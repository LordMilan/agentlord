"""Pick a fresh ORDER-<HHMM> worker name.

Workers are named by the clock (ORDER-1005 at 10:05). A name used to be skipped only while its tmux session was live
or its board entry was under a day old, so a new worker could inherit the name of a finished worker from an earlier
day. Everything the dashboard shows for a chat is keyed by that name (orders/<name>-*.md task and reply files,
<name>-session.json, board.json, archive.json), so the old worker's messages showed up in the new chat.

pick() skips any name that still has a trace and adds "x" (ORDER-1005x, the form every name regex accepts, up to 5).
If all six forms have a trace it falls back to the first one not taken, which is the old behaviour.
"""
import glob
import json
import os
import re
import time

MAX_X = 5


def has_history(orders_dir, name):
    """True when any file or record still belongs to an earlier worker of this name."""
    if glob.glob(os.path.join(orders_dir, glob.escape(name) + "-*")):
        return True
    for f in ("board.json", "archive.json"):
        try:
            with open(os.path.join(orders_dir, f)) as fh:
                if name in json.load(fh):
                    return True
        except Exception:
            pass
    return False


def pick(taken, orders_dir, base=None):
    """First of base, base+'x', ... base+'xxxxx' that is not taken and has no history; else first not taken."""
    base = base or time.strftime("ORDER-%H%M")
    base = re.sub(r"x+$", "", base)
    forms = [base + "x" * i for i in range(MAX_X + 1)]
    free = [n for n in forms if n not in taken]
    for n in free:
        if not has_history(orders_dir, n):
            return n
    if free:
        return free[0]
    n = forms[-1]
    while n in taken:  # every form live at once: keep the old unbounded behaviour rather than fail
        n += "x"
    return n
