"""Unit tests: worker safety (core/safety.py) + the PreToolUse guard (core/guard.py).
Temp config/run dirs only; never touches tmux or live workers. Run: python3 core/tests/test_safety.py"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
CORE = os.path.dirname(HERE)
ROOT = os.path.dirname(CORE)
sys.path.insert(0, CORE)
import config  # noqa: E402
import safety  # noqa: E402
import guard  # noqa: E402

HOME = os.path.expanduser("~")
CL = HOME + "/.local/bin/claude"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="safety-test-")
        self._p = [mock.patch.object(config, "CONFIG", os.path.join(self.tmp, "config")),
                   mock.patch.object(config, "LOCAL", os.path.join(self.tmp, "config", "local")),
                   mock.patch.object(safety, "SETTINGS_DIR", os.path.join(self.tmp, "run", "safety")),
                   mock.patch.object(safety, "GATE_DIR", os.path.join(self.tmp, "run", "safety-gate")),
                   mock.patch.object(safety, "ALWAYS_RO_LAST", [os.path.join(self.tmp, "run", "safety-gate"),
                                                                os.path.join(self.tmp, "run", "safety")])]
        self.accepted = []  # never write the real ~/.claude/settings.json from a test
        self._p.append(mock.patch.object(safety, "accept_bypass", side_effect=lambda d: self.accepted.append(d)))
        for p in self._p:
            p.start()
        os.makedirs(os.path.join(self.tmp, "config"))

    def tearDown(self):
        for p in self._p:
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def prof(self, **kw):
        p = json.loads(json.dumps(safety.DEFAULT_PROFILE))
        p["permission"] = "bypass"  # most tests below check the bypass flag explicitly
        p.update(kw)
        return p


class Defaults(Base):
    def test_defaults_ask_permission_no_sandbox_no_limits(self):
        exp = {"owner": "acceptEdits", "teammate": "default", "remote": "default"}
        for n, p in safety.load().items():
            self.assertEqual(p, safety.DEFAULTS[n], n)
            self.assertEqual(p["permission"], exp[n], n)
            self.assertFalse(p["sandbox"])
            self.assertEqual(p["limits"], [])
            self.assertTrue(safety.is_default(p, n))

    def test_default_lines(self):
        # chat_orders start_worker: teammate workers ask permission
        self.assertEqual(safety.launch_line("teammate", HOME + "/work/acme-api", HOME + "/.claude",
                                            extra=["--session-id", "abc"], claude=CL),
                         CL + " --permission-mode default --session-id abc")
        # activity.resume
        self.assertEqual(safety.launch_line("teammate", "/x", "/y", extra=["--resume", "abc"], claude=CL),
                         CL + " --permission-mode default --resume abc")
        # bridge.start_session: the owner's own sessions accept edits
        self.assertEqual(safety.wrap("owner", "/x", "/y"), [])
        self.assertEqual(safety.claude_args("teammate"), ["--permission-mode", "default"])
        self.assertFalse(os.path.exists(safety.SETTINGS_DIR))  # no --settings file without limits
        # 2026-12-10: the owner's own sessions get the self-tool allow rules (--settings)
        self.assertEqual(safety.launch_line("owner", "/x", "/y", pre=["--continue"], claude=CL),
                         CL + " --continue --permission-mode acceptEdits --settings " + safety.settings_path("owner"))

    def test_own_task_allow(self):
        """2026-12-11: a worker that asks may read ITS OWN task files without a prompt, nothing else."""
        a = safety.own_task_allow("ORDER-0724", "/srv/al")
        self.assertEqual(a, ["--allowedTools", "Read(//srv/al/orders/ORDER-0724-*.md)"])
        self.assertEqual(safety.own_task_allow("bad name; rm -rf /"), [])
        self.assertEqual(safety.own_task_allow(""), [])
        line = safety.launch_line("teammate", "/x", "/y", extra=["--session-id", "abc"] + a, claude=CL)
        self.assertEqual(line, CL + " --permission-mode default --session-id abc --allowedTools "
                               "'Read(//srv/al/orders/ORDER-0724-*.md)'")
        co = open(os.path.join(ROOT, "bots", "chat_orders.py"), encoding="utf-8").read()
        ac = open(os.path.join(ROOT, "dashboard", "activity.py"), encoding="utf-8").read()
        self.assertIn("safety.own_task_allow(name)", co)  # new workers
        self.assertIn("sf.own_task_allow(name", ac)  # resumed workers

    def test_broken_file_means_defaults(self):
        os.makedirs(config.LOCAL)
        open(os.path.join(config.LOCAL, "safety.json"), "w").write("{broken")
        self.assertEqual(safety.profile("teammate"), safety.DEFAULTS["teammate"])


class Modes(Base):
    def test_modes(self):
        for m in ("acceptEdits", "default", "plan"):
            self.assertEqual(safety.claude_args("teammate", self.prof(permission=m)), ["--permission-mode", m])
        self.assertEqual(safety.claude_args("teammate", self.prof(permission="bypass")), ["--dangerously-skip-permissions"])

    def test_limits_add_settings_with_hook(self):
        p = self.prof(limits=[{"pattern": "rm -rf", "reason": "x", "kind": "command"}])
        a = safety.claude_args("teammate", p)
        self.assertEqual(a[0], "--dangerously-skip-permissions")
        self.assertEqual(a[1], "--settings")
        with open(a[2]) as f:
            s = json.load(f)
        h = s["hooks"]["PreToolUse"][0]
        self.assertEqual(h["matcher"], "Bash|Write|Edit|MultiEdit|NotebookEdit")
        self.assertIn("guard.py", h["hooks"][0]["command"])

    def test_reply_hooks_for_owner_sessions(self):
        """reply=True adds the Stop/Notification/StopFailure hooks (hooks/tg-hook.sh) via --settings, without limits
        too, so a Google Chat notes reply works on a fresh Claude config that has no hooks of its own."""
        a = safety.claude_args("owner", self.prof(permission="default"), reply=True)
        self.assertEqual(a[:3], ["--permission-mode", "default", "--settings"])
        with open(a[3]) as f:
            h = json.load(f)["hooks"]
        self.assertNotIn("PreToolUse", h)
        for ev, arg in (("Stop", "stop"), ("Notification", "notify"), ("StopFailure", "fail")):
            c = h[ev][0]["hooks"][0]["command"]
            self.assertTrue(c.endswith(" " + arg), c)
            self.assertIn(os.path.join("hooks", "tg-hook.sh"), c)
            self.assertTrue(os.path.exists(safety.REPLY_HOOK))
        p = self.prof(limits=[{"pattern": "rm -rf", "reason": "x", "kind": "command"}])
        with open(safety.claude_args("owner", p, reply=True)[-1]) as f:
            self.assertEqual(sorted(json.load(f)["hooks"]), ["Notification", "PreToolUse", "Stop", "StopFailure"])
        self.assertNotIn("--settings", safety.claude_args("owner", self.prof(permission="bypass")))
        self.assertNotIn("--settings", safety.claude_args("teammate", self.prof(permission="default")))

    def test_owner_self_tool_allow_rules(self):
        """2026-12-10: the owner's prompting workers get allow rules for the board / setup checks / dashboard GETs;
        dashboard POSTs stay on ask; teammates get none."""
        a = safety.claude_args("owner", self.prof(permission="default"))
        self.assertEqual(a[2], "--settings")
        with open(a[3]) as f:
            perm = json.load(f)["permissions"]
        self.assertIn("Bash(python3 order-board.py list:*)", perm["allow"])
        self.assertIn("Bash(python3 %s list:*)" % os.path.join(safety.ROOT, "order-board.py"), perm["allow"])
        self.assertIn('Bash(curl -s -m 10 -H "X-Dash: 1" http://localhost:*)', perm["allow"])
        self.assertIn("Bash(curl * -d *)", perm["ask"])
        self.assertFalse(any("curl" in r for r in safety.self_allow(owner=False)))


class Sandbox(Base):
    def test_wrap_contains_binds(self):
        p = self.prof(sandbox=True, folders={"rw": ["~/work"], "ro": ["~/.config/gh"], "hidden": ["/mnt/c", "~/.aws/credentials"]})
        a = safety.wrap("teammate", HOME + "/work/acme-api", HOME + "/.claude", p)
        s = " ".join(a)
        self.assertTrue(a[0].endswith("bwrap"))
        for frag in ("--ro-bind / /", "--dev /dev", "--proc /proc", "--bind /tmp /tmp", "--tmpfs " + HOME,
                     "--unshare-pid", "--die-with-parent"):
            self.assertIn(frag, s)
        self.assertEqual(a[-1], "--")
        if os.path.isdir(HOME + "/work"):
            self.assertIn("--bind %s/work %s/work" % (HOME, HOME), s)
        if os.path.isdir(HOME + "/.claude"):
            self.assertIn("--bind %s/.claude" % HOME, s)
        if os.path.isdir(HOME + "/.local"):
            self.assertIn("--ro-bind %s/.local" % HOME, s)
        if os.path.isdir("/mnt/c"):
            self.assertIn("--tmpfs /mnt/c", s)
        if os.path.isfile(HOME + "/.aws/credentials"):
            self.assertIn("--ro-bind /dev/null %s/.aws/credentials" % HOME, s)
        # gate + settings dirs read-only AFTER the rw run/ bind
        gi = a.index(safety.GATE_DIR)
        self.assertEqual(a[gi - 1], "--ro-bind")
        # parents bound before children
        binds = [a[i + 1] for i, x in enumerate(a) if x in ("--bind", "--ro-bind") and a[i + 1] != "/"]
        if HOME + "/work" in binds and HOME + "/work/acme-api" in binds:
            self.assertLess(binds.index(HOME + "/work"), binds.index(HOME + "/work/acme-api"))

    def test_home_as_cwd_is_not_bound(self):
        p = self.prof(sandbox=True, folders={"rw": ["~/work"], "ro": [], "hidden": []})
        a = safety.wrap("owner", HOME, None, p)
        self.assertNotIn("--bind %s %s" % (HOME, HOME), " ".join(a))

    def test_launch_line_sandboxed(self):
        p = self.prof(sandbox=True, folders={"rw": ["~/work"], "ro": [], "hidden": []})
        with mock.patch.object(safety, "profile", return_value=p):
            line = safety.launch_line("teammate", "/tmp", None, extra=["--session-id", "x"], claude=CL)
        self.assertTrue(re.match(r"^\S*bwrap ", line), line)
        self.assertTrue(line.endswith("-- %s --dangerously-skip-permissions --session-id x" % CL), line)

    def test_missing_bwrap_fails_closed(self):
        p = self.prof(sandbox=True, folders={"rw": ["~/work"], "ro": [], "hidden": []})
        with mock.patch.object(safety, "bwrap_path", return_value=None):
            line = safety.launch_line("teammate", "/tmp", None, claude=CL, prof=p)
        self.assertTrue(line.startswith("echo ") and line.endswith("; false"))

    def test_sandbox_off_report(self):
        ok, rep = safety.test_sandbox("teammate")
        self.assertTrue(ok)
        self.assertIn("OFF", rep)


class Validation(Base):
    def v(self, **kw):
        return safety.validate("teammate", self.prof(**kw))[1]

    def test_errors(self):
        self.assertIn("permission", safety.validate("teammate", {"permission": "yolo"})[1])
        self.assertIn("unknown profile", safety.validate("bob", self.prof())[1])
        self.assertIn("absolute", self.v(folders={"rw": ["work"], "ro": [], "hidden": []}))
        self.assertIn("not allowed", self.v(folders={"rw": ["~/work/../other"], "ro": [], "hidden": []}))
        self.assertIn("whole home", self.v(folders={"rw": ["~"], "ro": [], "hidden": []}))
        self.assertIn("read-write", self.v(sandbox=True))
        self.assertIn("bad regex", self.v(limits=[{"pattern": "([", "reason": "x"}]))
        self.assertIn("kind", self.v(limits=[{"pattern": "x", "kind": "url"}]))
        self.assertIn("gate_minutes", self.v(gate_minutes=0))
        self.assertIsNone(self.v(sandbox=True, folders={"rw": ["~/work"], "ro": ["/opt"], "hidden": ["/mnt/c"]}))

    def test_save_and_reset(self):
        ok, msg = safety.save({"profile": "teammate", "data": self.prof(permission="plan", limits=[{"pattern": "x"}])})
        self.assertTrue(ok, msg)
        p = safety.profile("teammate")
        self.assertEqual(p["permission"], "plan")
        self.assertEqual(p["limits"][0]["reason"], "blocked by the owner's limit")
        self.assertEqual(safety.profile("owner"), safety.DEFAULTS["owner"])
        ok, msg = safety.save({"profile": "teammate", "reset": 1})
        self.assertTrue(ok, msg)
        self.assertEqual(safety.profile("teammate"), safety.DEFAULTS["teammate"])
        ok, msg = safety.save({"profile": "teammate", "data": {"permission": "nope"}})
        self.assertFalse(ok)


class Guard(Base):
    P = {"limits": [{"pattern": r"\bterraform\s+destroy\b", "reason": "destroy", "kind": "command"},
                    {"pattern": r"\.ssh/", "reason": "ssh files", "kind": "path"}], "gate_minutes": 30}

    def d(self, tool, **ti):
        return {"tool_name": tool, "tool_input": ti, "_session": "ORDER-1234"}

    def test_blocks_and_permits(self):
        g = safety.GATE_DIR
        self.assertTrue(guard.decide(self.d("Bash", command="cd x && terraform   destroy -auto-approve"), self.P, g)[0])
        self.assertTrue(guard.decide(self.d("Bash", command="TERRAFORM DESTROY"), self.P, g)[0])
        self.assertFalse(guard.decide(self.d("Bash", command="terraform plan"), self.P, g)[0])
        self.assertTrue(guard.decide(self.d("Write", file_path="~/.ssh/config", content="x"), self.P, g)[0])
        self.assertTrue(guard.decide(self.d("Edit", file_path=HOME + "/.ssh/id_rsa"), self.P, g)[0])
        self.assertFalse(guard.decide(self.d("Write", file_path="/tmp/a.txt", content=".ssh/ in content"), self.P, g)[0])
        # a command rule never matches a file path and vice versa
        self.assertFalse(guard.decide(self.d("Write", file_path="/tmp/terraform destroy"), self.P, g)[0])
        self.assertFalse(guard.decide(self.d("Bash", command="cat notes/.ssh/readme"), {"limits": [self.P["limits"][1]]}, g)[0])
        self.assertFalse(guard.decide(self.d("Bash", command="terraform destroy"), {"limits": []}, g)[0])

    def test_gate(self):
        os.makedirs(safety.GATE_DIR, exist_ok=True)
        d = self.d("Bash", command="terraform destroy")
        safety.gate_open("ORDER-1234")
        self.assertFalse(guard.decide(d, self.P, safety.GATE_DIR)[0])
        old = time.time() - 31 * 60
        os.utime(os.path.join(safety.GATE_DIR, "ORDER-1234"), (old, old))
        self.assertTrue(guard.decide(d, self.P, safety.GATE_DIR)[0])  # expired
        self.assertFalse(guard.decide(d, dict(self.P, gate_minutes=60), safety.GATE_DIR)[0])
        safety.gate_close("ORDER-1234")
        self.assertTrue(guard.decide(d, dict(self.P, gate_minutes=60), safety.GATE_DIR)[0])
        self.assertTrue(guard.decide(dict(d, _session="OTHER"), self.P, safety.GATE_DIR)[0])
        self.assertFalse(safety.gate_open("../x")[0])

    def test_tamper_always_blocked(self):
        safety.gate_open("ORDER-1234")
        for ti in ({"command": "touch ~/agentlord/run/safety-gate/ORDER-1234"},
                   {"command": "cat run/safety/settings-teammate.json"},
                   {"command": "echo {} > config/local/safety.json"}):
            self.assertTrue(guard.decide({"tool_name": "Bash", "tool_input": ti, "_session": "ORDER-1234"}, None, "")[0])

    def run_main(self, payload, env):
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(payload))), \
                mock.patch.dict(os.environ, env, clear=False), mock.patch.object(sys, "stderr", io.StringIO()) as err:
            rc = guard.main()
        return rc, err.getvalue()

    def test_main_exit_codes(self):
        safety.save({"profile": "teammate", "data": self.prof(limits=self.P["limits"])})
        rc, err = self.run_main({"tool_name": "Bash", "tool_input": {"command": "terraform destroy"}},
                                {"AGENT_PROFILE": "teammate", "AGENT_SESSION": "ORDER-9"})
        self.assertEqual(rc, 2)
        self.assertIn("destroy", err)
        rc, _ = self.run_main({"tool_name": "Bash", "tool_input": {"command": "ls"}},
                              {"AGENT_PROFILE": "teammate", "AGENT_SESSION": "ORDER-9"})
        self.assertEqual(rc, 0)
        rc, _ = self.run_main({"tool_name": "Bash", "tool_input": {"command": "terraform destroy"}},
                              {"AGENT_PROFILE": "owner", "AGENT_SESSION": "ORDER-9"})  # owner has no limits
        self.assertEqual(rc, 0)
        rc, _ = self.run_main({"tool_name": "Bash", "tool_input": {"command": "touch run/safety-gate/x"}},
                              {"AGENT_PROFILE": "", "AGENT_SESSION": ""})
        self.assertEqual(rc, 2)
        with mock.patch.object(sys, "stdin", io.StringIO("not json")):
            self.assertEqual(guard.main(), 0)  # fail open
        with mock.patch.object(safety, "profile", side_effect=RuntimeError("boom")):
            rc, _ = self.run_main({"tool_name": "Bash", "tool_input": {"command": "terraform destroy"}},
                                  {"AGENT_PROFILE": "teammate"})
        self.assertEqual(rc, 0)  # internal error: fail open

    def test_guard_as_subprocess(self):
        r = subprocess.run([sys.executable, os.path.join(CORE, "guard.py")], input=json.dumps(
            {"tool_name": "Bash", "tool_input": {"command": "echo hi > run/safety-gate/ORDER-1"}}),
            capture_output=True, text=True, env=dict(os.environ, AGENT_PROFILE="teammate"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("dashboard", r.stderr)


class WorkerScripts(Base):
    """The run-*.sh written by chat_orders.start_worker carries the profile's launch line."""

    def test_start_worker_script(self):
        sys.path.insert(0, os.path.join(ROOT, "bots"))
        try:
            import bridge
            import chat_orders as co
        except (Exception, SystemExit) as e:  # people.json etc. missing on a fresh clone
            self.skipTest("chat_orders not importable: %s" % e)
        with mock.patch.object(bridge, "DIR", self.tmp), mock.patch.object(bridge, "tmux", return_value=(0, "")) as tm, \
                mock.patch.object(co.claude_login, "check", return_value=(True, "test")):
            self.assertIsNone(co.start_worker("ORDER-0001", "1"))
            tm.assert_called_once()
            sess = json.load(open(os.path.join(self.tmp, "orders", "ORDER-0001-session.json")))
            self.assertEqual(sess["profile"], "teammate")
            script = open(os.path.join(self.tmp, "run-ORDER-0001.sh")).read()
            self.assertIn("export AGENT_PROFILE=teammate AGENT_SESSION=ORDER-0001\n", script)
            # 2026-12-11: this test ran for the first time once chat_orders imported without people.json (it was
            # skipped before); the launch line also lets the worker read its own task files (safety.own_task_allow)
            self.assertIn("claude --permission-mode default --session-id %s --allowedTools " % sess["session_id"], script)
            self.assertIn("orders/ORDER-0001-*.md)", script)
            co.start_worker("ORDER-0002", "1", profile="owner")
            sess = json.load(open(os.path.join(self.tmp, "orders", "ORDER-0002-session.json")))
            self.assertEqual(sess["profile"], "owner")
            self.assertIn("--permission-mode acceptEdits", open(os.path.join(self.tmp, "run-ORDER-0002.sh")).read())


