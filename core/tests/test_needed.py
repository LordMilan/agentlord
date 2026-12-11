"""needed: connectors / bots marked "Not needed" stay grey, idle at their lease gate and out of every count."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import config
import needed


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.old = (config.CONFIG, config.LOCAL)
        config.CONFIG, config.LOCAL = self.d, os.path.join(self.d, "local")

    def tearDown(self):
        config.CONFIG, config.LOCAL = self.old

    def test_other_teams_keepers(self):
        """2026-12-11: a second install's keeper on the same Teams session is found; our own and foreign-HOME ones not."""
        root = "/opt/al-a"
        ps = ("101 /usr/bin/python3 /opt/al-a/bots/teams_keeper.py\n"     # this install
              "102 /usr/bin/python3 /srv/al-b/bots/teams_keeper.py\n"     # another install, same HOME
              "103 python3 /srv/al-c/bots/teams_keeper.py\n"              # other HOME with its own session
              "104 /usr/bin/python3 /srv/x/teams_dashboard.py\n")
        homes = {101: os.path.expanduser("~"), 102: os.path.expanduser("~"), 103: tempfile.mkdtemp()}
        got = needed.other_teams_keepers(root, ps_out=ps, home_of=homes.get)
        self.assertEqual(got, [(102, "/srv/al-b")])
        self.assertEqual(needed.other_teams_keepers(root, ps_out="", home_of=homes.get), [])

    def test_enable_teams_keeps_a_shared_keeper_off(self):
        """2026-12-11: Enable on the Teams card turns its bots on, but not a second keeper on a shared session."""
        from unittest import mock
        needed.set_needed("teams", False)
        with mock.patch.object(needed, "other_teams_keepers", return_value=[(102, "/srv/al-b")]):
            ok, msg, ids = needed.set_needed("teams", True)
        self.assertTrue(ok)
        self.assertNotIn("teams-keeper", ids)
        self.assertIn("stays off", msg)
        self.assertFalse(needed.off("teams") or needed.off("teams-mediator"))
        self.assertTrue(needed.off("teams-keeper"))
        with mock.patch.object(needed, "other_teams_keepers", return_value=[(102, "/srv/al-b")]):
            needed.set_needed("teams-keeper", True)  # an explicit Enable on the keeper itself still works
        self.assertFalse(needed.off("teams-keeper"))
        needed.set_needed("teams", False)
        with mock.patch.object(needed, "other_teams_keepers", return_value=[]):
            ok, msg, ids = needed.set_needed("teams", True)  # no other keeper: the keeper comes back with Teams
        self.assertIn("teams-keeper", ids)
        self.assertFalse(needed.off("teams-keeper"))

    def test_aliases(self):
        for n in ("bot-telegram", "telegram-bridge", "telegram", "bot-telegram.service", "bridge.log"):
            self.assertEqual(needed.canon(n), "telegram", n)
        self.assertEqual(needed.canon("teams-requests"), "teams-mediator")
        self.assertEqual(needed.canon("bot-teams"), "teams-keeper")
        self.assertEqual(needed.canon("claude-cred-sync-acct2"), "cred-sync")
        self.assertEqual(needed.canon("gchat"), "gchat")
        self.assertIsNone(needed.canon("nope"))

    def test_connector_marks_its_bots_and_enable_undoes(self):
        self.assertFalse(needed.off("telegram"))
        ok, _, ids = needed.set_needed("telegram", False)
        self.assertTrue(ok)
        self.assertIn("telegram", ids)
        self.assertTrue(needed.off("bot-telegram") and needed.off("telegram-bridge"))
        self.assertFalse(needed.off("bot-chat-orders"))
        sm = needed.summary()
        self.assertEqual((sm["connectors"], sm["bots"]), (["telegram"], ["telegram"]))
        needed.set_needed("telegram", True)
        self.assertFalse(needed.off("bot-telegram"))
        sm = needed.summary()
        self.assertEqual((sm["connectors"], sm["bots"]), ([], []))

    def test_optional_bots_off_on_a_fresh_install(self):
        """A first setup (no phone peer, no VAPID keys) never runs the optional bots: grey "optional", not red."""
        for b in ("bot-host", "order-sync", "cred-sync", "claude-cred-push", "push", "alert-watcher", "bot-alert"):
            self.assertTrue(needed.optional_off(b), b)
            self.assertEqual(needed.quiet(b, {}), "optional", b)
        for b in ("chat-orders", "teams-mediator", "telegram", "scheduler"):  # the core path is never optional
            self.assertFalse(needed.optional_off(b), b)
        self.assertIn("bot-host", needed.summary()["optional_off"])
        for k, v in needed.OPTIONAL.items():  # every optional bot has a purpose line and a setup prompt for Claude
            self.assertTrue(v["purpose"] and "AskUserQuestion" in v["prompt"] and "optional-on " + k in v["prompt"], k)
        ok, _ = needed.set_optional("alert-watcher", True)
        self.assertTrue(ok)
        self.assertFalse(needed.optional_off("bot-alert"))
        self.assertIsNone(needed.quiet("bot-alert", {}))
        self.assertFalse(needed.set_optional("chat-orders", True)[0])

    def test_gchat_marks_its_bots_not_the_task_runner(self):
        """2026-12-11 (Teams-only install, reported by a tester): `needed off gchat` also idled chat-orders, which
        is the dashboard's task runner, so every New task timed out on "Starting worker"."""
        needed.set_needed("gchat", False)
        for b in ("bot-gchat", "gchat-bridge", "alert-watcher"):
            self.assertTrue(needed.off(b), b)
        for b in ("bot-chat-orders", "chat-orders", "scheduler"):
            self.assertFalse(needed.off(b), b)
        self.assertNotIn("chat-orders", needed.bots_of("gchat"))
        self.assertIsNone(needed.conn_of("chat-orders"))

    def test_task_runner_is_never_not_needed(self):
        config.save_local("needed", {"not_needed": {"chat-orders": True, "gchat": True}})  # an install from before
        self.assertFalse(needed.off("chat-orders"))
        self.assertNotIn("chat-orders", needed.summary()["bots"])
        ok, msg, ids = needed.set_needed("bot-chat-orders", False)
        self.assertFalse(ok)
        self.assertIn("task runner", msg)
        self.assertEqual(ids, [])
        self.assertTrue(needed.set_needed("chat-orders", True)[0])  # Enable stays harmless
        import lease
        self.assertFalse(lease.not_needed("chat-orders"))
        self.assertEqual(needed.BOTS["chat-orders"][0], "Task Runner")

    def test_unknown_is_refused(self):
        ok, msg, ids = needed.set_needed("fax", False)
        self.assertFalse(ok)
        self.assertEqual(ids, [])

    def test_quiet_reasons(self):
        self.assertIsNone(needed.quiet("bot-gchat", {"gchat": "connected"}))
        self.assertEqual(needed.quiet("bot-gchat", {"gchat": "not_set_up"}), "not_set_up")
        self.assertIsNone(needed.quiet("bot-gchat", {"gchat": "broken"}))  # set up once, now failing = real problem
        # the task runner is needed without Google Chat: stopped = a real problem, never quiet
        self.assertIsNone(needed.quiet("bot-chat-orders", {"gchat": "not_set_up"}))
        self.assertIsNone(needed.quiet("bot-chat-orders", {"gchat": "not_needed"}))
        self.assertEqual(needed.quiet("bot-scheduler", {}, installed=False), "not_installed")
        needed.set_needed("bot-scheduler", False)
        self.assertEqual(needed.quiet("bot-scheduler", {}), "not_needed")

    def test_lease_gate_idles_not_needed(self):
        import lease
        needed.set_needed("teams", False)
        self.assertTrue(lease.not_needed("teams-requests"))
        self.assertFalse(lease.is_active("teams-requests"))
        self.assertFalse(lease.not_needed("chat-orders"))


if __name__ == "__main__":
    unittest.main()
