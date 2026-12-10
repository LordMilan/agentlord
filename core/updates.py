"""Check for updates + update AgentLord (Settings > About).

check()        git fetch --quiet, then compare HEAD with origin's default branch: behind / ahead counts, the new
               commit subjects (max 15), a GitHub compare link, local uncommitted changes. Offline or no git = a
               friendly "can't check right now". The result is cached in run/update-check.json.
cached()       the last result (no network); the dashboard reads this for the badge.
start_daily()  background thread in the dashboard server: one check a day (public repo, no token needed).
update_now()   the plain "Update now (no Claude)": keep local changes (stash), fast-forward to origin, put the
               changes back, restart the bots. Refuses when the copy has its own commits (Update with Claude then).
prompt()       the "Update / install with Claude" worker prompt: update AND finish / repair the install.

CLI: python3 core/updates.py [check|cached|now --no-restart|prompt]
"""
import json
import os
import re
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
CACHE = os.path.join(ROOT, "run", "update-check.json")
MAX_SUBJECTS = 15
DAY = 86400
_lock = threading.Lock()


def _git(repo, *args, timeout=20):
    """(rc, stdout) of one git command; rc 127 when git is missing, 124 on a timeout. Never prompts."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="true", LC_ALL="C")
    try:
        r = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL, env=env)
        return r.returncode, (r.stdout or "").rstrip() + ("" if r.returncode == 0 else "\n" + (r.stderr or "").strip())
    except FileNotFoundError:
        return 127, "git is not installed"
    except subprocess.TimeoutExpired:
        return 124, "timed out"


def parse_counts(out):
    """`git rev-list --left-right --count HEAD...origin/main` -> (ahead, behind)."""
    m = re.match(r"\s*(\d+)\s+(\d+)\s*$", out or "")
    if not m:
        raise ValueError("unexpected rev-list output: %r" % out)
    return int(m.group(1)), int(m.group(2))


def parse_log(out):
    """`git log --format=%h%x09%cI%x09%s` lines -> [{sha, date, subject}]."""
    res = []
    for ln in (out or "").splitlines():
        p = ln.split("\t", 2)
        if len(p) == 3 and p[0]:
            res.append({"sha": p[0], "date": p[1][:10], "subject": p[2]})
    return res


def github_web(url):
    """git remote URL -> https://github.com/<owner>/<repo>, or '' for other hosts."""
    m = re.match(r"^(?:https?://(?:[^@/]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)([\w.-]+)/([\w.-]+?)(?:\.git)?/?$",
                 (url or "").strip())
    return "https://github.com/%s/%s" % (m.group(1), m.group(2)) if m else ""


