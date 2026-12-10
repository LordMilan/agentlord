#!/usr/bin/env python3
"""Fail if personal or organisation-specific data is in the repo (run in CI and before every push).

Usage: python3 scripts/privacy_scan.py [path]   -> exit 1 and a list of hits when anything matches.
The only allowed personal string is the author credit "LordMilan" (README, NOTICE, LICENSE, About/footer).
"""
import os
import re
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), ".."))
SKIP_DIRS = {".git", "node_modules", "__pycache__"}
SELF = os.path.abspath(__file__)

# Personal words to block are NOT in this file (a public list would reveal them). They are read from
# scripts/privacy-words.local (gitignored, one word per line) and/or the PRIVACY_WORDS env var (space separated,
# e.g. a CI secret). Without either, only the generic patterns below run.
_LOCAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "privacy-words.local")
WORDS = (os.environ.get("PRIVACY_WORDS", "") + " " +
         (open(_LOCAL, encoding="utf-8").read() if os.path.exists(_LOCAL) else "")).split()
PATTERNS = [
    ("chat space id", re.compile(r"spaces/[A-Za-z0-9_-]{9,}")),
    ("chat user id", re.compile(r"users/\d{15,}")),
    ("12-digit account id", re.compile(r"(?<!\d)\d{12}(?!\d)")),
    ("telegram chat id", re.compile(r"(?<!\d)\d{9,10}(?!\d)")),
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@(?!example\.(com|org)|noreply|users\.noreply)[A-Za-z0-9.-]+\.[a-z]{2,}")),
    ("home path", re.compile(r"/home/[a-z]+|/Users/[a-z]+")),
    ("ip address", re.compile(r"(?<![\d.])(?:100|34|8|10|140|40)\.\d{1,3}\.\d{1,3}\.\d{1,3}(?![\d.])")),
    ("workspace id", re.compile(r"\bws-[a-z0-9]{8,}\b")),
    ("claude account dir", re.compile(r"\.claude-account\d")),
]
if WORDS:
    PATTERNS.insert(0, ("word", re.compile(r"(?<![A-Za-z])(" + "|".join(map(re.escape, WORDS)) + r")(?![A-Za-z])", re.I)))
ALLOW = re.compile(r"LordMilan|lordmilan", re.I)


def main():
    hits = 0
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            p = os.path.join(d, f)
            if p == SELF or p == _LOCAL or f.endswith((".png", ".jpg", ".ico", ".woff2")):
                continue
            try:
                text = open(p, encoding="utf-8").read()
            except Exception:
                continue
            for i, line in enumerate(text.splitlines(), 1):
                clean = ALLOW.sub("", line)
                for kind, rx in PATTERNS:
                    m = rx.search(clean)
                    if m:
                        hits += 1
                        print("%s:%d: %s: %r" % (os.path.relpath(p, ROOT), i, kind, m.group(0)))
    print("privacy scan: %d hit(s)" % hits)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
