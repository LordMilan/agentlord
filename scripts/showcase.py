#!/usr/bin/env python3
"""Regenerate every screenshot in docs/screenshots/ from the demo (fictional data only), in one command.

  python3 scripts/showcase.py                 start the demo, take every shot, stop the demo
  python3 scripts/showcase.py 04-chat 12-conn only the shots whose name starts with one of these
  python3 scripts/showcase.py --list          list the shots
  python3 scripts/showcase.py --keep          leave the demo running afterwards

Needs: Python Playwright (`pip install --user playwright`) and Chrome/Chromium (CHROME=/path/to/chrome to choose;
default /usr/bin/google-chrome, else Playwright's own Chromium). Pillow is optional (shrinks images over ~400 KB).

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
SHOTS = [
    {"name": "01-install-interview", "url": "install"},
    {"name": "02-home", "url": "#home", "wait": 5000},
    {"name": "03-chats", "url": "#chats"},
    {"name": "04-chat", "url": "@ORDER-1042"},
    {"name": "05-person-timeline", "url": "#chats/chat/person:Ada Park"},
    {"name": "06-person-tasks", "url": "#chats/chat/person:Ada Park", "actions": [("click", "text=Tasks"), ("wait", 1200)]},
    {"name": "07-interview-picker", "url": "@ORDER-1130", "wait": 5000},
    {"name": "08-needs-you", "url": "#needs"},
    {"name": "09-multiview", "url": "#multi", "panes": ["ORDER-0915", "ORDER-1042", "ORDER-1130"], "wait": 7000},
    {"name": "10-new-task", "url": "#new", "wait": 2000, "actions": [
        ("fill", "#ntText", "Add a health check endpoint to acme-api and open a draft PR. Keep the change small and add a test.")]},
    {"name": "11-settings-bots", "url": "#bots"},
    {"name": "12-connections", "url": "#conn"},
    {"name": "13-remote-machine-form", "url": "#conn", "actions": [
        ("click", "#rmEdit"), ("wait", 600), ("eval", "document.querySelector('.rm-card').scrollIntoView({block:'start'})")]},
    {"name": "14-safety", "url": "#safety"},
    {"name": "15-groups-access", "url": "#groups", "actions": [("click", "[data-g]"), ("wait", 600), ("click", "[data-t=access]")]},
    {"name": "16-scheduled", "url": "#sched"},
    {"name": "17-knowledge", "url": "#know"},
    {"name": "18-notifications", "url": "#notif"},
    {"name": "19-look-dark", "url": "#keys"},
    {"name": "20-look-light", "url": "#keys", "theme": "light"},
    {"name": "21-about", "url": "#about"},
    {"name": "22-phone-chats", "url": "#chats", "viewport": PHONE},
    {"name": "23-phone-chat", "url": "@ORDER-1042", "viewport": PHONE},
    {"name": "24-phone-needs", "url": "#needs", "viewport": PHONE},
    {"name": "25-phone-home", "url": "#home", "viewport": PHONE, "wait": 5000},
    # Claude-first: finished chats where Claude configured the dashboard
    {"name": "26-setup-remote", "url": "@ORDER-1310", "wait": 4000},
    {"name": "27-setup-safety", "url": "@ORDER-1335", "wait": 4000},
    {"name": "28-setup-jira", "url": "@ORDER-1402", "wait": 4000},
    {"name": "29-projects", "url": "#workdirs", "wait": 1500},
    {"name": "30-phone-projects", "url": "#workdirs", "viewport": PHONE, "wait": 1500,
     "actions": [("eval", "document.querySelector('#wdList').scrollIntoView()"), ("wait", 600)]},
]

INSTALL_HTML = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Install with AI</title>
<style>
body{margin:0;background:#0b0d12;font:14px/1.5 "DejaVu Sans Mono",ui-monospace,Menlo,Consolas,monospace;color:#d6dae3;display:flex;justify-content:center;padding:28px}
.win{width:1180px;border-radius:12px;overflow:hidden;box-shadow:0 20px 60px rgba(0,0,0,.6);border:1px solid #252a36;background:#11141b}
.bar{display:flex;align-items:center;gap:8px;padding:10px 14px;background:#181c25;border-bottom:1px solid #252a36;color:#8b93a7;font-size:12.5px}
.bar i{width:12px;height:12px;border-radius:50%;display:inline-block}.r{background:#ff5f57}.y{background:#febc2e}.g{background:#28c840}
.bar span{margin-left:10px}
.t{padding:18px 22px 22px;white-space:pre-wrap}
.dim{color:#6c7488}.ac{color:#d97757}.ok{color:#5fd38d}.b{color:#fff;font-weight:700}
.box{border:1px solid #3a4152;border-radius:8px;padding:10px 14px;margin:6px 0}
.hd{display:inline-block;background:#2b3245;color:#cfd6e6;border-radius:4px;padding:0 6px;margin-right:6px;font-size:12px}
.sel{color:#fff;background:#1e2a44}.tick{color:#5fd38d}
.tabs span{margin-right:14px}.tabs .on{color:#fff;border-bottom:2px solid #d97757}
</style></head><body>
<div class="win"><div class="bar"><i class="r"></i><i class="y"></i><i class="g"></i><span>~/agentlord &mdash; claude</span></div>
<div class="t"><span class="ac">&#x273B;</span> <span class="b">Welcome to Claude Code</span>   <span class="dim">cwd: ~/agentlord</span>

<span class="dim">&gt;</span> Read INSTALL_WITH_AI.md and set up AgentLord for me. Interview me first.

<span class="ac">&#x25CF;</span> Read(INSTALL_WITH_AI.md)
  <span class="dim">&#x23BF;  Read 142 lines</span>

<span class="ac">&#x25CF;</span> <span class="b">Round 0 &middot; machine check</span>
  <span class="ok">&#x2714;</span> Ubuntu 24.04 (WSL)   <span class="ok">&#x2714;</span> Python 3.12   <span class="ok">&#x2714;</span> tmux 3.4   <span class="ok">&#x2714;</span> Claude Code, logged in   <span class="ok">&#x2714;</span> git
  <span class="dim">optional:</span> Node 22 <span class="ok">&#x2714;</span>  Chrome <span class="ok">&#x2714;</span>  cryptography <span class="dim">(installed with pip --user)</span>  systemd --user <span class="ok">&#x2714;</span>

<span class="ac">&#x25CF;</span> <span class="b">Round 1 &middot; about you</span>  <span class="dim">saved config/owner.json (Alex Morgan, Europe/Lisbon) and config/brand.json ("AgentLord")</span>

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
   5. [ ] Type something.

<span class="dim">Space to select &middot; &#x2191;/&#x2193; to navigate &middot; Tab next question &middot; Enter to submit &middot; Esc to cancel</span></div></div></div>
</body></html>
"""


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


