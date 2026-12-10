"""Unit tests: the owner's own Teams notes chat (bots/teams_mediator.py, connections.json teams.notes_chat).
Everything Teams/executor-side is mocked; nothing is posted and no tmux is touched.
Run: python3 core/tests/test_teams_notes.py"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "core"))
sys.path.insert(0, os.path.join(ROOT, "bots"))
import teams_mediator as tm  # noqa: E402

NOTES = "48:notes"


def msg(i, text, me=True):
    return {"id": str(i), "content": text, "isFromMe": me, "sender": {"displayName": "Alex Owner" if me else "Kim"}}


class TeamsCall(unittest.TestCase):
    def test_success_false_is_an_error(self):
        outs = iter(['{"success": false, "error": "UNKNOWN"}', '{"success": false, "error": "UNKNOWN"}'])
        run = lambda *a, **k: mock.Mock(stdout=next(outs), stderr="")  # noqa: E731
        with mock.patch.object(tm.subprocess, "run", run), mock.patch.object(tm.time, "sleep", lambda s: None):
            with self.assertRaises(RuntimeError):
                tm.teams("thread", "--conversationId", NOTES)

    def test_retry_then_ok(self):
        outs = iter(['{"success": false}', '{"success": true, "messages": []}'])
        run = lambda *a, **k: mock.Mock(stdout=next(outs), stderr="")  # noqa: E731
        with mock.patch.object(tm.subprocess, "run", run), mock.patch.object(tm.time, "sleep", lambda s: None):
            self.assertEqual(tm.teams("thread")["messages"], [])


class NotesChat(unittest.TestCase):
    def setUp(self):
        self._p = [mock.patch.object(tm, "NOTES", NOTES), mock.patch.object(tm, "PEOPLE", {}),
                   mock.patch.object(tm, "GROUPS", {}), mock.patch.object(tm, "log", lambda *a: None),
                   mock.patch.object(tm, "jload", lambda p, d: d)]
        for p in self._p:
            p.start()
        self.sent = []

    def tearDown(self):
        for p in self._p:
            p.stop()

    def run_poll(self, st, msgs):
        delivered = []

        def deliver(st_, ckey, sender, space, ms, sim=False):
            delivered.append((ckey, sender, [tm.text_of(m) for m in ms]))
            return True
        with mock.patch.object(tm, "teams", lambda *a, **k: {"messages": msgs}), \
                mock.patch.object(tm, "deliver", deliver):
            tm.poll(st)
        return delivered

    def test_listed_only_when_configured(self):
        self.assertIn(("notes", NOTES, tm.OWNER_KEY, None), tm.convs({}))
        with mock.patch.object(tm, "NOTES", ""):
            self.assertEqual(tm.convs({}), [])

    def test_only_owner_cc_messages_are_asks(self):
        st = {}
        self.assertEqual(self.run_poll(st, [msg(1000, "old")]), [])  # first sight: history only
        tm.bot_said(st, "Earlier bot answer that happens to say cc hello")
        # Teams marks notes-chat messages isFromMe=false with the full display name: they still count as the owner's
        d = self.run_poll(st, [msg(1000, "old"), msg(2000, "just a note to self"), msg(3000, "cc  what is 2+2?"),
                               msg(4000, "cc and 3+3?", me=False),
                               msg(5000, "Earlier bot answer that happens to say cc hello")])
        self.assertEqual(d, [("notes", tm.OWNER_KEY, ["what is 2+2?", "and 3+3?"])])
        self.assertEqual(st["cursor"]["notes"], 5000)
        self.assertEqual(self.run_poll(st, [msg(5000, "x")]), [])  # nothing new

    def test_owner_gets_owner_profile_and_no_teammate_framing(self):
        with mock.patch.object(tm.safety, "profile", lambda n: {"permission": "acceptEdits" if n == "owner" else "default"}):
            self.assertTrue(tm.ctl(tm.OWNER_KEY).startswith("AGENT_PERMISSION=acceptEdits "))
        with mock.patch.object(tm.config, "rules_text", lambda ws: "RULES"), \
                mock.patch.object(tm.lessons, "prompt_block", lambda *a: ""), \
                mock.patch.object(tm.perms, "block", lambda *a: "PERMS-BLOCK"):
            p = tm.prompt("t1", tm.OWNER_KEY, None, "what is 2+2?", True)
        self.assertNotIn("teammate", p.split("How to answer")[0])
        self.assertNotIn("PERMS-BLOCK", p)
        self.assertIn("what is 2+2?", p)

    def test_deliver_posts_back_to_the_notes_chat(self):
        st = {}
        calls = []
        with mock.patch.object(tm, "ws_up", lambda: (True, "")), \
                mock.patch.object(tm, "ws", lambda c, t=0: (calls.append(c), (0, "stopped" if " status" in c else "OK"))[1]), \
                mock.patch.object(tm, "prompt", lambda *a: "P"):
            self.assertTrue(tm.deliver(st, "notes", tm.OWNER_KEY, None, [msg(1, "hi")]))
        a = list(st["asks"].values())[0]
        self.assertEqual(a["conv"], NOTES)
        self.assertEqual(a["key"], tm.OWNER_KEY)
        self.assertTrue(a["session"].endswith("notes"))

    def test_failed_post_keeps_the_ask_open(self):
        """A reply that could not be posted (network down) must not be dropped by the .done in the same round."""
        st = {"asks": {"t1": {"conv": NOTES, "who": "@owner", "session": "CLIENT-notes", "t": 9e12, "text": "q"}}}
        files = "\n@@t1-1.md\nanswer\n@@t1.done\n"
        fail = [True]

        def teams(*a, **k):
            if fail[0]:
                raise RuntimeError("fetch failed")
        rm = []
        with mock.patch.object(tm, "ws", lambda c, t=0: (rm.append(c), (0, files))[1]), \
                mock.patch.object(tm, "teams", teams), mock.patch.object(tm, "jsave", lambda *a: None), \
                mock.patch.object(tm, "jload", lambda p, d: d):
            tm.collect(st)
            self.assertIn("t1", st["asks"])
            self.assertFalse([c for c in rm if "rm -f" in c])
            fail[0] = False
            tm.collect(st)
        self.assertNotIn("t1", st["asks"])
        self.assertEqual(st["done"]["t1"]["sent"], 1)

    def test_unknown_sender_still_refused(self):
        with mock.patch.object(tm.access, "denied", lambda *a: None):
            self.assertTrue(tm.deliver({}, "x", "stranger", None, [msg(1, "hi", me=False)]))


if __name__ == "__main__":
    unittest.main(verbosity=1)
