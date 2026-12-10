"""Teams "reply with quote" (2026-12-07): the msteams CLI flattens the quote into the text as
"<author or 'Display Name'> <first ~150 chars of the quoted message>… <the reply>". split() finds the quoted
message among the earlier ones and returns (reply, quoted_text, quoted_author) or (text, None, None)."""
import re


def _n(t):
    return re.sub(r"\s+", " ", t or "").strip()


def split(text, earlier):
    """earlier: [(author, text)] of messages before this one (any order)."""
    t = _n(text)
    m = re.match(r"^(.{0,60}?)\s(.+?)…\s*(.*)$", t, re.S)
    if not m:
        return text, None, None
    head, frag, reply = m.group(1), _n(m.group(2)), m.group(3).strip()
    if len(frag) < 12:
        return text, None, None
    for author, body in earlier:
        b = _n(body)
        # the fragment is the start of that message (Teams cuts it with "…"); the head is the author or "Display Name"
        for cut in range(0, 70):
            f = _n((head + " " + frag)[cut:])
            if len(f) >= 12 and b.startswith(f):
                return reply, b, author
        if b.startswith(frag):
            return reply, b, author
    return text, None, None