def shrink(path):
    if os.path.getsize(path) <= MAX_KB * 1024:
        return
    try:
        from PIL import Image
    except ImportError:
        return
    im = Image.open(path).convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    im.save(path, optimize=True)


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
    if url == "install":
        page.goto("file://" + install_path)
        page.wait_for_timeout(400)
        return
    if url.startswith("@"):
        url = "#chats/chat/%s@laptop" % url[1:]
    page.goto(base + "/#chats")  # same origin first, so localStorage can be set
    page.evaluate("t=>{try{localStorage.setItem('theme',t)}catch(e){}}", shot.get("theme", "dimmed"))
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
    base = json.load(open("/tmp/agentlord-demo.json"))
    base = "http://127.0.0.1:%d" % base["port"]
    os.makedirs(OUT, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="agentlord-showcase-")
    install_path = os.path.join(tmp, "install.html")
    with open(install_path, "w") as f:
        f.write(INSTALL_HTML)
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
                    if vp.get("phone"):
                        kw.update(device_scale_factor=2, is_mobile=True, has_touch=True)
                    c = b.new_context(**kw)
                    pg = c.new_page()
                    pg.on("pageerror", lambda e: print("  page error:", str(e)[:160]))
                    ctxs[k] = pg
                return ctxs[k]

            for s in shots:
                page = ctx(s.get("viewport", DESK))
                open_url(page, base, s, install_path)
                run_actions(page, s)
                privacy_check(page, s["name"])
                path = os.path.join(OUT, s["name"] + ".png")
                page.screenshot(path=path)
                shrink(path)
                print("saved docs/screenshots/%s.png (%d KB)" % (s["name"], os.path.getsize(path) // 1024))
            b.close()
    finally:
        try:
            os.remove(install_path)
            os.rmdir(tmp)
        except OSError:
            pass
        if not keep:
            print(demo("stop").stdout.strip())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
