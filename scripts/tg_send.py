#!/usr/bin/env python3
"""Send text to the paired Telegram chat, converting Claude's Markdown to Telegram HTML.

Usage: tg-send.py [prefix] < text
Telegram shows raw ** and # in plain text and won't linkify localhost, so this renders
bold/italic/code/links/headings as HTML and points localhost links at 127.0.0.1.
"""
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import socket
import urllib.error

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "core"))
import config  # noqa: E402
import tgnet  # noqa: E402

# IPv6 is unreachable from this phone: urllib tries the AAAA record first and stalls
# for the full timeout before falling back, so resolve IPv4 only.
_getaddrinfo = socket.getaddrinfo
socket.getaddrinfo = lambda host, port, family=0, *a, **kw: _getaddrinfo(host, port, socket.AF_INET, *a, **kw)

CFG = config.telegram("TELEGRAM")  # config/env.secret
LOCAL = re.compile(r"https?://localhost\b")


def href(url):
    return LOCAL.sub(lambda m: m.group(0).replace("localhost", "127.0.0.1"), url)


def inline(text):
    """Escape one line of prose and apply inline Markdown."""
    out, pos = [], 0
    # links and bare URLs are pulled out first so their characters aren't treated as Markdown
    token = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)|(https?://[^\s<>()]+[^\s<>().,;:!?'\"])|`([^`]+)`")
    for m in token.finditer(text):
        out.append(fmt(text[pos:m.start()]))
        if m.group(1):
            out.append(f'<a href="{html.escape(href(m.group(2)))}">{html.escape(m.group(1))}</a>')
        elif m.group(3):
            u = m.group(3)
            out.append(f'<a href="{html.escape(href(u))}">{html.escape(u)}</a>')
        else:
            out.append(f"<code>{html.escape(m.group(4))}</code>")
        pos = m.end()
    out.append(fmt(text[pos:]))
    return "".join(out)


def fmt(text):
    t = html.escape(text, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", t)
    t = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"<i>\1</i>", t)
    return t


def to_html(md):
    lines, out, code = md.splitlines(), [], None
    for line in lines:
        if line.strip().startswith("```"):
            if code is None:
                code = []
            else:
                out.append("<pre>" + html.escape("\n".join(code)) + "</pre>")
                code = None
            continue
        if code is not None:
            code.append(line)
            continue
        h = re.match(r"^\s*#{1,6}\s+(.*)", line)
        if h:
            out.append("<b>" + inline(h.group(1)) + "</b>")
            continue
        if re.match(r"^\s*\|?\s*:?-{3,}", line):  # table separator rows
            continue
        b = re.match(r"^(\s*)[-*+]\s+(.*)", line)
        if b:
            out.append(b.group(1) + "• " + inline(b.group(2)))
            continue
        if line.strip().startswith("|") and line.strip().endswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            out.append(" · ".join(inline(c) for c in cells))
            continue
        out.append(inline(line))
    if code is not None:
        out.append("<pre>" + html.escape("\n".join(code)) + "</pre>")
    return "\n".join(out)


def post(**params):
    # Runs inside a Claude hook, so keep retries short; if the network is down the reply is
    # parked in the outbox and bridge.py sends it when Telegram is reachable again.
    return tgnet.send_message(CFG["token"], tries=2, net_timeout=15, **params)


def chunks(text, size=3500):
    """Split on line boundaries so tags and links stay whole."""
    cur = ""
    for line in text.split("\n"):
        if cur and len(cur) + len(line) + 1 > size:
            yield cur
            cur = ""
        cur = f"{cur}\n{line}" if cur else line
    if cur:
        yield cur


def main():
    prefix = sys.argv[1] if len(sys.argv) > 1 else ""
    md = sys.stdin.read().strip() or "(done)"
    for part in chunks(md):
        body = (f"<b>{html.escape(prefix)}</b> " if prefix else "") + to_html(part)
        try:
            post(chat_id=CFG["chat_id"], text=body, parse_mode="HTML", disable_web_page_preview="true")
        except urllib.error.HTTPError:
            # Telegram rejected the HTML (unbalanced tags etc.): fall back to plain text
            post(chat_id=CFG["chat_id"], text=(prefix + " " if prefix else "") + part)


if __name__ == "__main__":
    main()
