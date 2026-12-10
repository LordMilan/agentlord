"""Unit tests: the worker Directory block (core/directory.py), its wiring in bots/chat_orders.py and the Teams
<ask>.to-<key>-<n>.md sends in bots/teams_mediator.py. Fictional fixtures in a temp config only; never touches tmux,
Chat or Teams. Run: python3 core/tests/test_directory.py"""
import ast
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
CORE = os.path.dirname(HERE)
ROOT = os.path.dirname(CORE)
sys.path.insert(0, CORE)
import config  # noqa: E402
import directory  # noqa: E402

CONV = "19:fict-0000-zed_fict-1111-owner.unq.gbl.spaces"


def _w(root, rel, data):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        json.dump(data, f)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = t = tempfile.mkdtemp(prefix="dir-test-")
        _w(t, "config/owner.json", {"name": "Alex Morgan", "timezone": "UTC"})
        _w(t, "config/people.json", {"people": {
            "zora": {"name": "Zora Fictional", "user": "users/9001", "dm": "spaces/ZoraDM01"},
            "quill": {"name": "Quill Testperson", "user": "users/9002", "dm": "spaces/QuillDM2"}},
            "chat_orders": {"spaces": {}, "senders": ["zora", "quill"], "dms": ["zora", "quill"]}})
        _w(t, "config/workspaces.json", {"workspaces": {
            "work": {"label": "WORK", "connection": "gchat"},
            "client": {"label": "CLIENT", "connection": "teams", "people": {
                "zed": {"name": "Zed Teamsfolk", "email": "zed@example.com"},
                "newbie": {"name": "Newbie Noconv", "email": "newbie@example.com"},
                "grp": {"name": "Some Teams group", "email": ""}}}}})
        _w(t, "run/teams-mediator.json", {"conv": {"zed": CONV}, "lastmsg": {"zed": "2026-12-10T09:00:00.0000000Z"}})
        _w(t, "chat-orders-replies.json", {"people": {"Zora Fictional": {"dm": True, "group": False}}})
        _w(t, "orders/archive.json", {"ORDER-0001": {"sender": "Quill Testperson", "last": "2026-12-10T10:00:00Z"}})
        _w(t, "orders/board.json", {})
        cfg = os.path.join(t, "config")
        self._p = [mock.patch.object(directory, "ROOT", t), mock.patch.object(config, "CONFIG", cfg),
                   mock.patch.object(config, "LOCAL", os.path.join(cfg, "local"))]
        for p in self._p:
            p.start()

    def tearDown(self):
        for p in self._p:
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)


class Block(Base):
    def test_contains_teams_conv_and_chat_dm(self):
        b = directory.block("owner")
        self.assertIn("DIRECTORY", b)
        self.assertIn("Alex Morgan", b)
        zed = [ln for ln in b.splitlines() if ln.startswith("- Zed Teamsfolk")][0]
        self.assertIn(CONV, zed)
        self.assertIn("CLIENT", zed)
        zora = [ln for ln in b.splitlines() if ln.startswith("- Zora Fictional")][0]
        self.assertIn("spaces/ZoraDM01", zora)
        self.assertIn("users/9001", zora)
        self.assertIn("WORK", zora)
        self.assertIn("DM on, spaces off", zora)
        self.assertIn("not known yet (newbie@example.com)", b)  # Teams person without a 1:1 id
        self.assertNotIn("Some Teams group", b)  # no id at all: skipped

    def test_most_recent_first(self):
        names = [ln.split(" | ")[0][2:] for ln in directory.block("teammate").splitlines()
                 if ln.startswith("- ") and " | " in ln]
        self.assertEqual(names[:2], ["Quill Testperson", "Zed Teamsfolk"])

    def test_cap(self):
        many = {"p%03d" % i: {"name": "Person %03d" % i, "user": "users/%d" % i, "dm": "spaces/D%d" % i} for i in range(120)}
        _w(self.tmp, "config/people.json", {"people": many})
        b = directory.block("teammate")
        self.assertLessEqual(len(b.strip().splitlines()), directory.CAP)
        self.assertIn("more: python3", b)

    def test_absent_for_sandboxed_and_empty_config(self):
        self.assertEqual(directory.block("sandboxed"), "")
        for f in ("config/people.json", "config/workspaces.json", "run/teams-mediator.json"):
            os.remove(os.path.join(self.tmp, f))
        self.assertEqual(directory.block("teammate"), "")

    def test_teams_block_teams_people_only(self):
        b = directory.teams_block("/out", "t7")
        self.assertIn("Zed Teamsfolk [zed]", b)
        self.assertIn("Newbie Noconv [newbie] (no 1:1 chat known yet)", b)
        self.assertNotIn("Zora", b)
        self.assertIn("/out/t7.to-<key>-<n>.md", b)

    def test_wiring(self):
        with open(os.path.join(ROOT, "bots", "chat_orders.py")) as f:
            src = f.read()
        calls = {}
        for fn in ast.walk(ast.parse(src)):
            if isinstance(fn, ast.FunctionDef):
                calls[fn.name] = [a.args[0].value for a in ast.walk(fn) if isinstance(a, ast.Call)
                                  and getattr(a.func, "id", "") == "directory_text" and a.args
                                  and isinstance(a.args[0], ast.Constant)]
        self.assertEqual(calls.get("handle"), ["teammate"])
        self.assertEqual(calls.get("start_owner_worker"), ["owner"])


