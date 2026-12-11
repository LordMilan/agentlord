"""core/deps.py: dependency detection + the user-level fixes the setup runs (2026-12-10). Temp HOME only; no network,
no real install. Run: python3 core/tests/test_deps.py"""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
import deps  # noqa: E402


def fake_node(path, version="v22.21.0"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("#!/bin/sh\necho %s\n" % version)
    os.chmod(path, 0o755)
    for n in ("npm", "npx"):
        p = os.path.join(os.path.dirname(path), n)
        open(p, "w").write("#!/bin/sh\necho 10\n")
        os.chmod(p, 0o755)


class Base(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="deps-test-")
        self._p = [mock.patch.object(deps, "HOME", self.home),
                   mock.patch.object(deps, "LOCAL_BIN", os.path.join(self.home, ".local", "bin")),
                   mock.patch.object(deps, "NODE_DIR", os.path.join(self.home, ".local", "share", "agentlord", "node")),
                   mock.patch.object(deps.shutil, "which", side_effect=self.which),
                   mock.patch.object(deps, "_teams_on", return_value=False)]
        self.path_tools = {}
        for p in self._p:
            p.start()

    def which(self, tool):
        return self.path_tools.get(tool)

    def tearDown(self):
        for p in self._p:
            p.stop()
        shutil.rmtree(self.home, ignore_errors=True)


class Node(Base):
    def test_not_found_has_automatic_fix(self):
        r = deps.check_node()
        self.assertFalse(r["ok"])
        self.assertTrue(r["auto"])
        self.assertIn("setup.py deps --install node", r["fix"])
        self.assertIsNone(deps.find_node())

    def test_nvm_only_is_found_and_linked_idempotently(self):
        old = os.path.join(self.home, ".nvm", "versions", "node", "v20.1.0", "bin", "node")
        new = os.path.join(self.home, ".nvm", "versions", "node", "v22.21.0", "bin", "node")
        fake_node(old, "v20.1.0")
        fake_node(new)
        self.assertEqual(deps.find_node(), new, "newest nvm node wins")
        r = deps.check_node()
        self.assertFalse(r["ok"])
        self.assertIn("not on PATH", r["detail"])
        ok, msg = deps.install_node()
        self.assertTrue(ok, msg)
        lb = os.path.join(self.home, ".local", "bin")
        for n in ("node", "npm", "npx"):
            self.assertEqual(os.readlink(os.path.join(lb, n)), os.path.join(os.path.dirname(new), n))
        self.assertTrue(deps.check_node()["ok"], "linked = ok")
        ok, msg = deps.install_node()
        self.assertTrue(ok and "already" in msg, msg)

    def test_on_path_is_ok(self):
        p = os.path.join(self.home, "usr", "bin", "node")
        fake_node(p)
        self.path_tools["node"] = p
        self.assertTrue(deps.check_node()["ok"])
        ok, msg = deps.install_node()
        self.assertTrue(ok and "already on PATH" in msg)

    def test_too_old(self):
        p = os.path.join(self.home, "usr", "bin", "node")
        fake_node(p, "v16.20.0")
        self.path_tools["node"] = p
        r = deps.check_node()
        self.assertFalse(r["ok"])
        self.assertIn("too old", r["detail"])

    def test_never_overwrites_a_real_file(self):
        lb = os.path.join(self.home, ".local", "bin")
        os.makedirs(lb)
        open(os.path.join(lb, "npm"), "w").write("mine")
        self.assertFalse(deps._link("/x/npm", "npm"))
        self.assertEqual(open(os.path.join(lb, "npm")).read(), "mine")

    def test_tarball_path_checks_sha(self):
        sums = "%s  node-v22.1.0-linux-x64.tar.gz\n" % ("0" * 64)
        with mock.patch.object(deps, "_node_arch", return_value="linux-x64"), \
                mock.patch.object(deps, "_fetch", side_effect=[sums.encode(), b"not the tarball"]):
            ok, msg = deps.install_node()
        self.assertFalse(ok)
        self.assertIn("sha256 mismatch", msg)
        self.assertFalse(os.path.exists(deps.NODE_DIR))


class Others(Base):
    def test_required_tools_report_manual_fix(self):
        for c in (deps.check_tmux, deps.check_git):
            r = c()
            self.assertFalse(r["ok"])
            self.assertTrue(r["need"])
            self.assertFalse(r["auto"], "system packages are never installed by the setup")
            self.assertIn("ask the owner", r["fix"])

    def test_claude_fix_is_user_installer(self):
        r = deps.check_claude()
        self.assertTrue(r["auto"])
        self.assertIn("claude.ai/install.sh", r["fix"])

    def test_install_skips_present_and_msteams_when_teams_off(self):
        rows = [deps._row("node", "n", False, True, ""), deps._row("msteams", "m", False, False, "", "x", True),
                deps._row("cryptography", "c", False, False, "", "x", True)]
        called = []
        with mock.patch.object(deps, "status", return_value=rows), \
                mock.patch.dict(deps.INSTALLERS, {"node": lambda: called.append("node") or (True, ""),
                                                  "msteams": lambda: called.append("msteams") or (True, ""),
                                                  "cryptography": lambda: called.append("cryptography") or (True, "")}):
            deps.install()
            self.assertEqual(called, ["cryptography"])
            deps.install(["msteams"])
            self.assertEqual(called, ["cryptography", "msteams"])

    def test_pip_pep668_fallback(self):
        calls = []

        def run(argv, timeout=30, **kw):
            calls.append(argv)
            if argv[-1] == "import cryptography":
                return 1, ""
            if "--break-system-packages" in argv:
                return 0, ""
            return 1, "error: externally-managed-environment"
        with mock.patch.object(deps, "_run", side_effect=run):
            ok, msg = deps.install_crypto()
        self.assertTrue(ok, msg)
        self.assertTrue(all("--user" in c for c in calls if "pip" in c))
        self.assertFalse(any("sudo" in c for c in calls))

    def test_report_lists_fix(self):
        out = deps.report([deps._row("node", "Node 20+", False, False, "not found", "python3 scripts/setup.py deps "
                                     "--install node", True)])
        self.assertIn("fix (automatic): python3 scripts/setup.py deps --install node", out)


class Browser(Base):
    """2026-12-11: only the Teams sign-in needs a browser, and it must be Google Chrome / Edge (msteams opens
    Playwright channel "chrome"); a plain chromium never counts, and without Teams it is not needed at all."""

    def test_not_needed_without_teams(self):
        with mock.patch.object(deps, "BROWSER_PATHS", ()):
            r = deps.check_browser()
        self.assertFalse(r["need"])
        self.assertFalse(r["ok"])
        self.assertIn("not needed", r["detail"])
        self.assertEqual(r["fix"], "")
        self.assertFalse(r["auto"])

    def test_needed_with_teams_and_chromium_does_not_count(self):
        self.path_tools["chromium"] = "/usr/bin/chromium"
        self.path_tools["chromium-browser"] = "/usr/bin/chromium-browser"
        with mock.patch.object(deps, "_teams_on", return_value=True), mock.patch.object(deps, "BROWSER_PATHS", ()):
            r = deps.check_browser()
        self.assertTrue(r["need"])
        self.assertFalse(r["ok"])
        self.assertIn("Google Chrome", r["fix"])
        self.assertIn("background", r["fix"])
        self.assertFalse(r["auto"])  # a system install: never run by the setup itself

    def test_chrome_found(self):
        chrome = os.path.join(self.home, "google-chrome")
        open(chrome, "w").close()  # _which wants the file to exist
        self.path_tools["google-chrome"] = chrome
        with mock.patch.object(deps, "_teams_on", return_value=True):
            r = deps.check_browser()
        self.assertTrue(r["ok"])
        self.assertEqual(r["detail"], chrome)
        self.assertIn("browser", [x["id"] for x in deps.status()])


class Wiring(unittest.TestCase):
    def test_setup_check_and_deps_are_allowed_and_documented(self):
        import json
        allow = json.load(open(os.path.join(ROOT, ".claude", "settings.json")))["permissions"]["allow"]
        self.assertIn("Bash(python3 scripts/setup.py deps:*)", allow)
        self.assertIn("Bash(python3 scripts/setup.py check:*)", allow)
        doc = open(os.path.join(ROOT, "INSTALL_WITH_AI.md")).read()
        self.assertIn("setup.py deps --install", doc)
        import updates
        self.assertIn("setup.py deps --install", updates.PROMPT)

    def test_setup_deps_runs(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "setup.py"), "deps"], capture_output=True,
                           text=True, timeout=120)
        self.assertIn("Node 20+", r.stdout)
        self.assertIn(r.returncode, (0, 1))


if __name__ == "__main__":
    unittest.main()
