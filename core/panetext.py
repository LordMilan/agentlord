"""Plain text of a Claude Code tmux pane (2026-12-10).

Claude Code shows a grey prompt SUGGESTION in its input box ("❯ yes, check the current state"): dim text (SGR 2)
that nobody typed. Plain `capture-pane -p` cannot tell it from real unsent input, so callers capture with `-e`
and pass the result through plain(): every escape is removed and the dim text after the ❯ prompt is dropped.
Standard library only; no tmux calls here."""
import re

ANSI_RE = re.compile(r"\x1b\[[0-9;:?<>=]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][A-Za-z0-9]|\x1b[=>78DEHM]")
_DIM_RE = re.compile(r"\x1b\[2m.*?(?=\x1b\[(?:0|22)?m|$)")


def drop_suggestion(line):
    """One raw (escaped) pane line: the dim suggestion after the ❯ prompt removed; any other line unchanged."""
    if "❯" not in line or "\x1b[2m" not in line:
        return line
    if not re.match(r"^\s*❯", ANSI_RE.sub("", line)):
        return line
    return _DIM_RE.sub("", line)


def plain(text):
    t = (text or "").replace("\r", "")
    if "\x1b[2m" in t:
        t = "\n".join(drop_suggestion(l) for l in t.split("\n"))
    return ANSI_RE.sub("", t)
