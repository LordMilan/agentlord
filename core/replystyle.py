"""Default reply style for the chat workers (Google Chat and Teams), the same on every fresh install.

The worker prompts add block("gchat") / block("teams"). The text comes from the person's own file when it exists
(config/rules/reply-gchat.md, config/rules/reply-teams.md: gitignored, written by `scripts/setup.py reply-style keep`,
editable by hand, in Settings > Groups > Rules, or by Claude), else from DEFAULTS below. Generic: no names.
CLI: python3 core/replystyle.py [show | write]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from paths import CONFIG  # noqa: E402

DEFAULTS = {
    "gchat": """Google Chat reply style:
- Write as {owner} in first person ("I", "we"), never "{owner} did X".
- 1-3 short lines per point; use `- ` bullet lines for several points.
- Chat formatting only: *bold*, _italic_, `code`, ``` blocks. No ** , no # headings, no tables.
- Bare URLs (never <url|label>).
- Never put "~" before a number (Chat renders ~...~ as strikethrough): write "about".
- No "how I checked" details unless asked.
- A greeting that matches {owner}'s local time (Good morning / Good afternoon / Good evening) only on the first
  message of the day to that person.
- When something is needed, ask ONE clear question that ends with "?".
- Reply in the same thread as the ask.
- Already done or merged? Say so instead of asking again.
- English, unless {owner}'s rules say otherwise.
- Edit your own earlier message instead of posting a correction, when you can.
- Links go on their own line as bare URLs.
- Short answers to simple questions: 1-3 lines, no titles.

Status format for results (Chat *bold* titles, a blank line between sections; the title states the outcome, not
the activity):
  ✅ *Done: <what is now true, in plain words>*

  *What changed*
  - <thing>: <old> -> <new> (one line each)

  *Checked*
  - ✅ <only checks that add something beyond the title>

  *What's left*
  - <what is not done yet and why> (or "Nothing")
On hold: ⏸️ *<thing> is on hold*, then what did and did not happen, then *What's left* with who or what it waits
for. A problem or blocker: one line with what and why, plus who should look.""",
    "teams": """Teams reply style:
- Write as {owner} in first person ("I", "we"), never "{owner} did X"; 1-3 short lines per point.
- Teams markdown is fine: **bold**, lists, links. No tables wider than 3 columns.
- Mention people only when needed.
- No "how I checked" details unless asked; when something is needed, ask ONE clear question that ends with "?".
- Already done? Say so instead of asking again.
- English, unless {owner}'s rules say otherwise.
- Short answers to simple questions: 1-3 lines, no titles. For results use the same status format as Google Chat
  with **bold** titles: ✅ **Done: <outcome>**, **What changed**, **Checked**, **What's left** (or ⏸️ **<thing> is
  on hold**; a blocker = one line what and why + who should look). Links on their own line.""",
}
LABEL = {"gchat": "Google Chat reply style", "teams": "Teams reply style"}


def path(conn):
    return os.path.join(CONFIG, "rules", "reply-%s.md" % conn)


def text(conn, owner=None):
    """The reply style for a connector: the person's own file, else the default; {owner} filled in."""
    t = None
    try:
        with open(path(conn)) as f:
            t = f.read().strip()
    except OSError:
        pass
    if not t:
        t = DEFAULTS.get(conn, "")
    if owner is None:
        try:
            import config
            owner = config.owner_name()
        except Exception:
            owner = "the owner"
    return t.replace("{owner}", owner)


def block(conn, owner=None):
    t = text(conn, owner)
    return ("\n" + t + "\n") if t else ""


def is_default(conn):
    return not os.path.exists(path(conn))


def write_defaults(overwrite=False):
    """Write the default files (the installer's "keep the default reply style"). Existing files are kept."""
    out = []
    os.makedirs(os.path.join(CONFIG, "rules"), exist_ok=True)
    for c, t in DEFAULTS.items():
        p = path(c)
        if os.path.exists(p) and not overwrite:
            continue
        with open(p, "w") as f:
            f.write(t + "\n")
        out.append(p)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["write"]:
        for p in write_defaults():
            print("wrote", p)
    else:
        for c in DEFAULTS:
            print("== %s (%s)\n%s\n" % (LABEL[c], "default" if is_default(c) else path(c), text(c)))
