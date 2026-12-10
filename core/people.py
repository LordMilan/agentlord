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
        DATA = json.load(_f)
except FileNotFoundError:
    raise SystemExit(f"{PATH} is missing: cp config/people.example.json config/people.json and fill it in")

PEOPLE = DATA["people"]  # key -> {"name": ..., "user": "users/<id>", "dm": "spaces/<id>" (DM with the owner)}


def user(key):
    return PEOPLE[key]["user"]


def name(key):
    return PEOPLE[key]["name"]


def dm(key):
    return PEOPLE[key]["dm"]


def section(name_):
    return DATA.get(name_, {})


def expand(text):
    """Replace every <@key> with <users/ID>; unknown keys are left as they are."""
    return re.sub(r"<@(\w+)>", lambda m: f"<{PEOPLE[m.group(1)]['user']}>" if m.group(1) in PEOPLE else m.group(0),
                  text)
