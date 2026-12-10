"""Unit tests: Teams identity by id (core/teams_id.py, bots/teams_mediator.py mine(), core/access.py teams_key()).
Fictional data only: the owner "Alex Morgan" was configured as "alex"; Teams shows the full name and an MRI.
No msteams call is made (the CLI is mocked). Run: python3 core/tests/test_teams_identity.py"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "core"))
sys.path.insert(0, os.path.join(ROOT, "bots"))
import config  # noqa: E402
import teams_id  # noqa: E402
import access  # noqa: E402

OWNER_MRI = "8:orgid:aaaaaaaa-0000-0000-0000-alexmorgan001"
KIM_MRI = "8:orgid:bbbbbbbb-0000-0000-0000-kimlee000002"
OWNER = {"mri": OWNER_MRI, "email": "alex.morgan@example.com", "name": "Alex Morgan"}
PROFILES = {
    "me": {"success": True, "profile": {"id": "aaaaaaaa", "mri": OWNER_MRI, "email": "Alex.Morgan@example.com",
                                        "displayName": "Alex Morgan"}},
    "kim": {"success": True, "results": [{"id": "bbbbbbbb", "mri": KIM_MRI, "email": "kim.lee@example.com",
                                          "displayName": "Kim Lee"}]},
    "sam": {"success": True, "results": [
        {"mri": "8:orgid:c1", "email": "sam.one@example.com", "displayName": "Sam One"},
        {"mri": "8:orgid:c2", "email": "sam.two@example.com", "displayName": "Sam Two"}]},
}


def fake_call(*args, timeout=60):
    if args[0] == "me":
        return PROFILES["me"]
    q = args[2].lower()
    if "kim" in q:
        return PROFILES["kim"]
    if "sam" in q:
        return PROFILES["sam"]
    return {"success": True, "results": []}


def msg(sender, me=False, text="hi"):
    return {"id": "1", "content": text, "isFromMe": me, "sender": sender}


class Matching(unittest.TestCase):
    def test_owner_by_mri_although_typed_name_is_short(self):
        me = {"mri": OWNER_MRI, "name": "alex"}
        self.assertTrue(teams_id.is_owner({"mri": OWNER_MRI.upper(), "displayName": "Alex Morgan"}, me))

    def test_owner_by_email_case_insensitive(self):
        self.assertTrue(teams_id.same({"email": "ALEX.MORGAN@example.com"}, OWNER))

    def test_mri_mismatch_is_final_even_with_same_name(self):
        self.assertFalse(teams_id.is_owner({"mri": KIM_MRI, "displayName": "Alex Morgan"}, OWNER))

    def test_name_fallback_first_name_tolerant(self):
        self.assertTrue(teams_id.is_owner({"displayName": "Alex Morgan"}, {"name": "alex"}))
        self.assertTrue(teams_id.is_owner({"displayName": "alex morgan"}, {"name": "Alex Morgan"}))
        self.assertFalse(teams_id.is_owner({"displayName": "Alexandra Morgan"}, {"name": "alex"}))

    def test_allowlist_never_first_name(self):
        self.assertFalse(teams_id.same({"displayName": "Kim Lee"}, {"name": "kim"}, loose=False))
        self.assertTrue(teams_id.same({"displayName": "Kim Lee"}, {"name": "kim lee"}, loose=False))


class Mediator(unittest.TestCase):
    def test_mine_by_mri(self):
        import teams_mediator as tm
        with mock.patch.object(tm, "OWNER_ID", {"mri": OWNER_MRI, "name": "alex"}):
            self.assertTrue(tm.mine(msg({"mri": OWNER_MRI, "displayName": "Alex Morgan"}))[0])
            self.assertFalse(tm.mine(msg({"mri": KIM_MRI, "displayName": "Kim Lee"}))[0])
            self.assertTrue(tm.mine(msg({"mri": KIM_MRI, "displayName": "Kim Lee"}, me=True))[0])
            self.assertEqual(tm.mine(msg({"mri": OWNER_MRI, "displayName": "Alex Morgan"}))[1], "Alex Morgan")


class Store(unittest.TestCase):
    """migrate / add_person write into a throw-away config dir."""
    def setUp(self):
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, "local"))
        with open(os.path.join(self.d, "owner.json"), "w") as f:
            json.dump({"name": "alex", "timezone": "UTC"}, f)
        with open(os.path.join(self.d, "workspaces.json"), "w") as f:
            json.dump({"workspaces": {"client": {"people": {"kim": {"name": "kim"}, "sam": {"name": "sam"}}}}}, f)
        self._p = [mock.patch.object(config, "path", lambda n: os.path.join(self.d, n + ".json")),
                   mock.patch.object(config, "local_path", lambda n: os.path.join(self.d, "local", n + ".json"))]
        for p in self._p:
            p.start()

    def tearDown(self):
        for p in self._p:
            p.stop()
        shutil.rmtree(self.d)

    def test_migrate_resolves_names_once(self):
        logs = []
        done = teams_id.migrate("client", call=fake_call, log=lambda *a: logs.append(" ".join(map(str, a))))
        ppl = teams_id.people("client")
        self.assertEqual(ppl["kim"]["mri"], KIM_MRI.lower())
        self.assertEqual(ppl["kim"]["name"], "Kim Lee")
        self.assertEqual(ppl["kim"]["email"], "kim.lee@example.com")
        self.assertNotIn("mri", ppl["sam"])  # two Sams: ambiguous, left alone and logged
        self.assertTrue(any("ambiguous" in x for x in logs))
        self.assertEqual(teams_id.owner()["mri"], OWNER_MRI.lower())
        self.assertEqual(teams_id.owner()["name"], "Alex Morgan")
        self.assertEqual(len(done), 2)
        # second start: nothing left to do for kim / the owner
        self.assertEqual(teams_id.migrate("client", call=fake_call, log=lambda *a: None), [])
        # the resolved person is now on the allowlist by MRI, whatever name Teams shows
        self.assertEqual(access.teams_key({"mri": KIM_MRI, "displayName": "K. Lee"}, "client"), "kim")

    def test_add_person(self):
        ok, m, e = teams_id.add_person("kim.lee@example.com", call=fake_call, level="read-only")
        self.assertTrue(ok, m)
        self.assertEqual(e["key"], "kim")
        self.assertEqual(teams_id.people("client")["kim"]["level"], "read-only")
        ok, m, res = teams_id.add_person("sam", call=fake_call)
        self.assertFalse(ok)
        self.assertEqual(len(res), 2)


if __name__ == "__main__":
    unittest.main()
