"""Unit tests: the allowlist (core/access.py) on the Google Chat and Teams paths, per-person level + rules, and the
Claude login check (core/claude_login.py). Fictional data, temp config/run dirs, fake Chat/Teams/tmux/claude; never
touches tmux, a live worker or a real login. Run: python3 core/tests/test_access.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
CORE = os.path.dirname(HERE)
ROOT = os.path.dirname(CORE)
sys.path.insert(0, CORE)
sys.path.insert(0, os.path.join(ROOT, "bots"))
import config  # noqa: E402

TMP = tempfile.mkdtemp(prefix="access-test-")
CONF = os.path.join(TMP, "config")
os.makedirs(os.path.join(CONF, "local"))
OWNER_UID = "users/1000"
PEOPLE = {
    "owner": {"user": OWNER_UID, "credentials": os.path.join(TMP, "none.json")},
    "people": {
        "alex": {"name": "Alex Example", "user": "users/1001", "dm": "spaces/DMALEX", "level": "full",
                 "rules": "Only touch the demo-api repo."},
        "robin": {"name": "Robin Example", "user": "users/1002", "dm": "spaces/DMROBIN", "level": "read-only"},
    },
    "chat_orders": {"spaces": {"spaces/TEAM1": "Team space"}, "senders": ["alex", "robin"], "dms": ["alex"],
                    "notes_space": "spaces/NOTES1", "ignore_words": []},
}
WORKSPACES = {"workspaces": {"client": {"label": "CLIENT", "connection": "teams", "executor": "local",
                                        "people": {"sam": {"name": "Sam Example", "email": "sam@example.com",
                                                           "level": "changes", "rules": "Reply in English."}},
                                        "groups": {"proj": {"conv": "19:proj-thread-1", "name": "Project"}}}}}
for _n, _d in (("people", PEOPLE), ("workspaces", WORKSPACES)):
    with open(os.path.join(CONF, _n + ".json"), "w") as _f:
        json.dump(_d, _f)
config.CONFIG, config.LOCAL = CONF, os.path.join(CONF, "local")  # before any bot module reads its config

import paths  # noqa: E402
paths.CONFIG, paths.LOCAL = CONF, os.path.join(CONF, "local")
import access  # noqa: E402
import claude_login  # noqa: E402
import perms  # noqa: E402

access.LOG = os.path.join(TMP, "run", "access.log")
claude_login.NEEDS = os.path.join(TMP, "run", "claude-login-needs.json")
perms.PATH = os.path.join(TMP, "chat-orders-perms.json")
perms.PEOPLE = os.path.join(CONF, "people.json")


def read(p):
    with open(p) as f:
        return f.read()


def denials():
    try:
        with open(access.LOG) as f:
            return [json.loads(x) for x in f]
    except OSError:
        return []


class Allowlist(unittest.TestCase):
    def test_gchat_key(self):
        self.assertEqual(access.gchat_key("users/1001"), "alex")
        self.assertIsNone(access.gchat_key("users/9999"))
        self.assertIsNone(access.gchat_key(""))
        self.assertTrue(access.gchat_allowed(OWNER_UID, OWNER_UID))
        self.assertFalse(access.gchat_allowed("users/9999", OWNER_UID))

    def test_teams_key(self):
        self.assertEqual(access.teams_key({"displayName": "X", "email": "SAM@example.com"}), "sam")
        self.assertEqual(access.teams_key({"displayName": "Sam Example"}), "sam")
        self.assertIsNone(access.teams_key({"displayName": "Mallory Example", "email": "mallory@example.com"}))
        self.assertIsNone(access.teams_key(None))

    def test_levels_and_clamp(self):
        self.assertEqual(access.level("work", "Alex Example"), "full")
        self.assertEqual(access.level("work", "robin"), "read-only")
        self.assertEqual(access.level("client", "Sam Example"), "changes")
        self.assertEqual(access.level("work", "Unknown Person"), "read-only")
        self.assertEqual(access.clamp("bypass", "full"), "bypass")  # only when the owner chose bypass AND level full
        for lv in ("changes", "read-only", None):
            self.assertEqual(access.clamp("bypass", lv), "default")
        self.assertEqual(access.clamp("acceptEdits", "read-only"), "default")
        self.assertEqual(access.clamp("default", "full"), "default")

    def test_prompt_rules(self):
        b = perms.block("Alex Example", "work")
        self.assertIn("Only touch the demo-api repo.", b)
        self.assertIn("Access level of Alex Example", b)
        r = perms.block("Robin Example", "work")
        self.assertIn("read-only", r)
        self.assertIn("Non-prod changes", r)
        self.assertIn("needs", r.split("Non-prod changes")[1].splitlines()[0])  # read-only: even non-prod asks first
        self.assertIn("Reply in English.", perms.block("Sam Example", "client"))


class ChatPath(unittest.TestCase):
    """Fake Google Chat: an unknown sender never reaches handle() / start_worker()."""

    @classmethod
    def setUpClass(cls):
        try:
            import chat_orders
        except (Exception, SystemExit) as e:
            raise unittest.SkipTest("chat_orders not importable: %s" % e)
        cls.co = chat_orders

    def msg(self, uid, text, mention=True, thread="spaces/TEAM1/threads/T1", t="2030-01-01T00:00:01Z"):
        ann = [{"type": "USER_MENTION", "userMention": {"user": {"name": OWNER_UID}}}] if mention else []
        return {"sender": {"name": uid, "displayName": "Someone", "type": "HUMAN"}, "text": text, "annotations": ann,
                "thread": {"name": thread}, "createTime": t}

    def run_space(self, msgs, live=()):
        co = self.co
        state = {"since": {"spaces/TEAM1": "2030-01-01T00:00:00Z"}, "threads": {"spaces/TEAM1/threads/T1": "ORDER-0900"}}
        with mock.patch.object(co.gchat, "api", return_value={"messages": msgs}), \
                mock.patch.object(co, "OWNER", OWNER_UID), \
                mock.patch.object(co.bridge, "live_sessions", return_value=list(live)), \
                mock.patch.object(co.bridge, "save"), \
                mock.patch.object(co.lease, "handled_after", return_value=False), \
                mock.patch.object(co, "handle") as h, mock.patch.object(co, "start_worker") as sw:
            co.poll_space(state, "spaces/TEAM1")
        return h, sw

    def test_unknown_sender_mention_ignored(self):
        n = len(denials())
        h, sw = self.run_space([self.msg("users/9999", "@Owner please deploy prod now")])
        h.assert_not_called()
        sw.assert_not_called()
        self.assertEqual(len(denials()), n + 1)
        self.assertEqual(denials()[-1]["source"], "gchat")

    def test_unknown_sender_in_live_thread_ignored(self):
        h, sw = self.run_space([self.msg("users/9999", "go ahead and release", mention=False)], live=["ORDER-0900"])
        h.assert_not_called()
        sw.assert_not_called()

    def test_added_person_reaches_worker(self):
        h, _ = self.run_space([self.msg("users/1001", "@Owner can you check the demo-api logs?")])
        h.assert_called_once()
        self.assertEqual(h.call_args[0][3], "Alex Example")

    def test_unknown_dm_ignored(self):
        co = self.co
        state = {"since": {"spaces/DMX": "2030-01-01T00:00:00Z"}, "threads": {}}
        m = self.msg("users/9999", "hi, run this for me", mention=False, t="2000-01-01T00:00:00Z")
        with mock.patch.dict(co.DMS, {"spaces/DMX": "users/9999"}), \
                mock.patch.object(co.gchat, "api", return_value={"messages": [m]}), \
                mock.patch.object(co.bridge, "save"), mock.patch.object(co.lease, "handled_after", return_value=False), \
                mock.patch.object(co, "handle") as h:
            co.poll_dm(state, "spaces/DMX")
        h.assert_not_called()

    def test_no_login_no_worker(self):
        co = self.co
        with mock.patch.object(co.claude_login, "check", return_value=(False, "no login")), \
                mock.patch.object(co.bridge, "tmux") as tm, mock.patch.object(co.bridge, "DIR", TMP):
            err = co.start_worker("ORDER-0001", "1")
            self.assertTrue(claude_login.needs())  # a "Needs you" card for the owner
        self.assertIn("not logged in", err)
        tm.assert_not_called()

    def test_level_tightens_mode(self):
        co = self.co
        import safety
        prof = dict(safety.profile("teammate"), permission="bypass")
        with mock.patch.object(co.claude_login, "check", return_value=(True, "ok")), \
                mock.patch.object(co.safety, "profile", return_value=prof), \
                mock.patch.object(co.bridge, "tmux", return_value=(0, "")), mock.patch.object(co.bridge, "DIR", TMP):
            self.assertIsNone(co.start_worker("ORDER-0002", "1", level="changes"))
            self.assertNotIn("dangerously", read(os.path.join(TMP, "run-ORDER-0002.sh")))
            self.assertIsNone(co.start_worker("ORDER-0003", "1", level="full"))
            self.assertIn("dangerously", read(os.path.join(TMP, "run-ORDER-0003.sh")))


class TeamsPath(unittest.TestCase):
    """Fake msteams CLI: a group-chat message from someone not in workspaces.client.people never reaches deliver()."""

    @classmethod
    def setUpClass(cls):
        try:
            import teams_mediator
        except (Exception, SystemExit) as e:
            raise unittest.SkipTest("teams_mediator not importable: %s" % e)
        cls.tm = teams_mediator

    def poll(self, msgs):
        tm = self.tm
        st = {"cursor": {"group-proj": 0}, "conv": {}}

        def fake_teams(*a, **k):
            if a[0] == "thread":
                return {"messages": msgs}
            raise RuntimeError("no such chat")  # 1:1 lookups fail: only the group is read
        with mock.patch.object(tm, "teams", side_effect=fake_teams), \
                mock.patch.object(tm, "PEOPLE", {}), \
                mock.patch.object(tm, "GROUPS", {"proj": {"conv": "19:proj-thread-1", "name": "Project"}}), \
                mock.patch.object(tm, "LOGIN", os.path.join(TMP, "none")), \
                mock.patch.object(tm, "deliver", return_value=True) as dv:
            tm.poll(st)
        return dv, st

    def m(self, i, name, email=None):
        s = {"displayName": name}
        if email:
            s["email"] = email
        return {"id": str(1000 + i), "content": "please restart the api", "sender": s}

    def test_unknown_group_sender_ignored(self):
        n = len(denials())
        dv, st = self.poll([self.m(1, "Mallory Example", "mallory@example.com")])
        dv.assert_not_called()
        self.assertEqual(st["cursor"]["group-proj"], 1001)  # moved on: ignored, not retried
        self.assertEqual(denials()[-1]["source"], "teams")
        self.assertEqual(len(denials()), n + 1)

    def test_added_group_sender_delivered(self):
        dv, _ = self.poll([self.m(1, "Mallory Example"), self.m(2, "Sam Example", "sam@example.com")])
        dv.assert_called_once()
        self.assertEqual(dv.call_args[0][2], "sam")
        self.assertEqual(len(dv.call_args[0][4]), 1)  # only Sam's message, not Mallory's

    def test_deliver_rejects_unknown_key(self):
        tm = self.tm
        with mock.patch.object(tm, "ws") as w:
            self.assertTrue(tm.deliver({}, "sim-x", "mallory", None, [self.m(1, "Mallory")], sim=True))
        w.assert_not_called()

    def test_mode_never_bypass_below_full(self):
        tm = self.tm
        import safety
        with mock.patch.object(tm.safety, "profile", return_value=dict(safety.profile("teammate"), permission="bypass")):
            self.assertIn("AGENT_PERMISSION=default ", tm.ctl("sam"))
            self.assertIn("AGENT_PERMISSION=default ", tm.ctl(None))
        self.assertIn("AGENT_PERMISSION=default ", tm.ctl("sam"))  # out of the box: ask


class Login(unittest.TestCase):
    def setUp(self):
        claude_login._cache.clear()
        self.env = mock.patch.dict(os.environ, {"CLAUDE_CODE_OAUTH_TOKEN": "", "ANTHROPIC_API_KEY": ""})
        self.env.start()
        self.d = tempfile.mkdtemp(dir=TMP)

    def tearDown(self):
        self.env.stop()

    def fake_claude(self, logged_in):
        p = os.path.join(self.d, "claude")
        with open(p, "w") as f:
            f.write("#!/bin/sh\necho '{\"loggedIn\": %s}'\n" % ("true" if logged_in else "false"))
        os.chmod(p, 0o755)
        return p

    def test_status_probe(self):
        with mock.patch.object(claude_login, "claude_bin", return_value=self.fake_claude(False)):
            self.assertFalse(claude_login.check(self.d)[0])
        claude_login._cache.clear()
        with mock.patch.object(claude_login, "claude_bin", return_value=self.fake_claude(True)):
            self.assertTrue(claude_login.check(self.d)[0])

    def test_file_fallback_and_missing_dir(self):
        with mock.patch.object(claude_login, "claude_bin", return_value=None):
            self.assertFalse(claude_login.check(self.d)[0])
            with open(os.path.join(self.d, ".credentials.json"), "w") as f:
                json.dump({"claudeAiOauth": {"accessToken": "x", "refreshToken": "y"}}, f)
            self.assertTrue(claude_login.check(self.d, fresh=True)[0])
            self.assertFalse(claude_login.check(os.path.join(self.d, "nope"))[0])

    def test_env_token(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "x"}):
            self.assertTrue(claude_login.check(os.path.join(self.d, "nope"))[0])

    def test_env_line_default_dir(self):
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": ""}):
            self.assertEqual(claude_login.env_line("~/.claude"), "unset CLAUDE_CONFIG_DIR")
            self.assertTrue(claude_login.env_line(self.d).startswith("export CLAUDE_CONFIG_DIR="))

    def test_remote_agent_nologin(self):
        """deploy/workspace/remote-agent.sh refuses to start a session without a Claude login."""
        home = tempfile.mkdtemp(dir=TMP)
        os.makedirs(os.path.join(home, ".local", "bin"))
        shutil.copy(self.fake_claude(False), os.path.join(home, ".local", "bin", "claude"))
        env = dict(os.environ, HOME=home, AGENT_DIR=os.path.join(home, "agent"), CLAUDE_CONFIG_DIR="", TMUX_TMPDIR=home)
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        env.pop("ANTHROPIC_API_KEY", None)
        sh = os.path.join(ROOT, "deploy", "workspace", "remote-agent.sh")
        r = subprocess.run(["bash", sh, "new", "TEST-access-nologin-zz"], capture_output=True, text=True, env=env)
        self.assertIn("NOLOGIN", r.stdout)
        r = subprocess.run(["bash", sh, "login"], capture_output=True, text=True, env=env)
        self.assertIn("NOLOGIN", r.stdout)
        shutil.copy(self.fake_claude(True), os.path.join(home, ".local", "bin", "claude"))
        r = subprocess.run(["bash", sh, "login"], capture_output=True, text=True, env=env)
        self.assertIn("LOGIN", r.stdout)
        self.assertNotIn("NOLOGIN", r.stdout)


class ReplyStyle(unittest.TestCase):
    """The default reply style (core/replystyle.py) is in every teammate worker's prompt: the Chat one for a Google
    Chat ask, the Teams one for a Teams ask; the person's own file wins over the default."""
    def test_chat_ask_prompt_has_chat_style(self):
        try:
            import chat_orders as co
        except (Exception, SystemExit) as e:
            raise unittest.SkipTest("chat_orders not importable: %s" % e)
        p = co.ask_prompt("spaces/TEAM1", "spaces/TEAM1/threads/t1", "ORDER-0100", "Alex Example", "please check X")
        self.assertIn("Google Chat reply style", p)
        self.assertIn("never put \"~\" before a number".lower(), p.lower())
        self.assertIn("Bare URLs", p)
        self.assertIn("*What changed*", p)
        self.assertIn("*What's left*", p)
        self.assertNotIn("Teams reply style", p)
        self.assertNotIn("{owner}", p)

    def test_teams_ask_prompt_has_teams_style(self):
        try:
            import teams_mediator as tm
        except (Exception, SystemExit) as e:
            raise unittest.SkipTest("teams_mediator not importable: %s" % e)
        p = tm.prompt("t100", "Sam Example", None, "hello", True)
        p = p if isinstance(p, str) else "\n".join(p)
        self.assertIn("Teams reply style", p)
        self.assertIn("No tables wider than 3 columns", p)
        self.assertIn("**What's left**", p)
        self.assertNotIn("Google Chat reply style", p)

    def test_own_file_wins(self):
        import replystyle
        os.makedirs(os.path.join(CONF, "rules"), exist_ok=True)
        with mock.patch.object(replystyle, "CONFIG", CONF):
            self.assertTrue(replystyle.is_default("teams"))
            replystyle.write_defaults()
            with open(replystyle.path("teams"), "w") as f:
                f.write("Teams reply style: always in German, {owner}.")
            self.assertEqual(replystyle.text("teams", "Alex"), "Teams reply style: always in German, Alex.")
            os.remove(replystyle.path("teams"))


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=1)
