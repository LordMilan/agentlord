"""Teams sign-in page for the phone or the laptop.
Runs a real Chrome (under xvfb) on the msteams-mcp browser profile and serves it as a web page:
http://127.0.0.1:8790/?t=<token> = live picture + taps + typing. It fills in the email itself, clicks
"Stay signed in? Yes", writes the Authenticator number to run/teams-login.json, and exits once Teams is open.
Usage: teams_login_page.py <token> <email> <state-file>"""
import asyncio, json, os, re, subprocess, sys, time
from aiohttp import web
from playwright.async_api import async_playwright

PROFILE = os.path.expanduser("~/.teams-mcp-server/browser-profile")
TOKEN, EMAIL, STATE = sys.argv[1], sys.argv[2], sys.argv[3]
W, H = 420, 820
# Also on the phone (proot, arm64). No Chrome there: Playwright's own Chromium, no sandbox. After the
# sign-in the page saves the browser state as the phone's msteams session itself (scripts/teams_session_save.mjs), because
# msteams' own "login" cannot launch a browser on the phone.
PHONE = not os.path.exists("/usr/bin/google-chrome") or os.environ.get("TEAMS_PAGE_CHROMIUM") == "1"
SAVER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "teams_session_save.mjs")
LIFE = 30 * 60
PAGE = """<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>Teams sign-in</title><style>body{margin:0;background:#111;color:#ddd;font:14px sans-serif}
#s{width:100%%;max-width:%dpx;display:block;touch-action:manipulation}#n{padding:6px 8px;font-size:15px}
#bar{display:flex;gap:6px;padding:6px}#k{flex:1;font-size:16px;padding:8px}button{padding:8px 10px;font-size:15px}</style>
<div id=n></div><div id=bar><input id=k placeholder="type here, then Send" autocomplete=off><button onclick=snd()>Send</button>
<button onclick="key('Enter')">Enter</button><button onclick="key('Backspace')">⌫</button><button onclick="key('Tab')">Tab</button></div>
<img id=s><script>
const T=new URLSearchParams(location.search).get('t'),s=document.getElementById('s'),n=document.getElementById('n');
function post(o){return fetch('/act?t='+T,{method:'POST',body:JSON.stringify(o)}).then(r=>{if(r.ok)setTimeout(tick,250)})}
function tick(){s.src='/shot?t='+T+'&'+Date.now();fetch('/status?t='+T).then(r=>r.json()).then(d=>{n.textContent=d.done?'Signed in. You can close this page.':(d.number?'Approve '+d.number+' in Microsoft Authenticator':(d.step&&d.step!=='waiting'&&d.step!=='starting'?d.step:''))}).catch(()=>{n.textContent='Page closed.'})}
s.onload=()=>setTimeout(tick,800);s.onerror=()=>setTimeout(tick,2000);
s.onclick=e=>{const r=s.getBoundingClientRect();post({a:'click',x:(e.clientX-r.left)*%d/r.width,y:(e.clientY-r.top)*%d/r.height})};
function snd(){const k=document.getElementById('k');post({a:'type',v:k.value});k.value=''}
function key(v){post({a:'key',v})}
document.getElementById('k').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();snd()}};tick();
</script>""" % (W, W, H)
st = {"number": None, "done": False, "step": "starting"}


def write(**kw):
    try:
        d = json.load(open(STATE))
    except Exception:
        d = {}
    d.update(kw)
    with open(STATE + ".tmp", "w") as f:
        json.dump(d, f)
    os.replace(STATE + ".tmp", STATE)


