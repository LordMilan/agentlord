"""core/teams_quote.py: a Teams reply-with-quote is split into (reply, quoted text, quoted author); the Teams mediator
recognises its own posts that start with a Markdown link. Fictional people only. Run: python3 core/tests/test_teams_quote.py"""
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "core"), os.path.join(ROOT, "bots")]
import teams_quote as tq  # noqa: E402

ok = 0


def check(cond, what):
    global ok
    assert cond, what
    ok += 1


mine = ('Hi Alex, a quick ask when you are free, before the R9 release on Friday. Jira now has two new link '
        'types: "backfills / is backfilled by": a Task with an ad hoc script that backfills or fixes data')
earlier = [("Sam", "older message"), ("Sam", mine)]
# the quote preview has a bullet the stored copy does not have
t = ('Display Name Hi Alex, a quick ask when you are free, before the R9 release on Friday. Jira now has two new '
     'link types: \u2022"backfills / is backfilled by": a Task with an ad hoc script that backfills or fixes\u2026 '
     'why are you asking about page count')
r, q, a = tq.split(t, earlier)
check(r == "why are you asking about page count", "bullet in the quote: reply split off (%r)" % r)
check(a == "Sam" and q.startswith("Hi Alex"), "bullet in the quote: quoted message found")
r, q, a = tq.split("Sam Example " + mine[:80] + "\u2026 ok done", earlier)
check(r == "ok done" and a == "Sam", "plain quote")
r, q, a = tq.split("just a normal message\u2026 with an ellipsis", earlier)
check(q is None and r == "just a normal message\u2026 with an ellipsis", "no matching quote: unchanged")

try:
    import teams_mediator as M  # noqa: E402
except SystemExit:
    M = None
if M is not None:
    posted = M._norm("[TICKET-12](https://tracker.example.com/browse/TICKET-12) is deployed, please check")
    check(posted == M._norm("TICKET-12 is deployed, please check"), "a Markdown link compares by its label")
    check(M._norm("see [docs](https://example.com/x)") == "see docs", "link URL dropped")
print("test_teams_quote: %d checks OK" % ok)
