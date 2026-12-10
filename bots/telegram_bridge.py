#!/usr/bin/env python3
"""Telegram bot entrypoint (unit bot-telegram, phone service telegram-bridge).

The bot itself lives in core/bridge.py because the other bots import its tmux/Telegram helpers
(bridge.submit, bridge.send, ...). Running it from here keeps one module object named "bridge".
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "core"))
import bridge  # noqa: E402

if __name__ == "__main__":
    bridge.main()