async def driver(ctx):
    """Fill in the email, read the number, answer "Stay signed in", stop when Teams is open."""
    filled = False
    t0 = time.time()
    app_tries, dead_since = 0, None  # 2026-12-08: password-first screen -> ask for the app request; frozen tab -> reload
    while time.time() - t0 < LIFE:
        await asyncio.sleep(2)
        pg = ctx.pages[-1]
        url = pg.url
        host = re.sub(r"^https?://([^/]+).*", r"\1", url)
        if host.startswith("teams.") and "login" not in url and time.time() - t0 > 15:
            if PHONE:
                # phone: signed in = Teams wrote its tokens and the session was saved; until then keep the page open
                # (right after start the URL is still teams.* before the redirect to the Microsoft sign-in)
                r = subprocess.run(["node", SAVER], input=json.dumps(await ctx.storage_state()), capture_output=True,
                                   text=True, timeout=120)
                if "imported" not in r.stdout:
                    await asyncio.sleep(8)  # Teams still loading / not signed in yet
                    continue
                st.update(done=True, step="signed in")
                write(step="signed in", number=None, saved=int(time.time()))
                return
            st.update(done=True, step="signed in")
            write(step="signed in", number=None)
            await asyncio.sleep(8)  # let Teams finish writing its tokens
            return
        try:
            txt = await pg.inner_text("body", timeout=3000)
            dead_since = None
        except Exception:
            dead_since = dead_since or time.time()
            if time.time() - dead_since > 45:  # the tab stopped answering (seen on the phone): reload it
                dead_since = None
                write(step="page froze, reloading")
                try:
                    await pg.reload(timeout=30000)
                except Exception:
                    pass
            continue
        if not filled and await pg.locator("input[type=email]").count():
            try:
                await pg.fill("input[type=email]", EMAIL)
                await pg.keyboard.press("Enter")
                filled = True
                st["step"] = "email entered"
            except Exception:
                pass
            continue
        if "Choose a way to sign in" in txt:  # after a closed/denied request Microsoft asks how: pick Authenticator
            try:
                await pg.get_by_text("Approve a request on my Microsoft Authenticator app").click(timeout=3000)
            except Exception:
                pass
            continue
        if "Request wasn't sent" in txt:  # Microsoft throttles: the owner opens Authenticator first, then Next on the page
            if st["step"] != "request not sent":
                st.update(number=None, step="request not sent")
                write(number=None, step="request not sent: open Authenticator, pull down to refresh, then tap Next on the page")
            continue
        if "Stay signed in" in txt:
            try:
                await pg.click("#idSIButton9", timeout=3000)
            except Exception:
                await pg.keyboard.press("Enter")
            continue
        num = None
        try:  # Microsoft shows the number in this element (number matching)
            el = pg.locator("#idRichContext_DisplaySign, .displaySign")
            if await el.count():
                v = (await el.first.inner_text(timeout=2000)).strip()
                num = v if re.fullmatch(r"\d{2,3}", v) else None
        except Exception:
            pass
        if not num:
            m = re.search(r"(?:Approve sign.in|Enter the number|number shown)[\s\S]{0,300}?\b(\d{2,3})\b", txt, re.I)
            num = m.group(1) if m else None
        if not num and "Enter password" in txt and app_tries < 2:
            # password-first screen: ask Microsoft for the Authenticator request instead (that is what gives the number)
            for label in ("Use an app instead", "Use your Microsoft Authenticator app instead", "Other ways to sign in",
                          "Sign in another way"):
                try:
                    lk = pg.get_by_text(label, exact=False)
                    if await lk.count():
                        await lk.first.click(timeout=3000)
                        app_tries += 1
                        break
                except Exception:
                    pass
            else:
                app_tries = 2  # no app option on this screen
            await asyncio.sleep(2)
            continue
        step = ("approve in Authenticator" if num else
                "Microsoft asks for your password: type it in the box above and tap Send" if "Enter password" in txt else
                "waiting")
        if num != st["number"] or step != st["step"]:
            st.update(number=num, step=step)
            write(number=num, step=step, url_host=host)


async def main():
    async with async_playwright() as p:
        if PHONE:
            ctx = await p.chromium.launch_persistent_context(PROFILE, headless=False, viewport={"width": W, "height": H},
                                                             args=["--no-first-run", "--no-sandbox", "--disable-dev-shm-usage"])
        else:
            ctx = await p.chromium.launch_persistent_context(PROFILE, channel="chrome", headless=False,
                                                             viewport={"width": W, "height": H}, args=["--no-first-run"])
        pg = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await pg.goto("https://teams.microsoft.com/v2/")
        ok = lambda r: r.query.get("t") == TOKEN
        async def index(r):
            return web.Response(text=PAGE, content_type="text/html") if ok(r) else web.Response(status=403)
        async def shot(r):
            if not ok(r):
                return web.Response(status=403)
            return web.Response(body=await ctx.pages[-1].screenshot(type="jpeg", quality=45), content_type="image/jpeg",
                                headers={"Cache-Control": "no-store"})
        async def act(r):
            if not ok(r):
                return web.Response(status=403)
            d = json.loads(await r.text())
            cur = ctx.pages[-1]
            if d.get("a") == "click":
                await cur.mouse.click(float(d["x"]), float(d["y"]))
            elif d.get("a") == "type":
                await cur.keyboard.type(str(d.get("v", ""))[:200], delay=30)
            elif d.get("a") == "key" and d.get("v") in ("Enter", "Backspace", "Tab"):
                await cur.keyboard.press(d["v"])
            return web.Response(text="ok")
        async def status(r):
            return web.json_response(st) if ok(r) else web.Response(status=403)
        app = web.Application()
        app.add_routes([web.get("/", index), web.get("/shot", shot), web.post("/act", act), web.get("/status", status)])
        run = web.AppRunner(app)
        await run.setup()
        await web.TCPSite(run, "127.0.0.1", 8790).start()
        print("READY", flush=True)
        await driver(ctx)
        await ctx.close()
        await run.cleanup()

asyncio.run(main())
