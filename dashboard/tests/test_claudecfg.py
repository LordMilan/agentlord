"""Tests: every Configure-with-Claude instruction prompt names only things that exist.
Files / dirs (repo-relative or ~/...), GET endpoints and POST actions (in laptop_server.py / pushsrv.py), systemd units
(deploy/laptop/systemd), every settings page has a box slot and a nav entry. Run: python3 dashboard/tests/test_claudecfg.py"""
import glob, os, re, sys
D = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
ROOT = os.path.dirname(D)
sys.path.insert(0, D)
sys.path.insert(0, os.path.join(ROOT, "core"))
import claudecfg as C
import settingsui
ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


server = open(os.path.join(D, "laptop_server.py")).read()
pushsrv = open(os.path.join(D, "pushsrv.py")).read()
ui = open(os.path.join(D, "ui.py")).read()
units = {f[:-8] for f in os.listdir(os.path.join(ROOT, "deploy", "laptop", "systemd")) if f.endswith(".service")}


def has_action(a):
    pats = ['action == "%s"' % a, '"%s"' % a, "a == \"%s\"" % a]
    return any(p in server for p in pats) or ('a == "%s"' % a) in pushsrv


def path_ok(p):
    q = os.path.expanduser(p) if p.startswith("~") else os.path.join(ROOT, p)
    return os.path.exists(q)


check([k for _, ks in C.ORDER for k in ks] and sorted(k for _, ks in C.ORDER for k in ks) == sorted(C.PAGES), "ORDER covers PAGES exactly")
for k, p in C.PAGES.items():
    check(3 <= len(p["examples"]) <= 5, "%s: 3-5 examples" % k)
    check(all(len(x) <= 90 for x in p["examples"]), "%s: short examples" % k)
    for f in p["files"]:
        check(path_ok(f), "%s: file %s exists" % (k, f))
    for a in p["apis"]:
        check(('"%s"' % a) in server, "%s: GET %s exists on the laptop" % (k, a))
    for a in p["actions"]:
        check(has_action(a), "%s: action %s exists" % (k, a))
    for u in p["units"]:
        check(u in units, "%s: unit %s exists" % (k, u))
    pr = C.prompt(k)
    # every repo path mentioned in the free text exists too
    for m in re.findall(r"(?<![\w/~.-])((?:core|dashboard|bots|config|scripts|docs|deploy|run|orders)/[\w./<>-]+)", pr):
        m = m.rstrip(".,)")
        if "<" in m or m.endswith("/") or m.endswith(".log") or m.startswith(("config/local/", "config/env.secret", "config/workdirs.json", "config/people.json", "config/schedules.json", "config/workspaces.json")):
            continue
        check(path_ok(m) or glob.glob(os.path.join(ROOT, m) + "*"), "%s: path in prompt text exists: %s" % (k, m))
    for m in re.findall(r'\\"action\\":\\"(\w+)\\"|"action":"(\w+)"', pr):
        a = m[0] or m[1]
        check(has_action(a), "%s: action in prompt text exists: %s" % (k, a))
    for m in re.findall(r"(?<![\w-])(bot-[a-z-]+)(?![\w-])", pr):
        check(m in units, "%s: unit in prompt text exists: %s" % (k, m))
    check("AskUserQuestion" in pr and "Co-Authored-By" in pr and "never print" in pr.lower(), "%s: common rules in the prompt" % k)
    check(len(pr) < 6500, "%s: prompt fits the 8000-char worker_request with the ask (%d)" % (k, len(pr)))
    check(('data-cfg="%s"' % k) in ui, "%s: settings page has a Configure-with-Claude slot" % k)
    check(('data-sub="%s"' % k) in settingsui.nav_html(), "%s: in the nav" % k)
    check(('<div class="subp" data-sub="%s"' % k) in ui, "%s: page exists" % k)
# 2026-12-11 (fresh-install e2e): back on the settings page the banner reloads the chat states at once (it said
# "Claude is changing this now (starting)" for ~20 s after the chat said Done) and a running config chat polls every 5 s
_cu = open(os.path.join(ROOT, "dashboard", "chatui.py"), encoding="utf-8").read()
_m = re.search(r"function cfgShow\(pg\)\{.*?\}\}", _cu, re.S)
check(_m and "loadActivity()" in _m.group(0) and "cfgBanner" in _m.group(0), "cfgShow reloads states for the banner")
_cc = open(os.path.join(ROOT, "dashboard", "claudecfg.py"), encoding="utf-8").read()
check("then(cfgBanner);},5000)" in _cc, "running config chat: banner polls every 5 s")
print("test_claudecfg: %d checks OK" % ok)
