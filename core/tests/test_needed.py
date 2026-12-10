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
        self.assertEqual(needed.summary(), {"connectors": ["telegram"], "bots": ["telegram"]})
        needed.set_needed("telegram", True)
        self.assertFalse(needed.off("bot-telegram"))
        self.assertEqual(needed.summary(), {"connectors": [], "bots": []})

    def test_gchat_marks_three_bots(self):
        needed.set_needed("gchat", False)
        for b in ("bot-chat-orders", "bot-gchat", "alert-watcher"):
            self.assertTrue(needed.off(b), b)
        self.assertFalse(needed.off("scheduler"))

    def test_unknown_is_refused(self):
        ok, msg, ids = needed.set_needed("fax", False)
        self.assertFalse(ok)
        self.assertEqual(ids, [])

    def test_quiet_reasons(self):
        self.assertIsNone(needed.quiet("bot-chat-orders", {"gchat": "connected"}))
        self.assertEqual(needed.quiet("bot-chat-orders", {"gchat": "not_set_up"}), "not_set_up")
        self.assertIsNone(needed.quiet("bot-chat-orders", {"gchat": "broken"}))  # set up once, now failing = real problem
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
