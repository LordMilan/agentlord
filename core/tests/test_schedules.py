"""schedules: a recurring schedule's first run starts the worker that becomes its home chat under the SAME name
(2026-12-11 fresh-install e2e: fire() made ORDER-0751 the home, then chat-orders saw that name as reserved and started
ORDER-0751x, so the home pointed at a chat that never existed). Temp files only. Run: python3 core/tests/test_schedules.py"""
import json, os, shutil, sys, tempfile, unittest
from unittest import mock
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "dashboard"))
import schedules  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.p = [mock.patch.object(schedules, "CFG", os.path.join(self.d, "schedules.json")),
                  mock.patch.object(schedules, "LOCAL", os.path.join(self.d, "local.json")),
                  mock.patch.object(schedules, "STATE", os.path.join(self.d, "state.json")),
                  mock.patch.object(schedules, "ONCE", os.path.join(self.d, "once.json"))]
        for x in self.p:
            x.start()
        json.dump({"schedules": [{"id": "daily", "time": "09:00", "text": "x"}, {"id": "other", "time": "10:00", "text": "y"}]},
                  open(schedules.CFG, "w"))
        json.dump({"daily": {"home": {"name": "ORDER-0751", "host": "laptop"}},
                   "other": {"home": {"name": "ORDER-0800", "host": "laptop"}}}, open(schedules.STATE, "w"))

    def tearDown(self):
        for x in self.p:
            x.stop()
        shutil.rmtree(self.d)

    def test_reserved_skips_only_the_own_schedule(self):
        self.assertEqual(schedules.reserved(), {"ORDER-0751", "ORDER-0800"})
        self.assertEqual(schedules.reserved("daily"), {"ORDER-0800"})

    def test_request_carries_the_schedule(self):
        import activity
        got = {}
        with mock.patch.object(activity, "worker_request", lambda cfg, body: (got.update(body), (True, "ok", "ORDER-0751"))[1]):
            schedules._queue({"id": "daily", "days": schedules.DAYS, "time": "09:00", "text": "x", "same_chat": False}, "run now")
        self.assertEqual(got.get("sched"), "daily")

    def test_chat_orders_keeps_the_home_name(self):
        src = open(os.path.join(os.path.dirname(os.path.dirname(HERE)), "bots", "chat_orders.py"), encoding="utf-8").read()
        self.assertIn('own = str(req.get("sched") or "") or None', src)
        self.assertIn("_sched_reserved(own)", src)
        act = open(os.path.join(os.path.dirname(os.path.dirname(HERE)), "dashboard", "activity.py"), encoding="utf-8").read()
        self.assertIn('req["sched"] = str(body["sched"])', act)


if __name__ == "__main__":
    unittest.main()
