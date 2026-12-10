"""Where things live (2026-12-07 reorg). Import this before anything else in a bot or script.

ROOT is the repo root, found from this file's REAL path, so it is the same whether a module is run from its
new place (bots/, core/, scripts/) or through one of the legacy symlinks at the repo root (bridge.py,
chat-orders.py, ...). Runtime data (state/cursor files, logs, orders/, run/, outbox/, inbox/) stays at ROOT
on purpose: live workers, the handover file list and the other host all use those paths.
"""
import os
import sys

CORE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(CORE)
BOTS = os.path.join(ROOT, "bots")
CONFIG = os.path.join(ROOT, "config")
LOCAL = os.path.join(CONFIG, "local")  # gitignored per-host overrides (runtime switches)
DASHBOARD = os.path.join(ROOT, "dashboard")
ORDERS = os.path.join(ROOT, "orders")


def p(*parts):
    """Path under the repo root (runtime files live there)."""
    return os.path.join(ROOT, *parts)


def setup():
    """Put core/ on sys.path (the bots import the shared modules flat: import lease, gchat, bridge ...)."""
    if CORE not in sys.path:
        sys.path.insert(0, CORE)
    return ROOT
