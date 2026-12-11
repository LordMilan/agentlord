"""Teammate directory for the Chat bots: names, Chat user IDs and DM space IDs.

The real IDs are personal data, so they live in config/people.json (gitignored; copy config/people.example.json).
Used by chat_orders.py and gchat.py.

Prompt text refers to people as <@key> (e.g. <@alex>); expand() turns that into the Chat mention <users/ID>.
"""
import json
import os
import re

from paths import CONFIG, ROOT as DIR  # noqa: F401
PATH = os.path.join(CONFIG, "people.json")

try:
    with open(PATH) as _f:
        DATA = json.load(_f) or {}
except FileNotFoundError:
    # 2026-12-11 (Teams-only install, reported by a tester): no people.json = an empty directory, never an exit. The
    # task runner (bots/chat_orders.py) imports this module and also serves the dashboard's New task / Continue, so a
    # SystemExit here left every dashboard task on "Starting worker" on an install without Google Chat.
    DATA = {}

DATA.setdefault("people", {})
PEOPLE = DATA["people"]  # key -> {"name": ..., "user": "users/<id>", "dm": "spaces/<id>" (DM with the owner)}


def user(key):
    return PEOPLE[key]["user"]


def name(key):
    return PEOPLE[key]["name"]


def dm(key):
    return PEOPLE[key]["dm"]


def section(name_):
    return DATA.get(name_) or {}


def expand(text):
    """Replace every <@key> with <users/ID>; unknown keys are left as they are."""
    return re.sub(r"<@(\w+)>", lambda m: f"<{PEOPLE[m.group(1)]['user']}>" if m.group(1) in PEOPLE else m.group(0),
                  text)