class BypassAccept(Base):
    """2026-12-10: an owner bypass launch pre-accepts Claude's one-time bypass warning; teammate/remote never."""
    def test_owner_bypass_launch_accepts(self):
        safety.launch_line("owner", self.tmp, "/cfg/a", claude=CL, prof=self.prof())
        self.assertEqual(self.accepted, ["/cfg/a"])

    def test_owner_not_bypass_does_not(self):
        safety.launch_line("owner", self.tmp, "/cfg/a", claude=CL, prof=self.prof(permission="acceptEdits"))
        self.assertEqual(self.accepted, [])

    def test_teammate_and_remote_bypass_never(self):
        for n in ("teammate", "remote"):
            safety.launch_line(n, self.tmp, "/cfg/a", claude=CL, prof=self.prof())
        self.assertEqual(self.accepted, [])

    def test_save_owner_bypass_accepts_every_owner_dir(self):
        with mock.patch.object(safety, "owner_config_dirs", return_value=["/c1", "/c2"]):
            ok, _ = safety.save({"profile": "owner", "data": self.prof()})
            self.assertTrue(ok)
            self.assertEqual(self.accepted, ["/c1", "/c2"])
            safety.save({"profile": "teammate", "data": self.prof()})
            self.assertEqual(self.accepted, ["/c1", "/c2"])


