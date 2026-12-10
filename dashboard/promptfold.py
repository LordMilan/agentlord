"""Never show a worker's instruction prompt as the owner's message: split a prompt that a bot typed into a Claude
session into the REAL message (what the teammate / the owner actually wrote, and who wrote it) and the wrapper around
it (rules, how-to-answer, lessons, thread hints), which the chat shows folded as "Instructions sent to Claude".

fold(text) -> None (an ordinary message: show as is) or
    {"kind": task | followup | related | teams | context | note | prompt,
     "who": sender ("" = unknown / the owner), "text": the real message ("" = none: the whole thing is instructions),
     "instr": the full original text (for the folded block)}

Pure functions apart from reading the owner's display name (core/config.py owner_name(), any name works):
tests in dashboard/tests/test_prompt_fold.py.
"""
import os
import re
import sys


def _owner():
    try:
        core = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "core")
        if core not in sys.path:
            sys.path.insert(0, core)
        import config
        return config.owner_name()
    except Exception:
        return "Owner"

INSTR_CAP = 12000

# chat-orders task files (bots/chat_orders.py RULES / OWNER_RULES): the ask sits in a section near the end
_END = (r"(?:\n\nCoordination with the other workers|\n\nOrder board \(|\n\nLessons learned|\n\nPermissions for |"
        r"\n\nLearning \(|\n\nTime now: |\Z)")
_DASH = re.compile(r"\n[^\n]{1,80}'s instruction \(from the dashboard\):\n(?:[^\n]{1,80} \(from the dashboard\): )?(.*?)" + _END, re.S)
_MSG = re.compile(r"\nMessage:\n(.*?)" + _END, re.S)
_FROM = re.compile(r"^From: (.+?)(?: in .*)?$", re.M)
# Teams mediator (bots/teams_mediator.py prompt / relay_context) and look-alikes (a Teams notes chat)
_Q = r'"""\n?(.*?)(?:\n?"""|\Z)'
_TEAMS = re.compile(r'New Teams message(?: in the group (.+?))? from (.+?) \(ask (t\d+)\):\s*\n' + _Q, re.S)
_CTX = re.compile(r'^Context for ask (t\d+) \(.*?\): new Teams message from (.+?):\s*\n' + _Q, re.S)
_ANYQ = re.compile(r'(?:message|ask|request) from ([^\n:()"]{1,60}?)(?: \([^)\n]*\))?:\s*\n' + _Q, re.S | re.I)
_FU = re.compile(r"^Follow-up from ([^:\n]{1,80}):\n?(.*)\Z", re.S)
_REL = re.compile(r"^Related message from ([^\n]{1,80}?) in ([^\n]*?) about a PR you already own\..*?:\n(.*)\Z", re.S)
_NOTE = re.compile(r"^Note from worker (ORDER-[0-9A-Za-z-]+) \([^)]*\): (.*)\Z", re.S)
_WRAP = re.compile(r"^(\(.*\)|It was posted in a NEW thread .*)$")
# 2026-12-10: a dashboard prompt that wraps the owner's words: 'My request: "<words>"' + a page / setup prompt
# (Configure with Claude, Set up with Claude, Update / install, remote machine setup). The quote ends at the
# closing '"' followed by a blank line (or the end).
_MYREQ = re.compile(r'^My request: "(.*?)"[ \t]*(?:\n\s*\n|\n?\Z)', re.S)


def my_request(text):
    """The owner's own words of a 'My request: "..."' prompt, else None."""
    m = _MYREQ.match((text or "").lstrip())
    return m.group(1).strip() if m else None
# a long prompt that is only instructions (no ask we can find): "You are ...", "Rules for workers ..."
_PROMPT = re.compile(r"^(You are (?:a |an |(?:[^\s']{1,40} ){0,3}?[^\s']{1,40}'s |working for |the )|Rules for workers|# ?Instructions)", re.I)


def _cap(t):
    t = t or ""
    return t if len(t) <= INSTR_CAP else t[:INSTR_CAP] + "\n... (%d more characters)" % (len(t) - INSTR_CAP)


def _clean_who(w):
    w = " ".join((w or "").split()).strip(" .")
    o = _owner().lower()
    lw = w.lower()
    return "" if lw in ("you", "me", "owner", "@owner", o, o.split(" ")[0] if o else "") else w


_FOREIGN = re.compile(r"\s*NOTE: earlier messages in this thread/DM were handled by worker \S+ on [^\n]{0,80}?'s .*?"
                      r"(?:do not redo finished work\.|\Z)", re.S)


def clean_ask(text):
    """The real ask without the hints chat-orders appends to it (the bots-moved-hosts NOTE); for a
    'My request: "..."' dashboard prompt only the quoted words (2026-12-10)."""
    mr = my_request(text)
    if mr is not None:
        return mr
    return _FOREIGN.sub("", text or "").strip()


def fold(text):
    t = (text or "").replace("\r\n", "\n")
    s = t.lstrip()
    if not s:
        return None
    out = lambda kind, who, body: {"kind": kind, "who": who, "text": clean_ask(body), "instr": _cap(t)}
    # 1. chat-orders follow-up: "Follow-up from X:" + optional "(Reply in thread ...)" line + blank + text
    m = _FU.match(s)
    if m:
        rest = m.group(2)
        lines = rest.split("\n")
        i = 0
        while i < len(lines) and not lines[i].strip():
            i += 1
        j = i
        while j < len(lines) and _WRAP.match(lines[j].strip()):
            j += 1
        body = "\n".join(lines[j:]) if j > i else "\n".join(lines[i:])
        return out("followup", _clean_who(m.group(1)), body)
    m = _REL.match(s)
    if m:
        return out("related", _clean_who(m.group(1)), m.group(3))
    m = _NOTE.match(s)
    if m:
        return out("note", m.group(1), m.group(2).split("\n", 1)[0])
    m = _CTX.match(s)
    if m:
        return out("context", _clean_who(m.group(2)), m.group(3))
    m = _TEAMS.search(s)
    if m:
        return out("teams", _clean_who(m.group(2)), m.group(4))
    # 1b. a dashboard prompt typed in as is: 'My request: "..."' + the page / setup prompt
    mr = my_request(s)
    if mr is not None:
        return out("prompt", "", mr)
    # 2. a chat-orders task prompt (the rules file): the Message / dashboard-instruction section
    if s.startswith("You are a background worker") or ("\nMessage:\n" in s and "\nFrom: " in s) \
            or "'s instruction (from the dashboard):\n" in s:
        m = _DASH.search(s)
        if m:
            mr = my_request(m.group(1))  # Configure / Set up with Claude: only the quoted words are the ask
            return out("task", "", mr if mr is not None else m.group(1))
        m = _MSG.search(s)
        if m:
            f = _FROM.search(s)
            return out("task", _clean_who(f.group(1)) if f else "", m.group(1))
        return out("task", "", "")  # the task rules without a findable ask: still the task prompt (folded)
    # 3. any other long instruction prompt: a triple-quoted message inside it, else all instructions
    if _PROMPT.match(s) and len(s) > 400:
        m = _ANYQ.search(s)
        if m:
            return out("teams" if "Teams" in s[:m.start() + 40] else "prompt", _clean_who(m.group(1)), m.group(2))
        return out("prompt", "", "")
    return None


def preview(text):
    """The real message of a prompt-like text (for one-line previews), else the text itself."""
    f = fold(text)
    return f["text"] if f and f["text"] else (text or "")
