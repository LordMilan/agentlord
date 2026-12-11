"""Unit tests for the fresh-install path: single-machine lease, scripts/setup.py config steps, the Claude token from
config/env.secret (core/config.py + scripts/claude-env.sh), the privacy scan scope. Temp copies only.
Run: python3 core/tests/test_fresh_install.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "core"))
import lease  # noqa: E402


class SingleMachine(unittest.TestCase):
    def test_single_when_no_message_and_no_peer(self):
        self.assertTrue(lease.single({}))
        self.assertTrue(lease.single({"message": "", "peers": {"phone": {"enabled": False}}}))
        self.assertFalse(lease.single({"message": "spaces/x/messages/y"}))
        self.assertFalse(lease.single({"peers": {"phone": {"ssh": "phone"}}}))

    def test_single_machine_is_always_active(self):
        with mock.patch.object(lease, "conf", lambda: {"failover_s": 600, "pins": {}}), \
                mock.patch.object(lease, "cache", lambda: {}):
            self.assertTrue(lease.is_active("gchat-bridge"))
        with mock.patch.object(lease, "conf", lambda: {"failover_s": 600, "pins": {}, "message": "m"}), \
                mock.patch.object(lease, "cache", lambda: {}):
            self.assertFalse(lease.is_active("gchat-bridge"))  # a phone setup still needs the lease


class Copy(unittest.TestCase):
    """A throwaway copy of the repo (code + examples only), so the steps write into a temp config/."""
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fresh-install-test-")
        for d in ("core", "scripts", "config"):
            shutil.copytree(os.path.join(ROOT, d), os.path.join(self.tmp, d),
                            ignore=shutil.ignore_patterns("__pycache__", "local", "*.json", "env.secret", "rules",
                                                          "privacy-words.local"))
        for f in os.listdir(os.path.join(ROOT, "config")):
            if f.endswith(".example.json"):
                shutil.copy(os.path.join(ROOT, "config", f), os.path.join(self.tmp, "config", f))
        self.env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY",
                                                                     "GCHAT_CREDENTIALS")}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_(self, *args, env=None):
        return subprocess.run([sys.executable, os.path.join(self.tmp, "scripts", "setup.py"), *args],
                              capture_output=True, text=True, env=env or self.env, timeout=60)

    def j(self, name, sub=""):
        with open(os.path.join(self.tmp, "config", sub, name + ".json")) as f:
            return json.load(f)


class SetupSteps(Copy):
    def test_owner_brand_conn_safety(self):
        self.assertEqual(self.run_("owner", "Alex Example", "--tz", "Europe/Berlin", "--claude-dir", "~/.claude-work")
                         .returncode, 0)
        o = self.j("owner")
        self.assertEqual((o["name"], o["timezone"]), ("Alex Example", "Europe/Berlin"))
        self.assertEqual(o["claude_config_dirs"], [os.path.expanduser("~/.claude-work")])
        self.assertNotIn("_doc", o)
        self.run_("brand", "Desk")
        self.assertEqual(self.j("brand")["title"], "Desk")
        self.run_("conn", "teams", "on", "--alias", "CLIENT", "--notes-chat", "48:notes")
        self.run_("conn", "gchat", "on", "--poll", "20")
        c = self.j("connections")["connections"]
        self.assertEqual((c["teams"]["enabled"], c["teams"]["notes_chat"]), (True, "48:notes"))
        self.assertEqual((c["gchat"]["enabled"], c["gchat"]["poll_s"]), (True, 20))
        self.assertFalse(c["telegram"]["enabled"])
        r = self.run_("safety", "--teammate", "default", "--limits", "suggested")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s = self.j("safety", "local")
        self.assertEqual(s["profiles"]["teammate"]["permission"], "default")
        self.assertTrue(s["profiles"]["teammate"]["limits"])

    def test_gchat_cred_copy_is_private(self):
        src = os.path.join(self.tmp, "cred.json")
        with open(src, "w") as f:
            json.dump({"token": "fake"}, f)
        r = self.run_("gchat-cred", src)
        self.assertEqual(r.returncode, 0, r.stderr)
        dst = os.path.join(self.tmp, "config", "local", "google-owner.json")
        self.assertEqual(os.stat(dst).st_mode & 0o777, 0o600)
        self.assertEqual(self.j("people")["owner"]["credentials"], dst)
        self.assertNotIn("fake", r.stdout)

    def test_secrets_names_only_and_pair_code(self):
        sec = os.path.join(self.tmp, "config", "env.secret")
        with open(sec, "w") as f:
            f.write("CLAUDE_CODE_OAUTH_TOKEN=sk-fake-value-123\nTELEGRAM_BOT_TOKEN=\n")
        os.chmod(sec, 0o600)
        r = self.run_("telegram-pair")
        self.assertIn("pair-", r.stdout)
        out = self.run_("secrets").stdout
        self.assertNotIn("sk-fake-value-123", out)
        self.assertIn("CLAUDE_CODE_OAUTH_TOKEN", out)
        self.assertIn("TELEGRAM_PAIR_CODE", out)
        self.assertEqual(os.stat(sec).st_mode & 0o777, 0o600)


class SetupSafety(Copy):
    def test_people_starts_empty_not_from_example(self):
        src = os.path.join(self.tmp, "cred.json")
        with open(src, "w") as f:
            json.dump({"token": "fake"}, f)
        self.run_("gchat-cred", src)
        p = self.j("people")
        self.assertEqual(p["people"], {})
        self.assertEqual(p["chat_orders"]["spaces"], {})
        self.assertEqual(p["chat_orders"]["senders"], [])

    def test_create_space_needs_yes(self):
        r = self.run_("gchat-notes", "--create", "Claude notes")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("--yes", r.stdout)

    def test_route_folder_equal_to_default_is_listed_once(self):
        """2026-12-11: owner without --claude-dir, then `workdir default ... --config-dir ~/.claude` while
        CLAUDE_CONFIG_DIR=~/.claude: owner.json got the same folder twice."""
        home = tempfile.mkdtemp(prefix="fi-home-")
        try:
            os.makedirs(os.path.join(home, ".claude")); os.makedirs(os.path.join(home, "proj"))
            env = dict(self.env, HOME=home, CLAUDE_CONFIG_DIR=os.path.join(home, ".claude"))
            self.assertEqual(self.run_("owner", "Alex", "--tz", "UTC", env=env).returncode, 0)
            r = self.run_("workdir", "default", os.path.join(home, "proj"), "--config-dir", "~/.claude", env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(self.j("owner")["claude_config_dirs"], [os.path.join(home, ".claude")])
            o = self.j("owner"); o["claude_config_dirs"] = ["~/.claude", os.path.join(home, ".claude")]
            with open(os.path.join(self.tmp, "config", "owner.json"), "w") as f:
                json.dump(o, f)
            code = "import sys;sys.path.insert(0,%r);import config;print(len(config.claude_dirs()))" % \
                os.path.join(self.tmp, "core")
            out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env).stdout
            self.assertEqual(out.strip(), "1")  # an existing duplicate counts once
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def test_check_accepts_its_own_dashboard_on_the_port(self):
        import socket as so
        srv = so.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1); port = srv.getsockname()[1]
        os.makedirs(os.path.join(self.tmp, "run", "pids"), exist_ok=True)
        os.makedirs(os.path.join(self.tmp, "dashboard"), exist_ok=True)
        fake = os.path.join(self.tmp, "dashboard", "laptop_server.py")
        with open(fake, "w") as f:
            f.write("import time\ntime.sleep(120)\n")
        p = subprocess.Popen([sys.executable, "dashboard/laptop_server.py"], cwd=self.tmp)
        try:
            env = dict(self.env, DASH_PORT=str(port))
            line = lambda: [x for x in self.run_("check", env=env).stdout.splitlines() if "dashboard port" in x][0]
            first = line()
            self.assertTrue(first.startswith("MISS"), first)  # someone else's server on the port
            with open(os.path.join(self.tmp, "run", "pids", "dashboard.pid"), "w") as f:
                f.write(str(p.pid))
            second = line()
            self.assertTrue(second.startswith("ok") and "this AgentLord" in second, second)
        finally:
            p.kill(); srv.close()

    def test_folder_only_inside_home(self):
        self.assertEqual(self.run_("folder", "/etc/agentlord-x").returncode, 1)

    def test_check_prints_folder_and_timezone(self):
        out = self.run_("check").stdout
        self.assertIn("Claude folder of this session", out)
        self.assertIn("timezone (detected)", out)


class TokenFromEnvSecret(Copy):
    def setUp(self):
        super().setUp()
        sec = os.path.join(self.tmp, "config", "env.secret")
        with open(sec, "w") as f:
            f.write('CLAUDE_CODE_OAUTH_TOKEN="sk-fake-xyz"\n')
        os.chmod(sec, 0o600)

    def test_config_import_loads_it_and_env_wins(self):
        code = "import sys,os;sys.path.insert(0,%r);import config;print(os.environ.get('CLAUDE_CODE_OAUTH_TOKEN'))" \
            % os.path.join(self.tmp, "core")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=self.env).stdout.strip()
        self.assertEqual(out, "sk-fake-xyz")
        env = dict(self.env, CLAUDE_CODE_OAUTH_TOKEN="mine")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env).stdout.strip()
        self.assertEqual(out, "mine")

    def test_worker_shell_helper(self):
        sh = os.path.join(self.tmp, "scripts", "claude-env.sh")
        r = subprocess.run(["bash", "-c", "set -u; . %s; echo \"[$CLAUDE_CODE_OAUTH_TOKEN]\"" % sh],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.stdout.strip(), "[sk-fake-xyz]")

    def test_check_counts_the_token_as_a_login(self):
        r = self.run_("check")
        line = [x for x in r.stdout.splitlines() if "Claude login" in x]
        self.assertTrue(line and line[0].startswith("ok"), r.stdout)
        self.assertNotIn("sk-fake-xyz", r.stdout)


class ScriptStates(unittest.TestCase):
    def test_pid_file_of_a_running_script_counts_as_active(self):
        sys.path.insert(0, os.path.join(ROOT, "dashboard"))
        import laptop_server as ls
        t = tempfile.mkdtemp(prefix="script-states-")
        try:
            os.makedirs(os.path.join(t, "pids"))
            p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "gchat_bridge.py"])
            with open(os.path.join(t, "pids", "gchat-bridge.pid"), "w") as f:
                f.write(str(p.pid))
            with open(os.path.join(t, "pids", "chat-orders.pid"), "w") as f:
                f.write(str(p.pid))  # a pid that runs something else: not counted
            with mock.patch.object(ls, "RUN", t):
                st = ls.script_states()
            p.kill()
            self.assertEqual(st["bot-gchat"]["ActiveState"], "active")
            self.assertNotIn("bot-chat-orders", st)
        finally:
            shutil.rmtree(t, ignore_errors=True)


class NotNeededBotsNeverStart(Copy):
    def test_agentlord_sh_skips_not_needed_bots(self):
        self.assertEqual(self.run_("conn", "teams", "on", "--alias", "CLIENT", "--poll", "60").returncode, 0)
        sh = os.path.join(self.tmp, "scripts", "agentlord.sh")
        st = lambda: subprocess.run(["bash", sh, "status"], capture_output=True, text=True, env=self.env,
                                    timeout=60).stdout
        self.assertIn("teams-keeper", st())
        r = subprocess.run([sys.executable, os.path.join(self.tmp, "core", "needed.py"), "off", "teams-keeper"],
                           capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = st()
        self.assertNotIn("teams-keeper", out)
        self.assertIn("teams-requests", out)


class TeamsOnlyInstall(Copy):
    """2026-12-11 (reported by a tester): a Microsoft Teams ONLY install (no Google Chat, no config/people.json).
    chat-orders is the dashboard's task runner: it must import, start and never poll Google Chat."""

    def setUp(self):
        super().setUp()
        shutil.copytree(os.path.join(ROOT, "bots"), os.path.join(self.tmp, "bots"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.sh = os.path.join(self.tmp, "scripts", "agentlord.sh")

    def status(self):
        return subprocess.run(["bash", self.sh, "status"], capture_output=True, text=True, env=self.env,
                              timeout=60).stdout

    def needed(self, *a):
        r = subprocess.run([sys.executable, os.path.join(self.tmp, "core", "needed.py"), *a], capture_output=True,
                           text=True, env=self.env, timeout=60)
        return r

    def test_task_runner_always_started(self):
        self.assertIn("chat-orders", self.status())  # no connector at all: dashboard tasks still need it
        self.assertEqual(self.run_("conn", "teams", "on", "--alias", "CLIENT", "--poll", "60").returncode, 0)
        self.assertEqual(self.needed("off", "gchat").returncode, 0)
        out = self.status()
        self.assertIn("chat-orders", out)
        self.assertIn("teams-requests", out)
        self.assertNotIn("gchat-bridge", out)
        r = self.needed("off", "chat-orders")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("task runner", r.stdout)

    def test_chat_orders_imports_without_people_json(self):
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "config", "people.json")))
        self.assertEqual(self.run_("conn", "teams", "on").returncode, 0)
        self.assertEqual(self.needed("off", "gchat").returncode, 0)
        code = ("import sys; sys.path.insert(0, 'bots'); import chat_orders as c, people; "
                "print(repr((c.SPACES, c.SENDERS, c.DMS, c.NOTES_SPACE, c.gchat_on(), c.chat_spaces(), "
                "people.PEOPLE, people.section('chat_orders'))))")
        r = subprocess.run([sys.executable, "-c", code], cwd=self.tmp, capture_output=True, text=True, env=self.env,
                           timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual(r.stdout.strip().splitlines()[-1], "({}, {}, {}, '', False, [], {}, {})")

    def test_gchat_spaces_polled_only_when_gchat_is_on(self):
        with open(os.path.join(self.tmp, "config", "people.json"), "w") as f:
            json.dump({"people": {"zed": {"name": "Zed", "user": "users/1", "dm": "spaces/DM1"}},
                       "chat_orders": {"spaces": {"spaces/S1": "Team"}, "senders": ["zed", "ghost"],
                                       "dms": ["zed"]}}, f)
        code = ("import sys; sys.path.insert(0, 'bots'); import chat_orders as c; "
                "print(repr((sorted(c.chat_spaces()), c.SENDERS)))")
        run = lambda: subprocess.run([sys.executable, "-c", code], cwd=self.tmp, capture_output=True, text=True,
                                     env=self.env, timeout=60)
        r = run()  # spaces configured but the gchat connector is off
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual(r.stdout.strip().splitlines()[-1], "([], {'users/1': 'Zed'})")  # unknown "ghost" skipped
        self.assertEqual(self.run_("conn", "gchat", "on").returncode, 0)
        self.assertEqual(run().stdout.strip().splitlines()[-1], "(['spaces/DM1', 'spaces/S1'], {'users/1': 'Zed'})")
        self.assertEqual(self.needed("off", "gchat").returncode, 0)
        self.assertEqual(run().stdout.strip().splitlines()[-1], "([], {'users/1': 'Zed'})")


class OwnerSessionNeverInHome(unittest.TestCase):
    """Claude never keeps "trust this folder" for the home folder, so a bot-started owner session there hangs."""
    def test_home_goes_to_default_project(self):
        sys.path.insert(0, os.path.join(ROOT, "core"))
        import bridge
        import workdirs
        home = tempfile.mkdtemp(prefix="owner-home-")
        proj = os.path.join(home, "projects", "demo")
        os.makedirs(proj)
        try:
            with mock.patch.dict(os.environ, {"HOME": home}):
                with mock.patch.object(workdirs, "resolve", lambda **k: {"cwd": proj}):
                    self.assertEqual(bridge.owner_cwd("~"), proj)
                    self.assertEqual(bridge.owner_cwd(home), proj)
                    other = os.path.join(home, "other")
                    self.assertEqual(bridge.owner_cwd(other), other)  # an explicit folder is kept
                with mock.patch.object(workdirs, "resolve", lambda **k: {"cwd": home}):
                    self.assertEqual(bridge.owner_cwd("~"), "~")  # nothing better: unchanged
        finally:
            shutil.rmtree(home, ignore_errors=True)


class OwnerSessionResumesItsOwnChat(unittest.TestCase):
    """--continue took the folder's latest chat (a teammate worker's); the owner session resumes its own id."""
    def test_own_session_needs_its_transcript(self):
        sys.path.insert(0, os.path.join(ROOT, "core"))
        import bridge
        import workdirs
        t = tempfile.mkdtemp(prefix="own-sid-")
        try:
            cdir, cwd = os.path.join(t, "cfg"), os.path.join(t, "proj")
            sid = "0f8e7d6c-5b4a-4c3d-9e8f-abcdefabcdef"
            f = os.path.join(t, "MAIN.sid")
            self.assertIsNone(bridge._own_session(f, cwd, cdir))  # no sid file
            with open(f, "w") as fh:
                fh.write(sid + "\n")
            self.assertIsNone(bridge._own_session(f, cwd, cdir))  # no transcript
            tx = os.path.join(cdir, "projects", workdirs.encode(cwd))
            os.makedirs(tx)
            open(os.path.join(tx, sid + ".jsonl"), "w").close()
            self.assertEqual(bridge._own_session(f, cwd, cdir), sid)
            with open(f, "w") as fh:
                fh.write("../../etc/passwd")
            self.assertIsNone(bridge._own_session(f, cwd, cdir))
        finally:
            shutil.rmtree(t, ignore_errors=True)


class Fresh2Edges(Copy):
    def _setup(self):
        sys.path.insert(0, os.path.join(self.tmp, "scripts"))
        sys.path.insert(0, os.path.join(self.tmp, "core"))
        import importlib.util
        spec = importlib.util.spec_from_file_location("setup_copy", os.path.join(self.tmp, "scripts", "setup.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    def test_timezone_legacy_names(self):
        m = self._setup()
        self.assertEqual(m.tz_canonical("Asia/Calcutta", links={}), "Asia/Kolkata")  # fallback map
        self.assertEqual(m.tz_canonical("Europe/Kiev", links={"Europe/Kiev": "Europe/Kyiv"}), "Europe/Kyiv")
        self.assertEqual(m.tz_canonical("Europe/Berlin", links={}), "Europe/Berlin")
        self.assertEqual(m.tz_canonical("Etc/UTC", links={}), "UTC")
        self.assertEqual(self.run_("owner", "Alex", "--tz", "Asia/Calcutta").returncode, 0)
        self.assertEqual(self.j("owner")["timezone"], "Asia/Kolkata")

    def test_notes_space_is_reused(self):
        m = self._setup()

        class G:
            posted = []

            def api(self, method, path, body=None, params=None):
                if method == "POST":
                    self.posted.append(path)
                    return {"name": "spaces/NEW"}
                if path == "spaces":
                    return {"spaces": [{"name": "spaces/TEAM", "displayName": "Claude notes"},
                                       {"name": "spaces/MINE", "displayName": "Claude Notes"}]}
                humans = 3 if path.startswith("spaces/TEAM") else 1
                return {"memberships": [{"member": {"type": "HUMAN", "name": "users/%d" % i}} for i in range(humans)]}
        g = G()
        self.assertEqual(m._existing_notes_space(g, "Claude notes"), "spaces/MINE")
        self.assertIsNone(m._existing_notes_space(g, "Other"))
        self.assertEqual(g.posted, [])

    def test_teams_install_is_idempotent(self):
        m = self._setup()
        home = tempfile.mkdtemp(prefix="ti-home-")
        try:
            b = os.path.join(home, "msteams")
            with open(b, "w") as f:
                f.write("#!/bin/sh\necho 0.0.1\n")
            os.chmod(b, 0o755)
            with mock.patch.object(m, "MSTEAMS_BIN", b), mock.patch.object(m, "_teams_signed_in", lambda: True), \
                    mock.patch.object(m.shutil, "which", lambda *_: self.fail("npm must not run")):
                self.assertEqual(m.cmd_teams_install(None), 0)
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def test_session_token_from_the_parent(self):
        code = ("import sys; sys.path.insert(0, %r); sys.path.insert(0, %r); import importlib.util as u; "
                "s = u.spec_from_file_location('s', %r); m = u.module_from_spec(s); s.loader.exec_module(m); "
                "t = m.session_token(); print(t[0] if t else None, len(t[1]) if t else 0)"
                % (os.path.join(self.tmp, "core"), os.path.join(self.tmp, "scripts"),
                   os.path.join(self.tmp, "scripts", "setup.py")))
        env = dict(self.env, CLAUDE_CODE_OAUTH_TOKEN="sk-test-" + "x" * 30)
        r = subprocess.run(["bash", "-c", 'env -u CLAUDE_CODE_OAUTH_TOKEN "$0" -c "$1"; true', sys.executable, code],
                           capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.stdout.split(), ["CLAUDE_CODE_OAUTH_TOKEN", "38"], r.stderr)

    def test_config_dirs_once_per_real_folder(self):
        sys.path.insert(0, os.path.join(ROOT, "core"))
        import workdirs as wd
        home = tempfile.mkdtemp(prefix="cd-home-")
        try:
            os.makedirs(os.path.join(home, ".claude", "projects"))
            os.symlink(os.path.join(home, ".claude"), os.path.join(home, ".claude-link"))
            with mock.patch.object(wd, "HOME", home), \
                    mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": os.path.join(home, ".claude") + "/"}), \
                    mock.patch.object(wd.config, "claude_dirs", lambda: [os.path.join(home, ".claude")]):
                self.assertEqual(len(wd.config_dirs()), 1)
        finally:
            shutil.rmtree(home, ignore_errors=True)


class PrivacyScope(unittest.TestCase):
    def test_ignored_files_do_not_count(self):
        t = tempfile.mkdtemp(prefix="privacy-scope-")
        try:
            subprocess.run(["git", "init", "-q", t], check=True)
            with open(os.path.join(t, ".gitignore"), "w") as f:
                f.write("private.json\n")
            with open(os.path.join(t, "private.json"), "w") as f:
                f.write('{"space": "%s"}\n' % ("spaces/" + "AAAAexample1"))
            scan = [sys.executable, os.path.join(ROOT, "scripts", "privacy_scan.py")]
            env = dict(os.environ, PRIVACY_WORDS="")
            self.assertEqual(subprocess.run(scan + [t], capture_output=True, env=env).returncode, 0)
            self.assertEqual(subprocess.run(scan + ["--all", t], capture_output=True, env=env).returncode, 1)
            with open(os.path.join(t, "tracked.md"), "w") as f:
                f.write("spaces/" + "AAAAexample2\n")
            self.assertEqual(subprocess.run(scan + [t], capture_output=True, env=env).returncode, 1)
        finally:
            shutil.rmtree(t, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=1)
