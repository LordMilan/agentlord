"""claude_trust: a worker's folder is marked trusted in the right Claude config, other data kept."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import claude_trust as ct


class T(unittest.TestCase):
    def test_marks_only_that_folder_and_keeps_data(self):
        d = tempfile.mkdtemp(); f = os.path.join(d, ".claude.json")
        json.dump({"numStartups": 2, "projects": {"/other": {"x": 1}}}, open(f, "w"))
        ok, _ = ct.ensure_trusted("/work/proj", d)
        j = json.load(open(f))
        self.assertTrue(ok and j["projects"]["/work/proj"]["hasTrustDialogAccepted"])
        self.assertEqual(j["projects"]["/other"], {"x": 1}); self.assertEqual(j["numStartups"], 2)
        self.assertEqual(ct.ensure_trusted("/work/proj", d)[1], "already trusted")

    def test_default_dir_uses_home_file(self):
        old = os.environ.pop("CLAUDE_CONFIG_DIR", None)
        try:
            self.assertEqual(ct.config_file(None), os.path.expanduser("~/.claude.json"))
            self.assertEqual(ct.config_file("~/.claude"), os.path.expanduser("~/.claude.json"))
            self.assertEqual(ct.config_file("/x/cfg"), "/x/cfg/.claude.json")
        finally:
            if old is not None:
                os.environ["CLAUDE_CONFIG_DIR"] = old

    def test_broken_file_never_raises(self):
        d = tempfile.mkdtemp(); open(os.path.join(d, ".claude.json"), "w").write("{broken")
        ok, msg = ct.ensure_trusted("/p", d)
        self.assertFalse(ok); self.assertIn("could not", msg)


if __name__ == "__main__":
    unittest.main()