class RemoteAgentBypass(unittest.TestCase):
    """deploy/workspace/remote-agent.sh run: bypass pre-accepts the warning in the worker's config dir; ask does not."""
    def run_agent(self, perm):
        home = tempfile.mkdtemp(prefix="ra-home-")
        self.addCleanup(shutil.rmtree, home, True)
        os.makedirs(os.path.join(home, ".local", "bin"))
        fake = os.path.join(home, ".local", "bin", "claude")
        open(fake, "w").write("#!/bin/sh\necho fake-claude \"$@\" > \"$HOME/claude-args\"\n")
        os.chmod(fake, 0o755)
        cc = os.path.join(home, "cfg")
        os.makedirs(cc)
        json.dump({"model": "x"}, open(os.path.join(cc, "settings.json"), "w"))
        env = {"HOME": home, "PATH": "/usr/bin:/bin", "AGENT_PERMISSION": perm, "AGENT_CLAUDE_CONFIG": cc,
               "AGENT_DIR": os.path.join(home, "agent")}
        subprocess.run(["bash", os.path.join(ROOT, "deploy", "workspace", "remote-agent.sh"), "run", home], env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        return json.load(open(os.path.join(cc, "settings.json"))), open(os.path.join(home, "claude-args")).read()

    def test_bypass_writes_key_keeps_others(self):
        j, args = self.run_agent("bypass")
        self.assertIn("--dangerously-skip-permissions", args)
        self.assertEqual(j, {"model": "x", "skipDangerousModePermissionPrompt": True})

    def test_default_does_not(self):
        j, args = self.run_agent("default")
        self.assertNotIn("--dangerously-skip-permissions", args)
        self.assertEqual(j, {"model": "x"})


class BypassFile(unittest.TestCase):
    """claude_trust.ensure_bypass_accepted: the same key Claude writes when you press "Yes, I accept"."""
    def setUp(self):
        import claude_trust
        self.ct = claude_trust
        self.d = tempfile.mkdtemp(prefix="bypass-test-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_new_file(self):
        ok, _ = self.ct.ensure_bypass_accepted(self.d)
        self.assertTrue(ok)
        self.assertEqual(json.load(open(os.path.join(self.d, "settings.json"))), {"skipDangerousModePermissionPrompt": True})
        self.assertTrue(self.ct.bypass_accepted(self.d))

    def test_keeps_other_keys_and_mode(self):
        f = os.path.join(self.d, "settings.json")
        json.dump({"model": "x", "permissions": {"allow": ["Bash(ls)"]}}, open(f, "w"))
        os.chmod(f, 0o600)
        self.ct.ensure_bypass_accepted(self.d)
        j = json.load(open(f))
        self.assertEqual(j["model"], "x")
        self.assertEqual(j["permissions"], {"allow": ["Bash(ls)"]})
        self.assertIs(j["skipDangerousModePermissionPrompt"], True)
        self.assertEqual(os.stat(f).st_mode & 0o777, 0o600)
        self.assertEqual(self.ct.ensure_bypass_accepted(self.d)[1], "already accepted")
        self.assertEqual([x for x in os.listdir(self.d) if x.startswith(".settings")], [])  # no temp left

    def test_broken_never_raises(self):
        open(os.path.join(self.d, "settings.json"), "w").write("{broken")
        ok, msg = self.ct.ensure_bypass_accepted(self.d)
        self.assertFalse(ok)
        self.assertEqual(open(os.path.join(self.d, "settings.json")).read(), "{broken")

    def test_default_dir(self):
        old = os.environ.pop("CLAUDE_CONFIG_DIR", None)
        try:
            self.assertEqual(self.ct.settings_file(None), os.path.expanduser("~/.claude/settings.json"))
        finally:
            if old is not None:
                os.environ["CLAUDE_CONFIG_DIR"] = old


if __name__ == "__main__":
    unittest.main(verbosity=1)
