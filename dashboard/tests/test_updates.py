"""Unit tests: update check + plain update + the Update-with-Claude prompt (core/updates.py).
Fictional data only: throwaway git repos in a temp folder (an "origin" bare repo, a clone that falls behind).
Run: python3 dashboard/tests/test_updates.py"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "core"))
import updates as U  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


ENV = dict(os.environ, GIT_AUTHOR_NAME="Sam Example", GIT_AUTHOR_EMAIL="sam@example.com",
           GIT_COMMITTER_NAME="Sam Example", GIT_COMMITTER_EMAIL="sam@example.com", GIT_CONFIG_GLOBAL="/dev/null")


def git(repo, *a):
    r = subprocess.run(["git", "-C", repo] + list(a), capture_output=True, text=True, env=ENV)
    assert r.returncode == 0, (a, r.stderr)
    return r.stdout.strip()


def commit(repo, name, text, msg):
    open(os.path.join(repo, name), "w").write(text)
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", msg)


# --- parsers ---
check(U.parse_counts("0\t3") == (0, 3), "ahead/behind")
check(U.parse_counts("2 5\n") == (2, 5), "spaces + newline")
try:
    U.parse_counts("fatal: bad revision")
    check(False, "garbage must raise")
except ValueError:
    check(True, "garbage raises")
lg = U.parse_log("abc1234\t2030-01-02T03:04:05+00:00\tfeat: add a widget\tsecond tab\n\nbad line")
check(lg == [{"sha": "abc1234", "date": "2030-01-02", "subject": "feat: add a widget\tsecond tab"}], lg)
check(U.github_web("https://github.com/example-org/demo-app.git") == "https://github.com/example-org/demo-app", "https")
check(U.github_web("git" + "@github.com:example-org/demo-app.git") == "https://github.com/example-org/demo-app", "ssh")  # split: not an email
check(U.github_web("https://x-token" + "@github.com/example-org/demo-app") == "https://github.com/example-org/demo-app", "token stripped")
check(U.github_web("https://gitlab.example.com/a/b.git") == "", "other host")

# restart only touches units of THIS folder
unit = "[Service]\nWorkingDirectory=/srv/agentlord\nExecStart=/usr/bin/python3 /srv/agentlord/bots/chat_orders.py\n"
check(U.unit_in_repo(unit, "/srv/agentlord"), "own unit")
check(U.unit_in_repo(unit, "/srv/agentlord/"), "trailing slash")
check(not U.unit_in_repo(unit, "/srv/agent"), "prefix of another folder")
check(not U.unit_in_repo(unit.replace("/srv/agentlord", "/srv/agentlord-old"), "/srv/agentlord"), "sibling install")

T = tempfile.mkdtemp(prefix="upd-test-")
try:
    # --- not a git clone ---
    plain = os.path.join(T, "plain")
    os.makedirs(plain)
    r = U.check(plain, save=False)
    check(not r["ok"] and r["state"] == "no-git" and "Can't check right now" in r["msg"], r)

    # --- origin + a clone ---
    origin, up, me = os.path.join(T, "origin.git"), os.path.join(T, "upstream"), os.path.join(T, "me")
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", origin], check=True, env=ENV)
    subprocess.run(["git", "clone", "-q", origin, up], check=True, env=ENV, capture_output=True)
    git(up, "checkout", "-q", "-b", "main")
    commit(up, "VERSION", "0.1.0\n", "first version")
    commit(up, "app.py", "print('hi')\n", "feat: hello")
    git(up, "push", "-q", "origin", "main")
    subprocess.run(["git", "clone", "-q", origin, me], check=True, env=ENV, capture_output=True)

    r = U.check(me, save=False)
    check(r["ok"] and r["state"] == "current" and r["behind"] == 0 and r["ahead"] == 0, r)
    check(r["msg"] == "Up to date." and r["current"]["version"] == "0.1.0" and r["compare"] == "", r)

    # upstream moves on: 3 new commits + a new VERSION
    commit(up, "app.py", "print('hi there')\n", "fix: friendlier greeting")
    commit(up, "docs.md", "# docs\n", "docs: add a guide")
    commit(up, "VERSION", "0.2.0\n", "release 0.2.0")
    git(up, "push", "-q", "origin", "main")
    r = U.check(me, save=False)
    check(r["ok"] and r["state"] == "behind" and r["behind"] == 3 and r["ahead"] == 0, r)
    check([c["subject"] for c in r["commits"]] == ["release 0.2.0", "docs: add a guide", "fix: friendlier greeting"], r["commits"])
    check(r["latest"]["version"] == "0.2.0" and r["current"]["version"] == "0.1.0", r)
    check(r["msg"].startswith("3 updates available."), r["msg"])

    # more than 15 new commits: the list is capped
    for i in range(14):
        commit(up, "n.txt", str(i), "chore: step %d" % i)
    git(up, "push", "-q", "origin", "main")
    r = U.check(me, save=False)
    check(r["behind"] == 17 and r["updates"] == 17 and len(r["commits"]) == U.MAX_SUBJECTS, (r["behind"], len(r["commits"])))

    # local uncommitted change: reported, "updating keeps them"
    open(os.path.join(me, "app.py"), "w").write("print('my tweak')\n")
    r = U.check(me, save=False)
    check(r["changes"] == ["app.py"] and "updating keeps them" in r["msg"], r)

    # plain update keeps the local change when it does not clash
    git(me, "checkout", "-q", "app.py")
    open(os.path.join(me, "VERSION"), "a").write("# local note\n")  # clashes with 0.2.0 -> kept in stash
    okk, msg = U.update_now(me, restart=False)
    check(okk and "Updated" in msg and "git stash" in msg, msg)
    check(git(me, "stash", "list") != "", "clashing change is safe in the stash")
    check("<<<<<<<" not in open(os.path.join(me, "VERSION")).read() and git(me, "status", "--porcelain") == "",
          "no conflict markers left behind")
    git(me, "stash", "drop", "-q")
    check(U.check(me, save=False)["behind"] == 0, "up to date after update")

    commit(up, "more.txt", "x", "feat: more")
    git(up, "push", "-q", "origin", "main")
    open(os.path.join(me, "docs.md"), "a").write("my own line\n")
    okk, msg = U.update_now(me, restart=False)
    check(okk and "back in place" in msg, msg)
    check("my own line" in open(os.path.join(me, "docs.md")).read(), "local change restored")
    git(me, "checkout", "-q", "docs.md")

    # own commits + behind: plain update refuses (Claude rebases instead)
    commit(me, "mine.txt", "x", "my own commit")
    commit(up, "later.txt", "y", "feat: later")
    git(up, "push", "-q", "origin", "main")
    r = U.check(me, save=False)
    check(r["ahead"] == 1 and r["behind"] == 1 and "of its own" in r["msg"], r)
    okk, msg = U.update_now(me, restart=False)
    check(not okk and "Update / install with Claude" in msg, msg)

    # a pull-request merge upstream: "updates" counts the real change, not the merge commit
    git(up, "checkout", "-q", "-b", "side")
    commit(up, "side.txt", "z", "feat: side change")
    git(up, "checkout", "-q", "main")
    git(up, "merge", "-q", "--no-ff", "-m", "Merge pull request #9 from example-org/side", "side")
    git(up, "push", "-q", "origin", "main")
    r = U.check(me, save=False)
    check(r["behind"] == 3 and r["updates"] == 2 and r["msg"].startswith("2 updates available."), r)
    check(sorted(c["subject"] for c in r["commits"]) == ["feat: later", "feat: side change"], r["commits"])

    # offline: origin unreachable -> friendly message, no exception
    git(me, "remote", "set-url", "origin", os.path.join(T, "gone.git"))
    r = U.check(me, save=False)
    check(not r["ok"] and r["state"] == "offline" and "Can't check right now" in r["msg"], r)
    okk, msg = U.update_now(me, restart=False)
    check(not okk and "Can't check right now" in msg, msg)

    # --- the Update / install with Claude prompt ---
    st = {"ok": True, "behind": 4, "ahead": 0, "changes": ["dashboard/ui.py"],
          "current": {"sha": "abc1234", "date": "2030-01-02", "version": "0.1.0"}}
    p = U.prompt("http://localhost:8975", "/srv/agentlord", st)
    for key in ("git pull --ff-only", "git stash push", "CHANGELOG.md", "INSTALL_WITH_AI.md", "Updating",
                "scripts/setup.py check", "scripts/agentlord.sh restart", "NEVER bot-tmux", "AskUserQuestion",
                "dashboard/tests", "config/local/", "config/env.secret", "people.json", "never `reset --hard`",
                "Do you trust the files in this folder?", "http://localhost:8975/api/status", "plain words",
                "/srv/agentlord", "4 update(s) available", "local changes in: dashboard/ui.py",
                "finish or repair"):
        check(key in p, "prompt is missing: " + key)
    check("{" not in p.replace("{}", ""), "no unfilled placeholder")
    check(len(p) < 8000, "fits a worker request")
    p2 = U.prompt("", "/x", {"ok": False, "msg": "Can't check right now: offline."})
    check("Can't check right now" in p2 and "http://localhost:8899" in p2, p2[:200])
finally:
    shutil.rmtree(T, ignore_errors=True)

print("test_updates: %d checks passed" % ok)
