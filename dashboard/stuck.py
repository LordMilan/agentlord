"""Stuck-screen detector (2026-12-10): a Claude Code worker in tmux that waits on ANY interactive screen.

detect(pane_text) -> None, or
  {kind, title, text, options: [{label, key | text, desc?}], free_text, free: {mode, key?}, hint, sig}

kind: permission | trust | bypass | api_key | login | usage | context | compact | question | plan | resume | model |
      enter | yesno | menu
option.key  = tmux key tokens, space separated (KEYS below): a digit for numbered menus, "Down Down Enter" for arrow
              menus, y / n, Enter, Escape.
option.alt  = (optional) the other way to pick the same row (digit <-> arrows), sent ONCE by the dashboard when the
              screen did not change after option.key (2026-12-10)
option.text = a line typed into the prompt box (only for inline cases: "/compact", "/model", "continue").
free.mode   = row (press free.key to focus the menu's text row, then type, Enter) | esc (Escape, then a normal message)
              | prompt (a normal message into the box)

Two screen shapes:
  dialog  the input box is gone; the dialog sits under the last ─── separator (permission, trust, pickers ...)
  inline  the input box is there; the turn ended with an error that needs the owner (login expired, usage limit,
          context full, compaction stopped). Only the lines after the last submitted prompt count, never history.
The pane may be captured with escapes (tmux capture-pane -e): they are stripped first.
Login: the dashboard never handles credentials; the card explains the existing /login flow instead.
"""
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "core"))
import panetext as _panetext  # noqa: E402

ANSI_RE = re.compile(r"\x1b\[[0-9;:?<>=]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][A-Za-z0-9]|\x1b[=>78DEHM]")
SEP_RE = re.compile(r"^\s*─{20,}\s*$")
DASH_RE = re.compile(r"^\s*[╌┄-]{20,}\s*$")
NUM_RE = re.compile(r"^(\s*)(❯\s*)?(\d{1,2})\.\s+(.*?)\s*$")
SPIN_RE = re.compile(r"^\s*[✻✽✶✢·*]\s+\S.*…\s*\(\d+")
HINT_RE = re.compile(r"(?i)enter to (?:confirm|select|resume|save|continue|submit)|esc to (?:cancel|close|go back|exit)|"
                     r"↑/↓ to navigate|to navigate|space to (?:toggle|preview)|tab to amend")
KEYS = {"1", "2", "3", "4", "5", "6", "7", "8", "9", "Enter", "Escape", "Up", "Down", "Left", "Right", "Tab", "BTab",
        "Space", "y", "n"}
TEXTS = {"/compact", "/model", "continue"}

LOGIN_RE = re.compile(r"Login expired|Please run /login|Run /login|Invalid API key|OAuth token (?:has )?expired|"
                      r"authentication_error|authentication_failed|Not logged in|API Error: 401|Invalid bearer token", re.I)
USAGE_RE = re.compile(r"hit your (?:\w+[ -])?limit|usage limit (?:reached|exceeded)|limit (?:will )?resets? (?:at|in)|"
                      r"rate_limit_error|You've reached your|out of (?:extra )?usage|Opus limit reached", re.I)
CONTEXT_RE = re.compile(r"Context limit reached|Prompt is too long|Error during compaction|Conversation too long|"
                        r"exceeds? the context window|context window (?:is )?(?:full|exceeded)", re.I)
ENTER_RE = re.compile(r"(?i)press enter to continue|press enter to (?:retry|exit|restart)|hit enter to continue")
YESNO_RE = re.compile(r"(?:\((?:y/n|Y/n|y/N|yes/no)\)|\[(?:y/n|Y/n|y/N)\])\s*[?:]?\s*$")
PERM_RE = re.compile(r"Do you want to (?:proceed|make this edit|make these edits|create|allow|run|delete|overwrite|fetch|"
                     r"use|write|apply|execute|read|access|connect|approve)\b[^?]*\?")

# a plain shell prompt / our run scripts' "Claude exited (N)." at the bottom: Claude is gone, any dialog text above it is
# only what it printed before it exited (2026-12-10: the bypass warning stayed on screen after "No, exit")
SHELL_RE = re.compile(r"[\w.-]+@[\w.-]+:[^\n]*[$#]\s*$|^\s*(?:bash|sh|zsh)-[\d.]+[$#]\s*$|^\s*[$#%]\s*$")
EXITED_RE = re.compile(r"^\s*Claude exited \(\-?\d+\)\.?\s*$")

