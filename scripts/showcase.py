#!/usr/bin/env python3
"""Regenerate every screenshot in docs/screenshots/ from the demo (fictional data only), in one command.

  python3 scripts/showcase.py                 start the demo, take every shot, stop the demo
  python3 scripts/showcase.py 04-chat 12-conn only the shots whose name starts with one of these
  python3 scripts/showcase.py --list          list the shots
  python3 scripts/showcase.py --keep          leave the demo running afterwards

Needs: Python Playwright (`pip install --user playwright`) and Chrome/Chromium (CHROME=/path/to/chrome to choose;
default /usr/bin/google-chrome, else Playwright's own Chromium). Pillow (saves 2x WebP under ~400 KB).

Every shot is checked before it is saved: the page text (incl. multiview iframes and form fields) is run through the
patterns of scripts/privacy_scan.py and the run stops at the first hit. Shots are a list of
{name, url, viewport, wait, theme, actions}; url "#..." is a dashboard hash (opened via about:blank, so the hash
router always runs), "install" is the built-in mock of the AI install interview, "@ORDER-x" opens that chat.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
OUT = os.path.join(REPO, "docs", "screenshots")
DESK = {"width": 1400, "height": 900}
PHONE = {"width": 390, "height": 844, "phone": True}
MAX_KB = 400

# The shot list. actions: ("click", selector) | ("fill", selector, text) | ("eval", js) | ("wait", ms)
#   | ("scrollto", heading text) scroll that heading near the top | ("clip", heading text) save only its panel
# keys: theme (default light), viewport, wait, panes (multiview), pre (a demo.py command run first, e.g. "starting")
T30 = ("eval", "Array.from(document.querySelectorAll('button')).filter(b=>b.textContent.trim()==='30 days').forEach(b=>b.click())")
SHOTS = [
    # 1. hero + autonomy
    {"name": "01-home", "url": "#home", "wait": 5000, "actions": [T30, ("wait", 1500)]},
    {"name": "02-autonomy", "url": "#stats", "wait": 3000, "actions": [T30, ("wait", 1500), ("clip", "Asks handled by the bots alone")]},
    # 2. install in one prompt (mocks of the real interview, fictional answers)
    {"name": "03-install-start", "url": "install:start"},
    {"name": "04-install-people", "url": "install:people"},
    {"name": "05-install-safety", "url": "install:safety"},
    {"name": "06-install-done", "url": "install:done"},
    # 3. how an ask flows
    {"name": "07-ask-cards", "url": "#chats/chat/person:Ada Park", "wait": 3500},
    {"name": "08-story-alone", "url": "@ORDER-1205", "wait": 4500},
    {"name": "09-story-needs-you", "url": "@ORDER-1130", "wait": 5000},
    {"name": "10-story-answered", "url": "@ORDER-0955", "wait": 4500},
    {"name": "11-story-limited", "url": "@ORDER-1110", "wait": 4500},
    {"name": "12-access-rules", "url": "#groups", "wait": 3500, "actions": [("scrollto", "Who has what access")]},
    {"name": "13-knowledge", "url": "#know", "wait": 3000, "actions": [
        ("click", "[data-know-o=work]"), ("wait", 1000), ("scrollto", "Knowledge (learned lessons)")]},
    # 4. features
    {"name": "14-multiview", "url": "#multi", "panes": ["ORDER-1225", "ORDER-1130", "ORDER-0915", "ORDER-1110"], "wait": 8000},
    {"name": "15-start-progress", "url": "@ORDER-1450", "pre": "starting", "wait": 6000},
    {"name": "16-stuck-screen", "url": "@ORDER-1225", "wait": 5000},
    {"name": "17-schedules", "url": "#sched", "wait": 3000, "actions": [("scrollto", "Scheduled tasks")]},
    {"name": "18-stats", "url": "#stats", "wait": 3000, "actions": [T30, ("wait", 1500), ("scrollto", "Asks handled by the bots alone")]},
    # 5. configuration and rules
    {"name": "19-configure-with-claude", "url": "#notif", "wait": 2500, "actions": [
        ("fill", "textarea.cfg-in:visible", "Don't push me between 22:00 and 07:00, except when a teammate waits on me for more than an hour.")]},
    {"name": "20-claude-configured", "url": "@ORDER-1335", "wait": 4500},
    {"name": "21-safety", "url": "#safety", "wait": 3000, "actions": [("scrollto", "Your own sessions")]},
    {"name": "22-reply-styles", "url": "#groups", "wait": 3000, "actions": [
        ("click", "[data-gc=work]"), ("wait", 1200), ("click", "[data-t=rules]"), ("wait", 1200),
        ("eval", "Array.from(document.querySelectorAll('details')).filter(d=>/Workspace rules|reply style/.test(d.textContent)).forEach(d=>d.open=true)"),
        ("scrollto", "Workspace rules")]},
    {"name": "23-connections", "url": "#conn", "wait": 3500},
    {"name": "24-notifications", "url": "#notif", "wait": 2500},
    {"name": "25-home-neon", "url": "#home", "theme": "neon", "wait": 5000, "actions": [T30, ("wait", 1500)]},
    {"name": "26-about-update", "url": "#about", "wait": 3000},
    {"name": "27-phone-needs-you", "url": "@ORDER-1130", "viewport": PHONE, "wait": 5000},
    {"name": "28-phone-home", "url": "#home", "viewport": PHONE, "wait": 5000},
]

_CSS = r"""<style>
body{margin:0;background:#eef0f4;font:14px/1.55 "DejaVu Sans Mono",ui-monospace,Menlo,Consolas,monospace;color:#2b2f38;display:flex;justify-content:center;padding:34px}
.win{width:1180px;border-radius:12px;overflow:hidden;box-shadow:0 18px 50px rgba(30,40,60,.18);border:1px solid #d6dae2;background:#fbfbfc}
.bar{display:flex;align-items:center;gap:8px;padding:10px 14px;background:#f0f1f4;border-bottom:1px solid #dfe2e8;color:#6b7280;font-size:12.5px}
.bar i{width:12px;height:12px;border-radius:50%;display:inline-block}.r{background:#ff5f57}.y{background:#febc2e}.g{background:#28c840}
.bar span{margin-left:10px}
.t{padding:18px 22px 22px;white-space:pre-wrap}
.dim{color:#8a919e}.ac{color:#c4623f}.ok{color:#18915a}.b{color:#111;font-weight:700}
.box{border:1px solid #c9ced8;border-radius:8px;padding:10px 14px;margin:6px 0;background:#fff}
.hd{display:inline-block;background:#e6e9f0;color:#3b4252;border-radius:4px;padding:0 6px;margin-right:6px;font-size:12px}
.sel{color:#111;background:#e4ecfb}.tick{color:#18915a}
.tabs span{margin-right:14px}.tabs .on{color:#111;border-bottom:2px solid #c4623f}
table{border-collapse:collapse;margin:4px 0 4px 2px}td,th{border:1px solid #d6dae2;padding:3px 12px;text-align:left}th{background:#f0f1f4}
</style>"""


def _term(body):
    return ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>Install with AI</title>' + _CSS + '</head><body>'
            '<div class="win"><div class="bar"><i class="r"></i><i class="y"></i><i class="g"></i>'
            '<span>~/agentlord &mdash; claude</span></div><div class="t">' + body.strip("\n") + '</div></div></body></html>')


_HEAD = r"""<span class="ac">&#x273B;</span> <span class="b">Welcome to Claude Code</span>   <span class="dim">cwd: ~/agentlord</span>

<span class="dim">&gt;</span> Read INSTALL_WITH_AI.md and set up AgentLord for me. Interview me first.
"""

INSTALL = {
    "start": _HEAD + r"""
<span class="ac">&#x25CF;</span> Read(INSTALL_WITH_AI.md)
  <span class="dim">&#x2514;  Read 380 lines</span>

<span class="ac">&#x25CF;</span> <span class="b">Round 0 &middot; machine check</span>
  <span class="ok">&#x2714;</span> Ubuntu 24.04   <span class="ok">&#x2714;</span> Python 3.12   <span class="ok">&#x2714;</span> tmux 3.4   <span class="ok">&#x2714;</span> Claude Code, logged in (~/.claude)   <span class="ok">&#x2714;</span> git
  <span class="dim">optional:</span> Node 22 <span class="ok">&#x2714;</span>  Chrome <span class="ok">&#x2714;</span>  cryptography <span class="dim">(installed with pip --user)</span>  systemd --user <span class="ok">&#x2714;</span>

<span class="ac">&#x25CF;</span> <span class="b">Round 1 &middot; about you</span>  <span class="dim">saved config/owner.json (Alex Morgan, Europe/Lisbon); projects: ~/work/acme-api, ~/work/billing-svc</span>

<span class="ac">&#x25CF;</span> <span class="b">Round 2 &middot; where your team's asks come from</span>

<div class="box"><span class="tabs"><span class="dim">&#x2190;</span> <span class="tick">&#x2612; You</span> <span class="on">&#x2610; Sources</span> <span class="dim">&#x2610; Submit &#x2192;</span></span>

<span class="hd">Sources</span><span class="b">Where should tasks for your workers come from? (pick all that apply)</span>

<span class="sel"> &#x276F; 1. [&#x2714;] Google Chat                                                                  </span>
       <span class="dim">Spaces and DMs of a Google Workspace account; a teammate's message becomes a task</span>
   2. [&#x2714;] Microsoft Teams
       <span class="dim">Chats via the msteams-mcp sign-in, no Azure app needed; tasks can run on a remote machine</span>
   3. [ ] Telegram
       <span class="dim">Your own remote control: talk to your Claude sessions from the phone</span>
   4. [ ] None for now
       <span class="dim">Dashboard and your own tasks only; add connectors later in Settings &gt; Connections</span>

<span class="dim">Space to select &middot; &#x2191;/&#x2193; to navigate &middot; Tab next question &middot; Enter to submit &middot; Esc to cancel</span></div>""",
    "people": _HEAD + r"""
<span class="dim">&#x2026; rounds 0-3 done: Google Chat connected (2 spaces, 4 DMs), Teams signed in, remote machine devbox tested</span>

<span class="ac">&#x25CF;</span> <span class="b">Round 4 &middot; the people round</span>  <span class="dim">who may ask, and how much</span>

<div class="box"><span class="tabs"><span class="dim">&#x2190;</span> <span class="tick">&#x2612; Ada</span> <span class="tick">&#x2612; Lee</span> <span class="on">&#x2610; Maya</span> <span class="dim">&#x2610; Sam &#x2610; Submit &#x2192;</span></span>

<span class="hd">Maya</span><span class="b">What may Maya Ortiz (support, Google Chat) ask her worker to do?</span>

<span class="sel"> &#x276F; 1. read-only                                                                          </span>
       <span class="dim">Look things up and answer; every change (any env) needs you first</span>
   2. changes (default)
       <span class="dim">Non-prod changes are fine; anything in production needs you first</span>
   3. full
       <span class="dim">May also ask for production work, still inside the hard limits</span>
   4. Type something.
       <span class="dim">e.g. "read-only, and never re-run jobs; hand changes to Sam"</span>

<span class="dim">Enter to select &middot; &#x2191;/&#x2193; to navigate &middot; Tab next person &middot; Esc to cancel</span></div>""",
    "safety": _HEAD + r"""
<span class="dim">&#x2026; people saved: Ada full, Lee changes, Sam changes, Maya read-only (+ her rules)</span>

<span class="ac">&#x25CF;</span> <span class="b">Round 4 &middot; safety</span>

<div class="box"><span class="tabs"><span class="dim">&#x2190;</span> <span class="tick">&#x2612; Reply style</span> <span class="on">&#x2610; Your sessions</span> <span class="dim">&#x2610; Teammates &#x2610; Submit &#x2192;</span></span>

<span class="hd">Your sessions</span><span class="b">Your own sessions (the ones you start from the dashboard or your notes chat):</span>

<span class="sel"> &#x276F; 1. No prompts, full access (bypass)                                                  </span>
       <span class="dim">Recommended if this is your own computer. Hard limits still apply.</span>
   2. Ask before risky commands (acceptEdits)
       <span class="dim">File edits allowed, shell commands asked. The install default.</span>
   3. Ask for everything
       <span class="dim">Every tool use waits for you in Needs you.</span>

<span class="dim">Next: teammates' workers ask every time, run in a sandbox (~/work only; ~/.ssh and ~/.secrets hidden),</span>
<span class="dim">and can never run terraform destroy, rm -rf ~ or git push --force.</span>

<span class="dim">Enter to select &middot; &#x2191;/&#x2193; to navigate &middot; Tab next question &middot; Esc to cancel</span></div>""",
    "done": _HEAD + r"""
<span class="dim">&#x2026; rounds 0-5 done</span>

<span class="ac">&#x25CF;</span> <span class="b">Round 6 &middot; start and verify</span>
  <span class="ok">&#x2714;</span> services started (dashboard, chat requests, teams requests, scheduler)
  <span class="ok">&#x2714;</span> test ask from Google Chat answered in the thread in 14 s
  <span class="ok">&#x2714;</span> Claude login ok &middot; privacy scan 0 hits &middot; git status clean

<span class="ac">&#x25CF;</span> <span class="b">AgentLord is running: http://localhost:8899</span>

<table><tr><th>Connector</th><th>Alias</th><th>Tasks run in</th><th>Safety</th><th>Status</th></tr>
<tr><td>Google Chat</td><td>WORK</td><td>~/work/&lt;project&gt; (per person / space)</td><td>asks first, sandboxed</td><td class="ok">Connected</td></tr>
<tr><td>Microsoft Teams</td><td>CLIENT</td><td>devbox (remote, over SSH)</td><td>asks first</td><td class="ok">Connected</td></tr>
<tr><td>Your own tasks</td><td>ME</td><td>~/work/acme-api</td><td>no prompts (bypass)</td><td class="ok">Ready</td></tr>
<tr><td>Push notifications</td><td></td><td></td><td></td><td class="ok">On</td></tr></table>
  More bots later: Settings &gt; Bots &gt; <span class="b">Set up with Claude</span>. Updates: Settings &gt; About &gt; <span class="b">Update / install with Claude</span>.""",
}


def _privacy():
    spec = importlib.util.spec_from_file_location("privacy_scan", os.path.join(REPO, "scripts", "privacy_scan.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


PS = _privacy()
TEXT_JS = ("() => [document.body.innerText,"
           " ...Array.from(document.querySelectorAll('iframe')).map(f=>{try{return f.contentDocument.body.innerText}catch(e){return ''}}),"
           " ...Array.from(document.querySelectorAll('input,textarea')).map(i=>(i.value||'')+' '+(i.placeholder||''))].join('\\n')")


def privacy_check(page, name):
    hits = []
    for line in page.evaluate(TEXT_JS).splitlines():
        clean = PS.ALLOW.sub("", line)
        for kind, rx in PS.PATTERNS:
            m = rx.search(clean)
            if m:
                hits.append("%s: %s %r in %r" % (name, kind, m.group(0), line[:120]))
    if hits:
        print("\n".join(hits))
        raise SystemExit("privacy check failed on %s: nothing saved" % name)


def to_webp(png, out):
    """2x PNG -> WebP under MAX_KB (quality stepped down if needed); the PNG is removed."""
    from PIL import Image
    im = Image.open(png).convert("RGB")
    for q in (86, 80, 74, 68, 60):
        im.save(out, "WEBP", quality=q, method=6)
        if os.path.getsize(out) <= MAX_KB * 1024:
            break
    os.remove(png)


def demo(*args):
    return subprocess.run([sys.executable, os.path.join(REPO, "scripts", "demo.py"), *args], capture_output=True, text=True)


def wait_ready(base, timeout=90):
    """The 'waiting for you' state needs a session idle for 20 s: wait until the demo shows it."""
    t = time.time()
    while time.time() - t < timeout:
        try:
            req = urllib.request.Request(base + "/api/activity", headers={"X-Dash": "1"})
            d = json.load(urllib.request.urlopen(req, timeout=10))
            if d.get("needs"):
                return True
        except Exception:
            pass
        time.sleep(3)
    return False


def open_url(page, base, shot, install_path):
    url = shot["url"]
    page.goto("about:blank")
    if url.startswith("install:"):
        page.goto("file://" + install_path[url[8:]])
        page.wait_for_timeout(400)
        return
    if url.startswith("@"):
        url = "#chats/chat/%s@laptop" % url[1:]
    page.goto(base + "/#chats")  # same origin first, so localStorage can be set
    page.evaluate("t=>{try{localStorage.setItem('theme',t)}catch(e){}}", shot.get("theme", "light"))
    if shot.get("panes"):
        mv = {"panes": [{"id": "p%d" % i, "name": n, "host": "laptop", "label": n} for i, n in enumerate(shot["panes"], 1)],
              "active": "p1", "seq": len(shot["panes"])}
        page.evaluate("v=>localStorage.setItem('mvPanes1',v)", json.dumps(mv))
    page.goto("about:blank")
    page.goto(base + "/" + url)
    page.wait_for_timeout(shot.get("wait", 3500))


def run_actions(page, shot):
    for a in shot.get("actions", []):
        if a[0] == "click":
            page.click(a[1], timeout=4000)
            page.wait_for_timeout(500)
        elif a[0] == "fill":
            page.fill(a[1], a[2])
            page.wait_for_timeout(400)
        elif a[0] == "eval":
            page.evaluate(a[1])
            page.wait_for_timeout(400)
        elif a[0] == "wait":
            page.wait_for_timeout(a[1])
        elif a[0] in ("scrollto", "clip"):
            box = page.evaluate(FIND_JS, [a[1], a[0] == "clip"])
            if not box:
                raise SystemExit("%s: heading %r not found" % (shot["name"], a[1]))
            page.wait_for_timeout(500)
            if a[0] == "clip":
                shot["_clip"] = box


FIND_JS = """([txt, panel]) => {
  const h = Array.from(document.querySelectorAll('h1,h2,h3,.vhead,b,div')).find(e => e.offsetParent && e.children.length < 4
            && (e.textContent || '').trim().startsWith(txt));
  if (!h) return null;
  const el = panel ? (h.closest('.panel,.card,section') || h) : h;
  el.scrollIntoView({block: 'start'});
  const sc = el.closest('[style*=overflow],.main,main') ; window.scrollBy(0, -12);
  for (let p = el.parentElement; p; p = p.parentElement) { if (p.scrollHeight > p.clientHeight + 4) { p.scrollTop -= 16; break; } }
  const r = el.getBoundingClientRect();
  return {x: Math.max(0, r.x - 10), y: Math.max(0, r.y - 10), width: r.width + 20, height: Math.min(r.height + 20, innerHeight - r.y + 10)};
}"""


def main(argv):
    if "--list" in argv:
        for s in SHOTS:
            print(s["name"], s["url"])
        return 0
    keep = "--keep" in argv
    only = [a for a in argv if not a.startswith("--")]
    shots = [s for s in SHOTS if not only or any(s["name"].startswith(o) for o in only)]
    from playwright.sync_api import sync_playwright
    demo("stop")  # always a fresh demo built from the current code
    r = demo("start")
    print(r.stdout.strip() or r.stderr.strip())
    if r.returncode:
        return 1
    base = json.load(open("/tmp/agentlord-demo.json"))  # demo.py's pointer (also with AGENTLORD_DEMO_DIR)
    base = "http://127.0.0.1:%d" % base["port"]
    os.makedirs(OUT, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="agentlord-showcase-")
    install_path = {}
    for k, body in INSTALL.items():
        install_path[k] = os.path.join(tmp, "install-%s.html" % k)
        with open(install_path[k], "w") as f:
            f.write(_term(body))
    try:
        print("waiting for the demo to settle ...", "ok" if wait_ready(base) else "timed out (continuing)")
        chrome = os.environ.get("CHROME") or ("/usr/bin/google-chrome" if os.path.exists("/usr/bin/google-chrome") else None)
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=chrome, headless=True) if chrome else p.chromium.launch(headless=True)
            ctxs = {}

            def ctx(vp):
                k = "phone" if vp.get("phone") else "desk"
                if k not in ctxs:
                    kw = dict(viewport={"width": vp["width"], "height": vp["height"]}, extra_http_headers={"X-Dash": "1"},
                              timezone_id="Europe/Lisbon", locale="en-GB")
                    kw.update(device_scale_factor=2)
                    if vp.get("phone"):
                        kw.update(is_mobile=True, has_touch=True)
                    c = b.new_context(**kw)
                    pg = c.new_page()
                    pg.on("pageerror", lambda e: print("  page error:", str(e)[:160]))
                    ctxs[k] = pg
                return ctxs[k]

            for s in shots:
                page = ctx(s.get("viewport", DESK))
                if s.get("pre"):
                    print(demo(s["pre"]).stdout.strip())
                open_url(page, base, s, install_path)
                run_actions(page, s)
                privacy_check(page, s["name"])
                png = os.path.join(tmp, s["name"] + ".png")
                page.screenshot(path=png, clip=s.get("_clip"))
                path = os.path.join(OUT, s["name"] + ".webp")
                to_webp(png, path)
                print("saved docs/screenshots/%s.webp (%d KB)" % (s["name"], os.path.getsize(path) // 1024))
            b.close()
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
        if not keep:
            print(demo("stop").stdout.strip())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
