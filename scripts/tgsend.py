#!/usr/bin/env python3
"""Send a message to the owner's Telegram chat: tgsend.py "text"  (or the text on stdin).
Used by chat-orders workers for progress updates."""
import sys

import os as _os, sys as _sys  # reorg 2026-12-07: shared modules live in core/
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.realpath(__file__))), "core"))
import paths  # noqa: E402,F401
import bridge

import tgquiet  # noqa: E402

text = " ".join(sys.argv[1:]) or sys.stdin.read()
if tgquiet.allow(text.strip()):  # worker updates only when they need the owner
    bridge.send(bridge.tg_cfg(), text.strip())