LOGIN_HOW = ("This session's Claude login is gone. Sign in with the usual /login flow: send /login to the Telegram bot, open "
             "the link it sends, then send /code XXXX there. It signs the whole account in again (every session on it). "
             "The dashboard never sees the password or the code. Then press Retry here.")


def strip(text):
    """Plain pane text; Claude Code's grey prompt suggestion after ❯ is dropped (core/panetext.py, 2026-12-10)."""
    return _panetext.plain(text)


def _nav(cur, to):
    if cur is None or cur == to:
        return "Enter"
    return " ".join(["Down" if to > cur else "Up"] * abs(to - cur) + ["Enter"])


def _clean_label(s):
    s = re.sub(r"^\[[ ✔xX]\]\s*", "", s.strip())
    s = re.sub(r"\s+✔$", "", s)
    return s.strip()


def _split_desc(s):
    """'Default (recommended) ✔  Use the default model ...' -> ('Default (recommended)', 'Use the default ...')."""
    parts = re.split(r"\s{2,}|\s+·\s+", s.strip(), maxsplit=1)
    lab = _clean_label(parts[0]).rstrip(" ✔")
    return lab, (parts[1].strip() if len(parts) > 1 else "")


def _numbered(region):
    """Numbered menu rows: [{n, label, raw, desc, cur}] (continuation lines become desc)."""
    rows = []
    for l in region:
        m = NUM_RE.match(l)
        if m:
            rows.append({"n": int(m.group(3)), "raw": m.group(4), "cur": bool(m.group(2)), "desc": [],
                         "ind": len(m.group(1)) + (len(m.group(2)) if m.group(2) else 0)})
        elif rows and l.strip() and not HINT_RE.search(l) and len(l) - len(l.lstrip()) > rows[-1]["ind"]:
            if not re.match(r"^\s*Next\s*$", l):
                rows[-1]["desc"].append(l.strip())
        elif rows and l.strip():
            if not re.match(r"^\s*(?:❯\s*)?Next\s*$", l):
                break
    # keep only one consecutive run starting at 1
    out, want = [], 1
    for r in rows:
        if r["n"] != want:
            if out:
                break
            continue
        out.append(r)
        want += 1
    return out if len(out) >= 2 else []


def _arrow(region):
    """Unnumbered arrow menu rows around the ❯ cursor: ([labels], cursor index)."""
    ci = next((i for i, l in enumerate(region) if re.match(r"^\s*❯\s+\S", l) and not NUM_RE.match(l)), None)
    if ci is None:
        return [], None
    l = region[ci]
    m = re.match(r"^(\s*)❯(\s+)(✔\s+)?(.*)$", l)
    tc = len(m.group(1)) + 1 + len(m.group(2)) + (len(m.group(3)) if m.group(3) else 0)
    tcs = {tc, len(m.group(1)) + 1 + len(m.group(2))}

    def is_row(x):
        if not x.strip() or HINT_RE.search(x):
            return False
        ind = len(x) - len(x.lstrip())
        return ind in tcs or re.match(r"^\s*❯\s", x) is not None

    lo = ci
    while lo - 1 >= 0 and is_row(region[lo - 1]):
        lo -= 1
    hi = ci
    while hi + 1 < len(region) and is_row(region[hi + 1]):
        hi += 1
    labels = [_clean_label(re.sub(r"^\s*❯\s+", "", x).lstrip("✔ ").strip()) for x in region[lo:hi + 1]]
    return labels, ci - lo


def _texty(l):
    """A line of words (not the ASCII-art logo, a diff ruler or a code-frame border)."""
    t = l.replace(" ", "")
    return bool(t) and sum(ch.isalnum() for ch in t) >= 0.5 * len(t)


def _sig(d):
    raw = "|".join([d["kind"], d["title"], d["text"][:400]] + [o["label"] + ("+" if o.get("on") else "") for o in d["options"]])
    return hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()[:12]


def _mk(kind, title, text, options, free_text=False, free=None, hint="", extra=None):
    d = {"kind": kind, "title": title.strip()[:160], "text": "\n".join(x for x in text.strip().splitlines())[:1500],
         "options": options[:12], "free_text": bool(free_text), "free": free or None, "hint": hint.strip()[:200]}
    if extra:
        d.update(extra)
    d["sig"] = _sig(d)
    return d


def _busy(status, footer):
    return any(SPIN_RE.match(l) for l in status) or any("esc to int" in l for l in footer) or \
        any("esc to int" in l and l.lstrip()[:1] in "✻✽✶✢·*" for l in status)