class TeamsMediator(Base):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(ROOT, "bots"))
        try:
            import teams_mediator
        except (Exception, SystemExit) as e:
            raise unittest.SkipTest("teams_mediator not importable: %s" % e)
        cls.tm = teams_mediator

    def run_to(self, a, files, st, teams_fn):
        rm, tgs = [], []
        with mock.patch.object(self.tm, "teams", teams_fn), \
                mock.patch.object(self.tm, "ws", lambda c, t=0: rm.append(c) or (0, "")), \
                mock.patch.object(self.tm, "tg", lambda x: tgs.append(x)), \
                mock.patch.object(self.tm, "log", lambda *x: None), \
                mock.patch.object(self.tm, "PEOPLE", {"zed": {"email": "zed@example.com"}, "newbie": {}}):
            self.tm.to_files(st, "t1", a, files)
        return rm, tgs

    def test_owner_ask_posts_to_that_persons_chat(self):
        sent = []

        def teams(*a, **k):
            sent.append(a)
            return {}
        rm, tgs = self.run_to({"who": "Alex Morgan", "key": self.tm.OWNER_KEY},
                              {"t1.to-zed-1.md": "hello zed", "t1-1.md": "reply", "t2.to-zed-1.md": "other ask"},
                              {"conv": {"zed": CONV}}, teams)
        self.assertEqual(sent, [("send_message", "hello zed", "--conversationId", CONV)])
        self.assertEqual(len(rm), 1)
        self.assertIn("t1.to-zed-1.md", rm[0])
        self.assertEqual(tgs, [])

    def test_failed_then_already_there_is_not_resent(self):
        st = {"conv": {"zed": CONV}}
        a = {"who": "Alex Morgan", "key": self.tm.OWNER_KEY}

        def fail(*x, **k):
            raise RuntimeError("fetch failed")
        rm, _ = self.run_to(a, {"t1.to-zed-1.md": "hello zed, the report is ready"}, st, fail)
        self.assertEqual(rm, [])  # kept for the next poll
        calls = []

        def teams(*x, **k):
            calls.append(x[0])
            if x[0] == "thread":
                return {"messages": [{"isFromMe": True, "content": "hello zed, the report is ready"}]}
            return {}
        with mock.patch.object(self.tm, "mine", lambda m: (True, "")):
            rm, _ = self.run_to(a, {"t1.to-zed-1.md": "hello zed, the report is ready"}, st, teams)
        self.assertEqual(calls, ["thread"])  # no second send_message
        self.assertEqual(len(rm), 1)

    def test_unknown_person_not_sent(self):
        sent = []
        rm, tgs = self.run_to({"who": "Alex Morgan", "key": self.tm.OWNER_KEY}, {"t1.to-stranger-1.md": "hi"},
                              {"conv": {"zed": CONV}}, lambda *a, **k: sent.append(a) or {})
        self.assertEqual(sent, [])
        self.assertEqual(len(tgs), 1)
        self.assertEqual(len(rm), 1)

    def test_teammate_message_is_held_for_the_owner(self):
        sent = []
        rm, tgs = self.run_to({"who": "Quill Testperson", "key": "quill"}, {"t1.to-zed-1.md": "hello zed"},
                              {"conv": {"zed": CONV}}, lambda *a, **k: sent.append(a) or {})
        self.assertEqual(sent, [])  # never posted
        self.assertEqual(len(tgs), 1)
        self.assertIn("needs your OK", tgs[0])
        self.assertEqual(len(rm), 1)


if __name__ == "__main__":
    unittest.main(verbosity=1)
