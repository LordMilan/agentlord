"""Unit tests: where workers start (core/workdirs.py), the setup helper (scripts/setup.py workdir / projects) and the
Teams control line (bots/teams_mediator.py ctl()). Fictional folders and people only, all inside a temp HOME.
Run: python3 core/tests/test_workdirs.py"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "core"))
sys.path.insert(0, os.path.join(ROOT, "bots"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import config  # noqa: E402
import workdirs as wd  # noqa: E402


def read(path):
    with open(path) as f:
        return f.read()


def tx(path, cwd, n=1):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(json.dumps({"type": "summary"}) + "\n")
        for _ in range(n):
            f.write(json.dumps({"type": "user", "cwd": cwd, "message": {"content": "hi"}}) + "\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="wd-home-")
        self.addCleanup(shutil.rmtree, self.home, True)
        self.conf = os.path.join(self.home, "agentlord-config")
        os.makedirs(os.path.join(self.conf, "local"))
        self.cfg = os.path.join(self.home, ".claude-work")
        self.api = self.mk("code/acme-api")
        self.billing = self.mk("code/billing-svc")
        self.portal = self.mk("code/client-portal")
        for p in (self.api, self.billing, self.portal):
            os.makedirs(os.path.join(p, ".git"))
        with open(os.path.join(self.billing, "CLAUDE.md"), "w") as f:
            f.write("# billing\n")
        proj = os.path.join(self.cfg, "projects", wd.encode(self.billing))
        tx(os.path.join(proj, "s1.jsonl"), self.billing)
        tx(os.path.join(proj, "s2.jsonl"), self.billing)
        os.makedirs(os.path.join(proj, "memory"))
        with open(os.path.join(proj, "memory", "MEMORY.md"), "w") as f:
            f.write("- uses pytest\n")
        with open(os.path.join(self.cfg, ".claude.json"), "w") as f:
            f.write("{}")
        self._p = [mock.patch.object(config, "CONFIG", self.conf), mock.patch.object(config, "LOCAL",
                                                                                     os.path.join(self.conf, "local")),
                   mock.patch.object(wd, "HOME", self.home),
                   mock.patch.object(config, "workspace_cwd", lambda w: self.home),
                   mock.patch.object(config, "claude_dirs", lambda: [self.cfg]),
                   mock.patch.object(config, "claude_dir", lambda a=None: self.cfg)]
        for p in self._p:
            p.start()
            self.addCleanup(p.stop)

    def mk(self, rel):
        p = os.path.join(self.home, rel)
        os.makedirs(p, exist_ok=True)
        return p

    def data(self):
        return {"default": {"cwd": self.api},
                "routes": [{"label": "Client", "workspace": "client", "cwd": self.portal},
                           {"label": "Invoices", "keywords": ["invoice"], "cwd": self.billing},
                           {"label": "Sam", "person": "Sam Rivera", "cwd": self.billing, "config_dir": self.cfg},
                           {"label": "Ops room", "space": "spaces/OPS01", "cwd": self.portal}]}


class Resolve(Base):
    def test_person_beats_everything(self):
        r = wd.resolve("Sam Rivera", "client", "spaces/OPS01", "invoice", data=self.data())
        self.assertEqual((r["cwd"], r["config_dir"]), (self.billing, self.cfg))
        self.assertIn("Sam", r["why"])

    def test_person_case_and_space_order(self):
        self.assertEqual(wd.resolve("sam rivera", "work", "", "", data=self.data())["cwd"], self.billing)
        r = wd.resolve("Lee Chen", "client", "spaces/OPS01", "invoice", data=self.data())
        self.assertEqual(r["cwd"], self.portal)  # space before keyword
        self.assertIn("Ops room", r["why"])

    def test_keyword_is_a_whole_word(self):
        self.assertEqual(wd.resolve("Lee Chen", "work", "", "Is the invoice job late?", data=self.data())["cwd"],
                         self.billing)
        self.assertEqual(wd.resolve("Lee Chen", "work", "", "invoices-old is fine", data=self.data())["cwd"],
                         self.api)  # "invoices" is not "invoice"

    def test_workspace_then_default(self):
        self.assertEqual(wd.resolve("Kim Lee", "client", "", "hello", data=self.data())["cwd"], self.portal)
        r = wd.resolve("Kim Lee", "work", "", "hello", data=self.data())
        self.assertEqual((r["cwd"], r["why"], r["config_dir"]), (self.api, "default", None))

    def test_space_list_for_teams(self):
        self.assertEqual(wd.resolve("Kim Lee", "me", ["kim", "spaces/OPS01", None], "", data=self.data())["cwd"],
                         self.portal)

    def test_all_fields_of_a_route_must_match(self):
        d = {"default": {}, "routes": [{"person": "Kim Lee", "keywords": ["deploy"], "cwd": self.portal}]}
        self.assertEqual(wd.resolve("Kim Lee", "work", "", "deploy it", data=d)["cwd"], self.portal)
        self.assertEqual(wd.resolve("Kim Lee", "work", "", "hello", data=d)["cwd"], self.home)

    def test_missing_folder_is_skipped(self):
        d = self.data()
        d["routes"][2]["cwd"] = os.path.join(self.home, "gone")
        r = wd.resolve("Sam Rivera", "work", "", "", data=d)
        self.assertEqual(r["cwd"], self.api)
        self.assertTrue(any("does not exist" in s for s in r["skipped"]))

    def test_never_falls_back_into_agentlord(self):
        with mock.patch.object(config, "workspace_cwd", lambda w: wd.ROOT):
            r = wd.resolve("Kim Lee", "work", "", "", data={"default": {}, "routes": []})
        self.assertEqual(r["cwd"], self.home)

    def test_agentlord_only_when_chosen(self):
        r = wd.resolve("Kim Lee", "work", "", "", data={"default": {"cwd": wd.ROOT}, "routes": []})
        self.assertEqual(r["cwd"], os.path.normpath(wd.ROOT))


class Knowledge(Base):
    def test_info_badges(self):
        i = wd.info(self.billing, self.cfg)
        self.assertEqual((i["claude_md"], i["memory"], i["sessions"]), (["CLAUDE.md"], 1, 2))
        i = wd.info(self.api, self.cfg)
        self.assertEqual((i["claude_md"], i["memory"], i["sessions"]), ([], 0, 0))

    def test_encode_matches_claude(self):
        self.assertEqual(wd.encode("/srv/demo-user/my.repo_x"), "-srv-demo-user-my-repo-x")

    def test_candidates(self):
        os.makedirs(os.path.join(self.home, "node_modules", "pkg", ".git"))
        os.makedirs(os.path.join(self.home, ".hidden", "repo", ".git"))
        c = wd.candidates(home=self.home, launch_dir=self.portal, dirs=[self.cfg])
        paths = [e["path"] for e in c]
        self.assertEqual(paths[0], self.billing)  # most past sessions first
        self.assertEqual(sorted(paths), sorted([self.api, self.billing, self.portal]))
        first = c[0]
        self.assertEqual(first["sessions"], {self.cfg: 2})
        self.assertIn("history", first["sources"])
        self.assertIn("launch", next(e for e in c if e["path"] == self.portal)["sources"])

    def test_config_dirs(self):
        os.makedirs(os.path.join(self.home, ".claude-notes"))  # no Claude files: not a config folder
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": ""}):
            self.assertEqual(wd.config_dirs(), [self.cfg])


class SaveAndSetup(Base):
    def test_save_load_remove(self):
        wd.save(self.data())
        self.assertEqual(len(wd.load()["routes"]), 4)
        ok, msg = wd.remove(1)
        self.assertTrue(ok)
        self.assertNotIn("Invoices", json.dumps(wd.load()))
        self.assertFalse(wd.remove(9)[0])

    def test_view(self):
        wd.save(self.data())
        with mock.patch.object(wd, "logged_in", lambda d, fresh=False: (True, "test")), \
                mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": ""}):
            v = wd.view()
        self.assertTrue(v["configured"])
        sam = v["routes"][2]
        self.assertEqual((sam["sessions"], sam["memory"], sam["config_dir"]), (2, 1, self.cfg))
        self.assertEqual(v["default"]["cwd"], self.api)
        self.assertEqual(v["config_dirs"], [{"dir": self.cfg, "logged_in": True, "how": "test"}])

    def run_setup(self, *argv):
        import setup
        with mock.patch.object(setup, "CONF", self.conf), mock.patch.object(sys, "argv", ["setup.py", *argv]), \
                mock.patch.object(setup, "_remember_dir", lambda d: None), \
                mock.patch("claude_trust.ensure_trusted", lambda *a: (True, "trusted")):
            out = io.StringIO()
            with redirect_stdout(out):
                rc = setup.main()
        return rc, out.getvalue()

    def test_setup_workdir(self):
        rc, out = self.run_setup("workdir", "default", self.api)
        self.assertEqual(rc, 0, out)
        rc, out = self.run_setup("workdir", "add", self.billing, "--person", "sam", "--keyword", "invoice",
                                 "--config-dir", self.cfg, "--label", "Billing")
        self.assertEqual(rc, 0, out)
        self.assertIn("CLAUDE.md, memory 1, 2 past sessions", out)
        d = wd.load()
        self.assertEqual(d["routes"][0]["person"], "sam")
        self.assertEqual(d["routes"][0]["keywords"], ["invoice"])
        self.assertTrue(d["routes"][0]["cwd"].startswith("~") or d["routes"][0]["cwd"].startswith(self.home))
        rc, out = self.run_setup("workdir", "add", self.portal)
        self.assertEqual(rc, 1)  # a route needs something to match
        rc, out = self.run_setup("workdir", "add", os.path.join(self.home, "nope"), "--group", "client")
        self.assertEqual(rc, 1)
        rc, out = self.run_setup("workdir", "show")
        self.assertIn("person: sam; keywords: invoice", out)
        rc, out = self.run_setup("workdir", "remove", "1")
        self.assertEqual((rc, wd.load()["routes"]), (0, []))


def chat_orders():
    """bots/chat_orders.py with a fictional, empty people directory when config/people.json does not exist."""
    import types
    if "people" not in sys.modules:
        try:
            import people  # noqa: F401
        except (Exception, SystemExit):
            p = types.ModuleType("people")
            p.PEOPLE, p.DATA = {}, {"people": {}}
            p.section = lambda n: {"spaces": {}, "senders": [], "dms": [], "notes_space": "", "ignore_words": []}
            p.name = lambda k: k
            p.expand = lambda t: t
            sys.modules["people"] = p
    import chat_orders as co
    return co


class ChatOrdersWorker(Base):
    def test_worker_starts_in_the_route_folder(self):
        co = chat_orders()
        import bridge
        wd.save(self.data())
        cwd, acct = co.workdir_for("Sam Rivera", "spaces/TEAM01", "please look")
        self.assertEqual((cwd, acct), (self.billing, self.cfg))
        run = tempfile.mkdtemp(prefix="wd-run-")
        self.addCleanup(shutil.rmtree, run, True)
        with mock.patch.object(bridge, "DIR", run), mock.patch.object(bridge, "tmux", return_value=(0, "")), \
                mock.patch.object(co.claude_login, "check", return_value=(True, "test")):
            self.assertIsNone(co.start_worker("ORDER-0001", acct, cwd=cwd))
        script = read(os.path.join(run, "run-ORDER-0001.sh"))
        self.assertIn("cd %s\n" % self.billing, script)
        self.assertIn("export CLAUDE_CONFIG_DIR=%s\n" % self.cfg, script)
        sess = json.loads(read(os.path.join(run, "orders", "ORDER-0001-session.json")))
        self.assertEqual((sess["cwd"], sess["config_dir"]), (self.billing, self.cfg))  # resume uses these
        trust = json.loads(read(os.path.join(self.cfg, ".claude.json")))
        self.assertTrue(trust["projects"][self.billing]["hasTrustDialogAccepted"])

    def test_owner_task_uses_the_default(self):
        co = chat_orders()
        wd.save(self.data())
        self.assertEqual(co.workdir_for("Alex Morgan", "", "fix the build", ws="me"), (self.api, None))


class TeamsCtl(unittest.TestCase):
    def test_route_sets_cwd_and_config(self):
        import teams_mediator as tm
        with mock.patch.object(tm, "EXECUTOR", "local"):
            line = tm.ctl("kim", {"cwd": "/srv/demo-user/code/client-portal", "config_dir": "/srv/demo-user/.claude-work"})
        self.assertIn("AGENT_CWD=/srv/demo-user/code/client-portal ", line)
        self.assertIn("AGENT_CLAUDE_CONFIG=/srv/demo-user/.claude-work ", line)
        self.assertTrue(line.startswith("AGENT_PERMISSION="))
        self.assertNotIn("AGENT_CWD", tm.ctl("kim"))

    def test_remote_executor_keeps_remote_folders(self):
        import teams_mediator as tm
        with mock.patch.object(tm, "EXECUTOR", "remote"):
            self.assertIsNone(tm.workdir("kim", "Kim Lee", ["kim"], "hi"))


if __name__ == "__main__":
    unittest.main()