def _box(lines):
    """(top separator, bottom separator) of the prompt input box at the bottom of the pane, else None."""
    seps = [i for i, l in enumerate(lines) if SEP_RE.match(l)]
    for i in reversed(seps):
        if i + 1 < len(lines) and lines[i + 1].lstrip().startswith("❯"):
            j = next((k for k in seps if i + 1 < k <= i + 8), None)
            if j is not None and len(lines) - 1 - j <= 6:
                return i, j
    return None


def _opts_from_rows(rows, esc=True, skip=()):
    opts = []
    cur = next((k for k, r in enumerate(rows) if r["cur"]), 0)
    for k, r in enumerate(rows):
        lab, d2 = _split_desc(r["raw"])
        if any(s in lab for s in skip):
            continue
        o = {"label": lab, "key": str(r["n"]) if r["n"] <= 9 else _nav(cur, k)}
        if r["n"] <= 9:
            o["alt"] = _nav(cur, k)  # tried once when the digit did not change the screen
        desc = " ".join([d2] + r["desc"]).strip()
        if desc:
            o["desc"] = desc[:200]
        opts.append(o)
    if esc:
        opts.append({"label": "Cancel", "key": "Escape", "desc": "cancel"})
    return opts


def _inline(lines, box):
    i, j = box
    footer = lines[j + 1:]
    if _busy(lines[max(0, i - 12):i], footer):
        return None
    k = max([x for x in range(i) if re.match(r"^❯(\s|$)", lines[x])] or [-1])
    region = lines[k + 1:i] if k >= 0 else lines[max(0, i - 20):i]
    region = [l for l in region if l.strip()]
    rtext, ftext = "\n".join(region), "\n".join(footer)

    def hit_line(rx):
        return next((re.sub(r"^\s*[●⎿]\s*", "", l).strip() for l in region if rx.search(l)), "")
    if LOGIN_RE.search(rtext) or re.search(r"Not logged in", ftext):
        line = hit_line(LOGIN_RE) or "Not logged in · Run /login"
        return _mk("login", "Claude is signed out", line, [{"label": "Retry", "text": "continue",
                                                             "desc": "after you signed in with /login"}],
                   False, None, extra={"login": {"how": LOGIN_HOW}})
    if USAGE_RE.search(rtext):
        return _mk("usage", "Usage limit reached", "\n".join(re.sub(r"^\s*[●⎿]\s*", "", l).strip() for l in region
                                                              if not l.lstrip().startswith("✻"))[:600],
                   [{"label": "Switch model", "text": "/model", "desc": "opens the model picker"},
                    {"label": "Continue", "text": "continue", "desc": "try again (after the reset)"}],
                   True, {"mode": "prompt"})
    if CONTEXT_RE.search(rtext):
        return _mk("context", "Context is full", hit_line(CONTEXT_RE),
                   [{"label": "Compact", "text": "/compact", "desc": "summarise the conversation, then go on"},
                    {"label": "Continue", "text": "continue"}], True, {"mode": "prompt"})
    ci = next((x for x, l in enumerate(region) if "Conversation compacted" in l), None)
    if ci is not None and "while idle" not in rtext and \
            not any(l.startswith("●") for l in region[ci + 1:]):
        return _mk("compact", "Conversation was compacted and Claude stopped",
                   "Claude compacted its context and is waiting at the prompt.",
                   [{"label": "Continue", "text": "continue", "desc": "tell Claude to carry on"}], True, {"mode": "prompt"})
    return _simple(region)


def _simple(region):
    tail = [re.sub(r"^\s*[●⎿]\s*", "", l).rstrip() for l in region if l.strip() and not re.match(r"^\s*❯\s", l)][-6:]
    t = "\n".join(tail)
    m = ENTER_RE.search(t)
    if m:
        return _mk("enter", "Press Enter to continue", "\n".join(l.strip() for l in tail if l.strip())[:600],
                   [{"label": "Press Enter", "key": "Enter"}])
    if tail and YESNO_RE.search(tail[-1]):
        q = tail[-1].strip()
        return _mk("yesno", q, "\n".join(l.strip() for l in tail[:-1]),
                   [{"label": "Yes", "key": "y"}, {"label": "No", "key": "n"}])
    return None