def _default_branch(repo):
    rc, out = _git(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")
    if rc == 0 and out.startswith("origin/"):
        return out[len("origin/"):]
    for b in ("main", "master"):
        if _git(repo, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/" + b)[0] == 0:
            return b
    return ""


def _version(repo, ref=None):
    if ref:
        rc, out = _git(repo, "show", ref + ":VERSION")
        return out.strip().splitlines()[0][:32] if rc == 0 and out.strip() else ""
    try:
        return open(os.path.join(repo, "VERSION")).read().strip().splitlines()[0][:32]
    except Exception:
        return ""


def local_changes(repo):
    """Tracked files changed here (gitignored config never shows up)."""
    rc, out = _git(repo, "status", "--porcelain", "--untracked-files=no")
    return [ln[3:] for ln in out.splitlines() if ln.strip()] if rc == 0 else []


def check(repo=ROOT, fetch=True, save=True):
    """Fetch and compare. Always returns a dict with ok + a plain-words `msg`."""
    now = int(time.time())
    res = {"ok": False, "checked": now, "state": "unknown", "msg": "", "repo": repo}
    rc, out = _git(repo, "rev-parse", "--is-inside-work-tree")
    if rc == 127:
        res.update(state="no-git", msg="Can't check right now: git is not installed on this computer.")
        return _save(res, save, repo)
    if rc != 0 or out.strip() != "true":
        res.update(state="no-git", msg="Can't check right now: this AgentLord folder is not a git clone.")
        return _save(res, save, repo)
    rc, out = _git(repo, "log", "-1", "--format=%h%x09%cI%x09%s")
    cur = (parse_log(out) or [{"sha": "", "date": "", "subject": ""}])[0]
    rc, tag = _git(repo, "describe", "--tags", "--abbrev=0")
    res["current"] = {"sha": cur["sha"], "date": cur["date"], "version": _version(repo),
                      "tag": tag.splitlines()[0] if rc == 0 and tag else ""}
    res["branch"] = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")[1].splitlines()[0]
    res["changes"] = local_changes(repo)
    web = github_web((_git(repo, "config", "--get", "remote.origin.url")[1].splitlines() or [""])[0])
    res["web"] = web
    if fetch:
        rc, out = _git(repo, "fetch", "--quiet", "origin", timeout=45)
        if rc != 0:
            res.update(state="offline", msg="Can't check right now: could not reach the update server (offline?). "
                                            "Try again later.", detail=out[-300:])
            return _save(res, save, repo)
    base = _default_branch(repo)
    if not base:
        res.update(state="no-remote", msg="Can't check right now: this copy has no origin branch to compare with.")
        return _save(res, save, repo)
    ref = "origin/" + base
    res["base"] = base
    rc, out = _git(repo, "rev-list", "--left-right", "--count", "HEAD..." + ref)
    try:
        ahead, behind = parse_counts(out if rc == 0 else "")
    except ValueError:
        res.update(state="error", msg="Can't check right now: git could not compare the versions.")
        return _save(res, save, repo)
    res.update(ahead=ahead, behind=behind)
    rc, out = _git(repo, "log", "-%d" % MAX_SUBJECTS, "--no-merges", "--format=%h%x09%cI%x09%s", "HEAD.." + ref)
    res["commits"] = parse_log(out) if rc == 0 else []
    rc, out = _git(repo, "rev-list", "--count", "--no-merges", "HEAD.." + ref)
    # what a person counts as "updates": real changes, not the merge commits of pull requests
    res["updates"] = (int(out) if rc == 0 and out.strip().isdigit() else 0) or behind
    rc, rsha = _git(repo, "rev-parse", "--short", ref)
    res["latest"] = {"sha": rsha if rc == 0 else "", "version": _version(repo, ref)}
    res["compare"] = "%s/compare/%s...%s" % (web, cur["sha"], res["latest"]["sha"] or base) if web and behind else ""
    res["ok"] = True
    if behind:
        n = res["updates"]
        res.update(state="behind", msg="%d update%s available." % (n, "" if n == 1 else "s"))
    else:
        res.update(state="current", msg="Up to date.")
    if ahead:
        res["msg"] += " This copy also has %d commit%s of its own." % (ahead, "" if ahead == 1 else "s")
    if res["changes"]:
        res["msg"] += " You have local changes in %d file%s: updating keeps them." % (
            len(res["changes"]), "" if len(res["changes"]) == 1 else "s")
    return _save(res, save, repo)


def _save(res, save, repo):
    if save and repo == ROOT:
        try:
            os.makedirs(os.path.dirname(CACHE), exist_ok=True)
            tmp = CACHE + ".tmp"
            json.dump(res, open(tmp, "w"))
            os.replace(tmp, CACHE)
        except Exception:
            pass
    return res


def cached():
    try:
        return json.load(open(CACHE))
    except Exception:
        return None


def get(force=False):
    """The dashboard's view: the cache, or a fresh check when forced / none yet. One check at a time."""
    c = cached()
    if c and not force:
        return c
    with _lock:
        return check()


def start_daily(log=None):
    """One check a day in the background (first one a minute after start when the cache is older than a day)."""
    def loop():
        time.sleep(60)
        while True:
            c = cached()
            if not c or time.time() - (c.get("checked") or 0) > DAY:
                try:
                    with _lock:
                        r = check()
                    if log:
                        log("update check: " + r.get("msg", ""))
                except Exception as e:
                    if log:
                        log("update check failed: %s" % e)
            time.sleep(3600)
    threading.Thread(target=loop, daemon=True, name="update-check").start()


def _systemd_units(repo=ROOT):
    """bot-* units that run now FROM THIS FOLDER (another install's units are never touched; never bot-tmux: it holds
    the live Claude workers)."""
    try:
        r = subprocess.run(["systemctl", "--user", "list-units", "bot-*", "--state=active", "--plain", "--no-legend"],
                           capture_output=True, text=True, timeout=10)
    except Exception:
        return []
    res = []
    for ln in r.stdout.splitlines():
        u = ln.split()[0] if ln.strip() else ""
        if not u or u == "bot-tmux.service":
            continue
        try:
            c = subprocess.run(["systemctl", "--user", "cat", u], capture_output=True, text=True, timeout=10).stdout
        except Exception:
            continue
        if unit_in_repo(c, repo):
            res.append(u)
    return res


def unit_in_repo(unit_text, repo):
    """Does this systemd unit (systemctl cat) run code from `repo`? A sibling folder with the same prefix does not count."""
    return bool(re.search(r"(^|[\s=\"'])" + re.escape(repo.rstrip("/")) + r"(/|[\s\"']|$)", unit_text, re.M))


def restart_cmd(repo=ROOT):
    units = _systemd_units(repo)
    if units:
        return ["systemctl", "--user", "restart"] + units, "systemd units: " + " ".join(u.replace(".service", "") for u in units)
    return [os.path.join(repo, "scripts", "agentlord.sh"), "restart"], "scripts/agentlord.sh restart"


def restart_later(repo=ROOT, delay=2):
    """Restart detached from the dashboard (it is one of the processes that get restarted)."""
    argv, what = restart_cmd(repo)
    subprocess.Popen(["bash", "-c", 'sleep %d; exec "$@"' % delay, "restart"] + argv, cwd=repo,
                     stdin=subprocess.DEVNULL, stdout=open(os.path.join(repo, "run", "update-restart.out"), "a"),
                     stderr=subprocess.STDOUT, start_new_session=True)
    return what


def update_now(repo=ROOT, restart=True):
    """Plain update: stash local changes, fast-forward, restore them, restart. Returns (ok, msg)."""
    with _lock:
        st = check(repo, save=False)
    if not st.get("ok"):
        return False, st.get("msg") or "can't check right now"
    if not st.get("behind"):
        return True, "Already up to date."
    if st.get("ahead"):
        return False, ("This copy has %d commit(s) of its own, so a plain fast-forward is not possible. "
                       "Use \"Update / install with Claude\": it rebases and keeps your work." % st["ahead"])
    if st.get("branch") not in (st.get("base"), "HEAD"):
        return False, ("This copy is on branch %s, not %s. Use \"Update / install with Claude\"."
                       % (st.get("branch"), st.get("base")))
    stashed = False
    if st.get("changes"):
        rc, out = _git(repo, "stash", "push", "-m", "agentlord-update %s" % time.strftime("%Y-%m-%d %H:%M"))
        if rc != 0:
            return False, "Could not set your local changes aside: " + out[-200:]
        stashed = True
    rc, out = _git(repo, "merge", "--ff-only", "origin/" + st["base"], timeout=60)
    if rc != 0:
        if stashed:
            _git(repo, "stash", "pop")
        return False, "The update did not apply (nothing changed): " + out[-200:]
    note = ""
    if stashed:
        rc, out = _git(repo, "stash", "pop")
        if rc == 0:
            note = " Your local changes are back in place."
        else:
            # a clash: git kept the stash; leave the files as the update has them (no conflict markers). Safe: every
            # tracked change of the user was stashed above, and untracked files are never touched.
            if "agentlord-update" in _git(repo, "stash", "list", "-1")[1]:
                _git(repo, "reset", "-q", "--hard", "HEAD")
            note = (" Your local changes clash with the update; they are kept safe in `git stash list` "
                    "(\"Update / install with Claude\" merges them).")
    msg = "Updated %s -> %s (%d change%s).%s" % (st["current"]["sha"], st["latest"]["sha"], st["updates"],
                                                "" if st["updates"] == 1 else "s", note)
    if restart:
        msg += " Restarting: " + restart_later(repo) + "."
    if repo == ROOT:
        check(repo, fetch=False)
    return True, msg


PROMPT = """Update / install AgentLord with Claude: bring this AgentLord install up to date AND finish or repair its
setup. The same steps work for an outdated install, a fresh install that was never finished, and a broken one.

AgentLord folder: {repo}
Dashboard: {origin}
State right now: {state}

Work in the AgentLord folder only (use `git -C {repo} ...` and paths under it). Read {repo}/INSTALL_WITH_AI.md,
section "Updating (and finishing or repairing an install)", and follow it. In short:
1. Keep the user's work. Their config is gitignored (config/local/, config/env.secret, config/people.json,
   config/workspaces.json, config/*.json, run/, orders/) and is never touched by git: never delete, reset or
   overwrite it, never print a secret. Tracked files they changed: `git stash push -m agentlord-update`, then put
   them back after the update (`git stash pop`; on a clash, merge by hand and keep their intent).
2. Update: `git fetch --quiet origin`, then `git pull --ff-only`. If this copy has its own commits, rebase them onto
   origin (`git rebase origin/<default branch>`); never `reset --hard`, never force anything, never lose a commit.
3. Read CHANGELOG.md from the old version to the new one ("Update steps" of each version: new dependencies,
   config migrations, new optional bots) and do those steps.
4. Finish / repair the install: `python3 scripts/setup.py check` and fix every missing required item: first
   `python3 scripts/setup.py deps --install` (user-level, no sudo, idempotent), then ask me to run any system-package
   command `check` still prints. Compare with the install rounds in
   INSTALL_WITH_AI.md and finish half-done steps (owner, Claude folder login via `python3 core/claude_login.py`,
   connectors that are on but not signed in). Stop stuck tmux sessions of an older install (a worker sitting on a
   "Do you trust the files in this folder?" or login screen: `tmux kill-session -t <name>` for ORDER-* sessions
   that are idle and done; never kill KEEPER or a session that is working). Keep every login.
5. New choices: only ask (AskUserQuestion, 2-4 options) when the new version needs a decision the user has not made
   (a new REQUIRED setting). New optional bots: just list them; they can be set up later from Settings > Bots.
6. Run the tests: `python3 dashboard/tests/test_updates.py` and the other files in dashboard/tests/, and
   `python3 scripts/privacy_scan.py`.
7. Restart the bots: systemd --user units if they are installed (`systemctl --user restart` the active bot-* units,
   NEVER bot-tmux), otherwise `scripts/agentlord.sh restart`. This chat survives the restart. Then confirm the
   dashboard is back: `curl -s {origin}/api/status` must answer with JSON (retry for 30 s).
8. Tell me in plain words: old version -> new version, what changed for me (3-6 bullets from CHANGELOG.md, no git
   jargon), what you fixed in the install, and anything that still needs me."""


def prompt(origin="", repo=ROOT, st=None):
    st = st if st is not None else (cached() or {})
    cur = st.get("current") or {}
    bits = ["version %s (%s, %s)" % (cur.get("version") or "?", cur.get("sha") or "?", cur.get("date") or "?")]
    if st.get("ok"):
        bits.append("%d update(s) available" % (st.get("updates") or st.get("behind"))
                    if st.get("behind") else "up to date with origin")
        if st.get("ahead"):
            bits.append("%d local commit(s)" % st["ahead"])
    elif st.get("msg"):
        bits.append(st["msg"])
    if st.get("changes"):
        bits.append("local changes in: " + ", ".join(st["changes"][:10]))
    return PROMPT.format(repo=repo, origin=origin or "http://localhost:8899", state="; ".join(bits))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "cached":
        print(json.dumps(cached(), indent=2))
    elif cmd == "now":
        print(update_now(restart="--no-restart" not in sys.argv)[1])
    elif cmd == "prompt":
        print(prompt())
    else:
        print(json.dumps(check(), indent=2))
