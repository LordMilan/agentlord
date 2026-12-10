"""Regression test (2026-12-10): opening a settings page directly by its hash (#conn, #know, #about ...) threw
"Cannot access 'SUB_GRP' before initialization" because the settings script (@@SETJS@@) was injected AFTER the
startup go(). Two halves:
  1. static: in ui.page() the settings script comes before the startup go(), for both hosts;
  2. browser (Playwright + Chromium, skipped with a clear message when not installed): every settings hash loads the
     real page (all /api/* stubbed with empty JSON) without a ReferenceError / SyntaxError.
Run: python3 dashboard/tests/test_deeplinks.py"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(1, HERE)
import ui  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


HASHES = ['home', 'chats', 'needs', 'new', 'settings', 'bots', 'conn', 'groups', 'lease', 'sched', 'know', 'notif',
          'replies', 'workdirs', 'safety', 'stats', 'logs', 'keys', 'about', 'multi']

# ---- 1. static order ----
src = open(os.path.join(os.path.dirname(HERE), "ui.py"), encoding="utf-8").read()
start = src.index("go(PANE?'chats'")
check(src.index("@@SETJS@@") < start, "@@SETJS@@ must be injected before the startup go()")
m = re.search(r"\[('home'[^\]]*)\]\.includes\(h\)", src)
check(m, "startup hash list found")
for h in HASHES:
    check("'%s'" % h in m.group(1), "startup list knows #" + h)
for host in ("laptop", "phone"):
    html = ui.page(host)
    check("@@" not in html.split("<script")[0] and "@@SETJS@@" not in html, host + ": every placeholder filled")
    i_sub, i_go = html.find("const SUB_GRP="), html.find("go(PANE?'chats'")
    check(0 <= i_sub < i_go, host + ": SUB_GRP is defined before the startup go()")

# ---- 2. real browser ----
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("test_deeplinks: %d checks OK (playwright not installed: browser checks skipped; "
          "pip install --user playwright && python3 -m playwright install chromium)" % ok)
    sys.exit(0)

html = ui.page("laptop")
STUB = {"/api/status": {"host": "laptop", "bots": [], "lease": {}}, "/api/activity": {"workers": [], "needs": []}}
try:
    with sync_playwright() as p:
        import browser_util
        b, err = browser_util.launch(p)
        if b is None:
            print("test_deeplinks: %d checks OK (chromium not available: %s; browser checks skipped)" % (ok, err))
            sys.exit(0)
        for h in HASHES:
            pg = b.new_page()
            errs = []
            # ReferenceError / SyntaxError = broken page code (the SUB_GRP bug). TypeErrors from the empty API stubs
            # (fields a real server always sends) are not what this test is about.
            pg.on("pageerror", lambda e, errs=errs: errs.append("%s: %s" % (getattr(e, "name", ""), getattr(e, "message", e)))
                  if getattr(e, "name", "") in ("ReferenceError", "SyntaxError") else None)

            route = browser_util.page_route(html, STUB)
            pg.route("**/*", route)
            pg.goto("http://agentlord.test/#" + h)
            pg.wait_for_timeout(400)
            check(not errs, "#%s: page errors %s" % (h, errs[:2]))
            pg.close()
        b.close()
except SystemExit:
    raise
print("test_deeplinks: %d checks OK (browser: %d hashes)" % (ok, len(HASHES)))
