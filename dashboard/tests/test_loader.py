"""Browser test (2026-12-10): every view that fetches before it can show anything shows the ONE shared loader
(chatui.py ldrHtml: spinner + label + a rotating tip from dashboard/tips.py) instead of an empty area or
"0 conversations": a chat while /api/chat loads, a person view while /api/person loads, Stats while /api/stats loads,
the multiview picker before the first activity. The API calls are held open, so each view stays in its loading state.
Static checks always run; the browser half is skipped (clear message) without Playwright/Chromium."""
import json
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(1, HERE)
import ui  # noqa: E402
import tips  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


D = os.path.dirname(HERE)
chat = open(os.path.join(D, "chatui.py"), encoding="utf-8").read()
check("function ldrHtml(label)" in chat and "prefers-reduced-motion" in chat, "one shared loader, reduced-motion aware")
check("ldrHtml(CH.mode==='person'" in chat, "chat + person view skeleton use it")
check("ldrHtml('Loading conversations" in chat, "person view never says '0 conversations' while loading")
check("ldrHtml(" in open(os.path.join(D, "statsui.py"), encoding="utf-8").read(), "Stats uses it")
check("ldrHtml(" in open(os.path.join(D, "multiview.py"), encoding="utf-8").read(), "multiview picker uses it")
check(len(tips.TIPS) >= 2, "tips to rotate")

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("test_loader: %d checks OK (playwright not installed: browser checks skipped)" % ok)
    sys.exit(0)
import browser_util  # noqa: E402

html = ui.page("laptop")
STUB = {"/api/status": {"host": "laptop", "bots": [], "lease": {}}, "/api/activity": {"workers": [], "needs": []}}
with sync_playwright() as p:
    b, err = browser_util.launch(p)
    if b is None:
        print("test_loader: %d checks OK (chromium not available: %s; browser checks skipped)" % (ok, err))
        sys.exit(0)

    def opened(hash_, delay):
        pg = b.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append("%s: %s" % (getattr(e, "name", ""), getattr(e, "message", e)))
              if getattr(e, "name", "") in ("ReferenceError", "SyntaxError") else None)
        pg.route("**/*", browser_util.page_route(html, STUB, delay))
        pg.goto("http://agentlord.test/#" + hash_)
        pg.wait_for_timeout(500)
        return pg, errs

    def shut(pg):  # held-open API calls: drop them quietly before closing
        try:
            pg.unroute_all(behavior="ignoreErrors")
        except Exception:
            pass
        pg.close()

    def tip_of(pg, sel):
        return pg.evaluate("s=>{const e=document.querySelector(s+' .ldr .ldr-tip');return e?e.textContent:''}", sel)

    pg, errs = opened("stats", {"/api/stats"})
    check(pg.locator("#stView .ldr").count() == 1, "Stats: loader while /api/stats loads")
    t1 = tip_of(pg, "#stView")
    check(t1.startswith("Tip:") and len(t1) > 10, "Stats: a tip is shown: %r" % t1)
    pg.wait_for_timeout(6800)
    t2 = tip_of(pg, "#stView")
    check(t2.startswith("Tip:") and t2 != t1, "the tip rotates (%r -> %r)" % (t1, t2))
    check(not errs, "no page errors: %s" % errs)
    shut(pg)

    pg, errs = opened("chats", {"/api/chat", "/api/chat/thread"})
    pg.evaluate("()=>chatOpen('ORDER-0001','')")
    pg.wait_for_timeout(300)
    check(pg.locator("#chpBody .ldr").count() == 1 and tip_of(pg, "#chpBody"), "chat open: loader + tip")
    shut(pg)

    pg, errs = opened("chats", {"/api/person", "/api/chat", "/api/chat/thread"})
    pg.evaluate("()=>chatOpenPerson({name:'Ana Example',ws:[{name:'ORDER-0002',host:'',status:'ended',ask:'Check the "
                "build',t:Date.now()/1000-3600,who:'Ana Example'}]})")
    pg.wait_for_timeout(400)
    body = pg.inner_text("#chpBody")
    check(pg.locator("#chpBody .ldr").count() >= 1 and "0 conversations" not in body, "person view: loader, not 0 "
          "conversations: %r" % body[:200])
    shut(pg)

    pg, errs = opened("chats", {"/api/activity"})
    pg.evaluate("()=>{if(typeof mvPick==='function'){try{lastAct=null;}catch(e){}}}")
    has_mv = pg.evaluate("()=>typeof mvPickRender0==='function'&&!!document.getElementById('mvPkL')")
    if has_mv:
        pg.evaluate("()=>{try{lastAct=null;}catch(e){} mvPickRender0();}")
        check(pg.locator("#mvPkL .ldr").count() == 1, "multiview picker: loader before the first activity")
    shut(pg)
    b.close()
print("test_loader: %d checks OK" % ok)