def _dialog(lines):
    tail = [l for l in lines if l.strip()][-6:]
    if tail and (SHELL_RE.search(tail[-1]) or any(EXITED_RE.match(l) for l in tail)):
        return None  # Claude is not running in this pane any more: nothing to answer
    seps = [i for i, l in enumerate(lines) if SEP_RE.match(l)]
    last = seps[-1] if seps else None
    region = lines[last + 1:] if last is not None else lines[-30:]
    ctx = []
    if len(seps) >= 2 and sum(1 for l in lines[seps[-2] + 1:last] if l.strip()) <= 30:
        mid = lines[seps[-2] + 1:last]
        if not any(l.startswith("●") or re.match(r"^❯\s", l) for l in mid):
            ctx = mid
    region = [l for l in region]
    nb = [l for l in region if l.strip()]
    if not nb:
        return None
    allt = "\n".join(ctx + region)
    hint = next((l.strip() for l in reversed(nb[-3:]) if HINT_RE.search(l)), "")
    body = [l.strip() for l in region if l.strip() and not DASH_RE.match(l) and not HINT_RE.search(l)]

    # ---- login screens (picker / OAuth link): explain, offer only Esc ----
    if re.search(r"Select login method|Paste code here|oauth/authorize|Browser didn't open", allt):
        return _mk("login", "Claude wants a sign-in", "The session opened Claude's own login screen.",
                   [{"label": "Cancel", "key": "Escape", "desc": "close the login screen"}], extra={"login": {"how": LOGIN_HOW}},
                   hint=hint)
    rows = _numbered(region)
    labels, cur = ([], None) if rows else _arrow(region)

    def arrow_opts(esc=True):
        o = [{"label": lab, "key": _nav(cur, k), "alt": str(k + 1)} if k < 9 else {"label": lab, "key": _nav(cur, k)}
             for k, lab in enumerate(labels)]
        if esc and re.search(r"(?i)esc to", hint):
            o.append({"label": "Cancel", "key": "Escape", "desc": "cancel"})
        return o
    if "Detected a custom API key" in allt:
        txt = "\n".join(l for l in body if not re.match(r"^❯?\s*(Yes|No)\b", l.lstrip("❯ ")))
        return _mk("api_key", "Use the API key from the environment?", txt, arrow_opts(), hint=hint)
    if re.search(r"trust this folder|Do you trust the files|one you trust\?", allt):
        txt = "\n".join(l for l in body if l not in labels and not l.startswith("❯"))
        return _mk("trust", "Trust this folder?", txt, arrow_opts() if labels else _opts_from_rows(rows), hint=hint)
    if re.search(r"Bypass Permissions mode", allt) and (labels or rows):
        # 2.1.341 draws it as an arrow menu (digits do nothing there, checked live); a numbered variant gets digits
        txt = "\n".join(l for l in body[:4] if not NUM_RE.match(l) and not l.startswith("❯") and l not in labels)
        return _mk("bypass", "Accept Bypass Permissions mode?", txt,
                   arrow_opts() if labels else _opts_from_rows(rows, esc=bool(re.search(r"(?i)esc to", hint))), hint=hint)
    # ---- AskUserQuestion picker ----
    if re.search(r"Type something else|←/→ to switch", allt) and rows:
        multi = any(re.match(r"^\[[ ✔xX]\]", r["raw"]) for r in rows) or "space to toggle" in hint
        free_row = next((r for r in rows if "Type something else" in r["raw"]), None)
        real = [r for r in rows if r is not free_row]
        q = next((l for l in body if l.endswith("?") and not NUM_RE.match(l)), "") or \
            next((l for l in body if not NUM_RE.match(l)), "Claude is asking")
        tabs = next((l for l in body if re.search(r"\s{2,}Submit$", l)), "")
        cidx = next((k for k, r in enumerate(rows) if r["cur"]), 0)
        opts = []
        for k, r in enumerate(real):
            lab, d2 = _split_desc(r["raw"])
            ri = rows.index(r)
            o = {"label": lab, "key": (_nav(cidx, ri).replace("Enter", "Space") if multi else str(r["n"]))}
            if " ".join([d2] + r["desc"]).strip():
                o["desc"] = " ".join([d2] + r["desc"]).strip()[:200]
            if multi and re.match(r"^\[[✔xX]\]", r["raw"]):
                o["on"] = True
            opts.append(o)
        if multi:
            nxt = len(rows)  # the "Next" row sits right after the last numbered row
            opts.append({"label": "Next", "key": _nav(cidx, nxt), "desc": "done ticking: go on"})
        opts.append({"label": "Cancel", "key": "Escape", "desc": "decline to answer"})
        free = None
        if free_row:
            fi = rows.index(free_row)
            free = {"mode": "row", "key": str(free_row["n"]) if not multi and free_row["n"] <= 9 else _nav(cidx, fi).replace(" Enter", "")}
        return _mk("question", q, ("Questions: " + re.sub(r"\s{2,}", " · ", tabs)) if tabs else "", opts, bool(free_row),
                   free, hint, extra={"multi": multi})
    # ---- plan approval ----
    if re.search(r"Would you like to proceed\?", allt) and (re.search(r"(?i)plan", allt) or
                                                             re.search(r"Tell Claude what to change", allt)) and rows:
        free_row = next((r for r in rows if re.search(r"(?i)tell claude what to change|keep planning", r["raw"])), None)
        plan = [l.strip() for l in ctx if l.strip() and not DASH_RE.match(l)]
        opts = _opts_from_rows([r for r in rows if r is not free_row])
        return _mk("plan", "Approve Claude's plan?", "\n".join(plan[:14]), opts, bool(free_row),
                   {"mode": "row", "key": str(free_row["n"])} if free_row else None, hint)
    # ---- permission ----
    pm = PERM_RE.search(allt)
    if pm and rows:
        head = body[0] if body and not PERM_RE.search(body[0]) else "Permission"
        qi = next((x for x, l in enumerate(body) if PERM_RE.search(l)), len(body))
        detail = [l for l in body[1:qi]]
        free_row = next((r for r in rows if re.search(r"(?i)tell claude what to do differently", r["raw"])), None)
        opts = _opts_from_rows(rows)
        return _mk("permission", "Permission: " + head, "\n".join(detail[:12] + [pm.group(0)]), opts, True,
                   {"mode": "esc"}, hint)
    # ---- pickers ----
    if re.search(r"^\s*Resume session\s*$", allt, re.M):
        items, ci = [], None
        start = next((x for x, l in enumerate(region) if "type to search" in l), 0)
        for x in range(start + 1, len(region) - 1):
            l, nxt = region[x], region[x + 1]
            if l.strip() and re.search(r"\bago\b", nxt) and not re.search(r"\bago\b", l):
                if l.lstrip().startswith("❯"):
                    ci = len(items)
                items.append(re.sub(r"^\s*❯\s*", "", l).strip())
        opts = [{"label": t, "key": _nav(ci or 0, k)} for k, t in enumerate(items[:10])]
        opts.append({"label": "Cancel", "key": "Escape", "desc": "close the picker"})
        return _mk("resume", "Pick a session to resume", "No sessions here." if not items else "", opts, hint=hint)
    if re.search(r"^\s*Select model\s*$", allt, re.M) and rows:
        return _mk("model", "Pick a model", "\n".join(l for l in body[1:3] if not NUM_RE.match(l)),
                   _opts_from_rows(rows), hint=hint)
    if USAGE_RE.search(allt) and (rows or labels):
        q = next((l for l in body if USAGE_RE.search(l)), "Usage limit reached")
        return _mk("usage", "Usage limit reached", q, _opts_from_rows(rows) if rows else arrow_opts(), hint=hint)
    if CONTEXT_RE.search(allt) and (rows or labels):
        q = next((l for l in body if CONTEXT_RE.search(l)), "")
        return _mk("context", "Context is full", q, _opts_from_rows(rows) if rows else arrow_opts(), hint=hint)
    s = _simple(region)
    if s:
        return s
    # ---- any other menu ----
    lead = next((l for l in body if re.match(r"(?i)^(choose|select|pick)\b", l)), "")
    if (rows and (hint or any(r["cur"] for r in rows))) or (labels and len(labels) >= 2 and hint) or \
            (labels and len(labels) >= 3 and lead):
        q = next((l for l in reversed(body) if l.endswith(("?", ":")) and not NUM_RE.match(l) and l not in labels), "")
        title = q or lead or next((l for l in body if not NUM_RE.match(l) and not l.startswith("❯") and l not in labels), "Claude is waiting")
        txt = "\n".join(l for l in body if l != title and not NUM_RE.match(l) and not l.startswith("❯") and l not in labels
                        and _texty(l))
        return _mk("menu", title, txt[:600], _opts_from_rows(rows, esc=bool(re.search(r"(?i)esc to", hint)))
                   if rows else arrow_opts(), hint=hint)
    return None


def detect(text):
    """The stuck screen in this pane capture (plain or with escapes), else None. Pure."""
    lines = [l.rstrip() for l in strip(text).split("\n")]
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return None
    lines = lines[-70:]
    box = _box(lines)
    if box is not None:
        return _inline(lines, box)
    return _dialog(lines)


def valid_keys(key):
    toks = str(key or "").split()
    return bool(toks) and len(toks) <= 16 and all(t in KEYS for t in toks)
