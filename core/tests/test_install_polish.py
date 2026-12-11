"""Install-interview polish from the 2026-12-11 fresh-install test: one "type something" option, plain project
folders, telling two same-named notes spaces apart, the phone and Teams-keeper questions, `check` saying "Next step"
instead of failing, and Alarm Triage labelled "Claude writes it for you". Temp files only.
Run: python3 core/tests/test_install_polish.py"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "core"))
import needed  # noqa: E402
import workdirs as wd  # noqa: E402

_spec = importlib.util.spec_from_file_location("al_setup", os.path.join(ROOT, "scripts", "setup.py"))
setup = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(setup)
GUIDE = open(os.path.join(ROOT, "INSTALL_WITH_AI.md"), encoding="utf-8").read()


def put(path, text=""):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class OneOtherOption(unittest.TestCase):
    def test_guide_forbids_a_second_other(self):
        self.assertIn('**Never add your own "Other" option**', GUIDE)
        self.assertIn('"Type something else"', GUIDE)

    def test_picker_hides_options_that_only_mean_type(self):
        try:
            import deps
            node = deps.find_node()
        except Exception:
            node = shutil.which("node")
        if not node:
            self.skipTest("node not found")
        src = open(os.path.join(ROOT, "dashboard", "chatui.py"), encoding="utf-8").read()
        js = re.search(r"const IV_OTHER=.*?\n", src).group(0) + re.search(r"function ivOpts\(q\)\{.*?\n", src).group(0)
        qs = [{"options": [{"label": "AgentLord"}, {"label": "Use another name"}, {"label": "Other"}]},
              {"options": [{"label": "No, just this computer"}, {"label": "Something else"}, {"label": "Otherworld"}]},
              {"options": [{"label": "Other"}]}]
        out = subprocess.run([node, "-e", js + "console.log(JSON.stringify(%s.map(q=>ivOpts(q).options.map(o=>o.label))))"
                              % json.dumps(qs)], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [["AgentLord"], ["No, just this computer", "Otherworld"], ["Other"]])


class PlainFolders(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="polish-home-")
        for p in ("code/api/.git", "work/notes-site", "work/py-tool", "work/claude-only", "node_modules/x",
                  "work/py-tool/sub/.git", "empty/dir"):
            os.makedirs(os.path.join(self.home, p))
        put(os.path.join(self.home, "work/notes-site/package.json"), "{}")
        put(os.path.join(self.home, "work/py-tool/pyproject.toml"), "")
        put(os.path.join(self.home, "work/claude-only/CLAUDE.md"), "# x")
        put(os.path.join(self.home, "node_modules/x/package.json"), "{}")

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def test_plain_folders_are_candidates(self):
        got = dict(wd.project_dirs(self.home, 3))
        h = self.home
        self.assertEqual(got, {h + "/code/api": "git", h + "/work/notes-site": "folder", h + "/work/py-tool": "folder",
                               h + "/work/claude-only": "folder"})  # never inside a project, never node_modules
        self.assertEqual(wd.git_repos(self.home, 3), [h + "/code/api"])
        c = {e["path"]: e for e in wd.candidates(home=self.home, launch_dir=h + "/empty", dirs=[])}
        self.assertIn("folder", c[h + "/work/py-tool"]["sources"])
        self.assertEqual(c[h + "/work/claude-only"]["claude_md"], ["CLAUDE.md"])

    def test_claude_project_dir_without_a_cwd_line(self):
        cfg = os.path.join(self.home, ".claude")
        target = os.path.join(self.home, "work", "my.app_v2")
        os.makedirs(target)
        pd = os.path.join(cfg, "projects", wd.encode(target))
        os.makedirs(os.path.join(pd, "memory"))
        put(os.path.join(pd, "s1.jsonl"), '{"type":"summary"}\n')  # no "cwd" in it
        self.assertEqual(wd.decode(wd.encode(target)), os.path.realpath(target))
        self.assertIn(os.path.realpath(target), wd.history_folders(cfg))
        self.assertIsNone(wd.decode("-no-such-folder-anywhere-x9"))

    def test_guide_mentions_plain_folders(self):
        self.assertIn("plain folders with a `CLAUDE.md`, `package.json`, `pyproject.toml`", GUIDE)


class NotesSpaces(unittest.TestCase):
    SP = [{"name": "spaces/A-old111", "spaceType": "SPACE", "displayName": "Claude notes",
           "createTime": "2026-12-01T10:00:00Z", "membershipCount": {"joinedDirectHumanUserCount": 1}},
          {"name": "spaces/B-new222", "spaceType": "SPACE", "displayName": "Claude notes",
           "createTime": "2026-12-11T09:00:00Z", "membershipCount": {"joinedDirectHumanUserCount": 2}},
          {"name": "spaces/C-team33", "spaceType": "SPACE", "displayName": "Team"}]

    def test_same_name_spaces_can_be_told_apart(self):
        lines = setup.space_lines(self.SP, current="spaces/B-new222")
        self.assertTrue(lines[0].startswith("spaces/B-new222"), lines)  # the one in the config first
        self.assertIn("[...new222, created 2026-12-11, 2 members] (your notes space now)", lines[0])
        self.assertIn("[...old111, created 2026-12-01, 1 member]", lines[1])
        self.assertTrue(lines[2].endswith("Team"), lines[2])  # unique names stay plain

    def test_reuse_prefers_the_configured_space(self):
        d = tempfile.mkdtemp(prefix="polish-conf-")
        try:
            put(os.path.join(d, "people.json"), json.dumps({"chat_orders": {"notes_space": "spaces/B-new222"}}))

            class G:
                def api(self, method, path, body=None, params=None):
                    if path == "spaces":
                        return {"spaces": NotesSpaces.SP}
                    return {"memberships": [{"member": {"type": "HUMAN", "name": "users/1"}}]}
            with mock.patch.object(setup, "CONF", d):
                self.assertEqual(setup._existing_notes_space(G(), "claude notes"), "spaces/B-new222")
                os.remove(os.path.join(d, "people.json"))
                self.assertEqual(setup._existing_notes_space(G(), "claude notes"), "spaces/A-old111")
        finally:
            shutil.rmtree(d)


class PhoneAndKeeper(unittest.TestCase):
    def test_phone_question_defaults_to_no(self):
        self.assertIn("**A phone as a second computer?**", GUIDE)
        self.assertIn("**No, just this computer (Recommended)**", GUIDE)
        self.assertIn("do not offer the phone again in Round 5", GUIDE)

    def test_running_keeper_is_reused(self):
        self.assertIn("**Reuse that Teams login (Recommended)**", GUIDE)
        self.assertIn("Never offer a second keeper", GUIDE)


class TeamsOnlyInterview(unittest.TestCase):
    """2026-12-11 (reported by a tester, Teams-only install): the interview stopped after the long browser install,
    the Telegram step was not interviewed, and Google Chat-less installs never got the task runner."""

    def round_(self, title):
        a = GUIDE.index(title)
        b = GUIDE.index("\n### ", a + 1)
        return GUIDE[a:b]

    def test_checklist_and_resume_after_installs(self):
        self.assertIn("**Keep an interview checklist and tick it.**", GUIDE)
        self.assertIn("TodoWrite", GUIDE)
        self.assertIn("**After ANY install step, the very next thing you do is the next unanswered\n  interview "
                      "question of your checklist**", GUIDE)
        self.assertIn("run_in_background", GUIDE)
        self.assertIn("**One decision per question, the recommended option first**", GUIDE)

    def test_browser_only_for_teams(self):
        self.assertIn("**Which features need a browser:** only Microsoft Teams.", GUIDE)
        self.assertIn("never install those for AgentLord", GUIDE)
        r3b = self.round_("### Round 3b")
        self.assertIn("**Install Google Chrome now\n   (Recommended)**", r3b)
        self.assertIn("in the background", r3b)

    def test_telegram_is_a_real_interview(self):
        r3c = self.round_("### Round 3c")
        for key in ("default No", "AskUserQuestion", "@BotFather", "/newbot", "**Done (Recommended)**",
                    "do NOT\n      paste it into this chat", "telegram-pair", "TELEGRAM_BOT_TOKEN set",
                    "TELEGRAM_CHAT_ID set", "tgsend.py", "**Did the test message arrive?**"):
            self.assertIn(key, r3c, key)

    def test_task_runner_always_installed(self):
        self.assertIn("`bot-chat-orders` ALWAYS", GUIDE)
        self.assertIn("**Prove the task runner**", GUIDE)
        self.assertNotIn("`bot-chat-orders` + `bot-gchat`\n  for Google Chat", GUIDE)


class CheckNextStep(unittest.TestCase):
    def test_fresh_check_says_next_step(self):
        tmp = tempfile.mkdtemp(prefix="polish-check-")
        try:
            for d in ("core", "scripts", "config"):
                shutil.copytree(os.path.join(ROOT, d), os.path.join(tmp, d),
                                ignore=shutil.ignore_patterns("__pycache__", "local", "*.json", "env.secret", "rules",
                                                              "privacy-words.local"))
            cdir = os.path.join(tmp, "claude-empty")
            os.makedirs(cdir)
            env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")}
            env.update(CLAUDE_CONFIG_DIR=cdir, DASH_PORT="1")
            r = subprocess.run([sys.executable, os.path.join(tmp, "scripts", "setup.py"), "check"], capture_output=True,
                               text=True, env=env, timeout=120)
            out = r.stdout
            row = next(l for l in out.splitlines() if "Claude login " + cdir in l)
            self.assertTrue(row.startswith("next"), row)  # never a red MISS before the login / token
            self.assertIn("Next step: ", out)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class AlarmTriage(unittest.TestCase):
    def test_unbuilt_label(self):
        d = tempfile.mkdtemp(prefix="polish-root-")
        try:
            self.assertIn("alert-watcher", needed.unbuilt(d))
            os.makedirs(os.path.join(d, "bots"))
            put(os.path.join(d, "bots", "alert_watcher.py"), "")
            self.assertNotIn("alert-watcher", needed.unbuilt(d))
        finally:
            shutil.rmtree(d)
        self.assertIn("unbuilt", needed.summary())
        ui = open(os.path.join(ROOT, "dashboard", "ui.py"), encoding="utf-8").read()
        self.assertIn("Claude writes it for you", ui)
        self.assertIn('"unbuilt": k in nb', ui)
        self.assertIn('Its card says "Claude writes it for you"'.lower(), GUIDE.lower())


if __name__ == "__main__":
    unittest.main()
