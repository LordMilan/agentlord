"""Never type into a pane where Claude exited (2026-12-11 fresh install: a Google Chat "cc ..." was typed into the
bare shell the run script leaves, and ran as a shell command). A private tmux server only (own TMUX_TMPDIR, TMUX
unset), never the caller's. Run: python3 core/tests/test_dead_session.py"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

TMP = tempfile.mkdtemp(prefix="al-dead-")
os.environ["TMUX_TMPDIR"] = TMP  # this process and every tmux it runs use a private server
os.environ.pop("TMUX", None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."))
import bridge  # noqa: E402


def tm(*a):
    return subprocess.run(["tmux", *a], capture_output=True, text=True, env=os.environ)


@unittest.skipUnless(shutil.which("tmux"), "tmux not installed")
class Dead(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bin_ = os.path.join(TMP, "bin")
        os.makedirs(bin_)
        with open(os.path.join(bin_, "claude"), "w") as f:  # a stand-in "claude" that just waits
            f.write("#!/bin/bash\nprintf '\\xe2\\x9d\\xaf \\n'\nsleep 300\n")  # no exec: stays 'claude'
        os.chmod(os.path.join(bin_, "claude"), 0o755)
        # SHELL: a dialog left on screen ("❯ No, exit" + lower-case "enter to confirm") and then only a shell
        tm("new-session", "-d", "-s", "SHELL", "-x", "120", "-y", "30",
           "bash --norc --noprofile -c 'printf \"\\xe2\\x9d\\xaf No, exit\\n\"; exec bash --norc --noprofile'")
        tm("new-session", "-d", "-s", "LIVE", "-x", "120", "-y", "30", os.path.join(bin_, "claude"))
        time.sleep(1.5)

    @classmethod
    def tearDownClass(cls):
        tm("kill-server")
        shutil.rmtree(TMP, ignore_errors=True)

    def test_detects_shell_and_claude(self):
        self.assertIs(bridge.claude_running("SHELL", grace=0), False)
        self.assertIs(bridge.claude_running("LIVE", grace=0), True)
        self.assertIsNone(bridge.claude_running("NOPE", grace=0))
        self.assertIs(bridge.claude_running("SHELL", grace=3600), True)  # just started: give it time

    def test_never_types_into_a_shell(self):
        old = bridge.claude_running
        bridge.claude_running = lambda n, grace=0, procs=None: old(n, grace=0, procs=procs)
        try:
            self.assertIs(bridge.submit("SHELL", "echo PWNED-$((6*7))"), False)
            self.assertFalse(bridge.wait_ready("SHELL", timeout=3))
        finally:
            bridge.claude_running = old
        time.sleep(0.5)
        self.assertNotIn("PWNED", tm("capture-pane", "-p", "-t", "SHELL").stdout)

    def test_trust_dialog_lower_case_is_not_ready(self):
        tm("new-session", "-d", "-s", "DLG", "-x", "120", "-y", "30",
           "bash --norc --noprofile -c 'printf \"\\xe2\\x9d\\xaf No, exit\\n  Yes, I trust this folder\\n enter to confirm\\n\"; "
           "exec sleep 300'")
        time.sleep(1)
        self.assertFalse(bridge.wait_ready("DLG", timeout=2))
        tm("kill-session", "-t", "DLG")

    def test_drop_if_dead(self):
        tm("new-session", "-d", "-s", "DEAD2", "bash --norc --noprofile")
        old = bridge.claude_running
        bridge.claude_running = lambda n, grace=0, procs=None: old(n, grace=0, procs=procs)
        try:
            self.assertTrue(bridge.drop_if_dead("DEAD2"))
            self.assertNotIn("DEAD2", bridge.live_sessions())
            self.assertFalse(bridge.drop_if_dead("LIVE"))
            self.assertIn("LIVE", bridge.live_sessions())
        finally:
            bridge.claude_running = old


if __name__ == "__main__":
    unittest.main()
