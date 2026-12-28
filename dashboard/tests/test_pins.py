"""Pinned messages: core/pins.py add / retitle / unpin / list / mirror + input validation, the wiring in
both dashboards and the handover list, and the browser half (dashboard/pinsui.py JS) in node with stubs.
Temp files only. Run: python3 dashboard/tests/test_pins.py"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
DASH = os.path.dirname(HERE)
ROOT = os.path.dirname(DASH)
sys.path.insert(0, DASH)
sys.path.insert(0, os.path.join(ROOT, "core"))
import pins  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


T = tempfile.mkdtemp(prefix="pins-")
try:
    pins.PATH = os.path.join(T, "run", "pins.json")
    check(pins.view()["pins"] == [], "empty list without a file")

    # add: default title = first 60 characters, text copied, host/platform kept
    long_text = "**Deploy** the release to staging today, then post the result in the release thread for the team please"
    good, msg, p, mb = pins.handle({"op": "add", "chat": "ORDER-0001", "host": "laptop", "label": "Owner (Release)",
                                    "platform": "Claude", "mid": "u1", "t": 1766 * 10 ** 6, "who": "Claude", "text": long_text})
    check(good and msg == "pinned", "add ok: %r %r" % (good, msg))
    check(p["title"].startswith("Deploy the release") and len(p["title"]) <= 60 and p["title"].endswith("\u2026"),
          "default title: %r" % p["title"])
    check(p["text"] == long_text and p["chat"] == "ORDER-0001" and p["host"] == "laptop" and p["id"].startswith("P"),
          "stored copy: %r" % p)
    check(mb == {"action": "pin", "op": "put", "pin": p}, "add mirrors a put: %r" % mb)
    check(os.stat(pins.PATH).st_mode & 0o777 == 0o600, "file mode 600")

    # same message again = the existing pin, a given title updates it
    good, msg, p2, _ = pins.handle({"op": "add", "chat": "ORDER-0001", "mid": "u1", "text": long_text})
    check(good and msg == "already pinned" and p2["id"] == p["id"] and len(pins.all_pins()) == 1, "no duplicate pin")
    good, msg, p2, _ = pins.handle({"op": "add", "chat": "ORDER-0001", "mid": "u1", "text": long_text, "title": "Release ask"})
    check(good and p2["title"] == "Release ask", "re-pin with a title retitles")

    # second pin with an explicit title; list = newest first
    import time as _t
    _t.sleep(0.002)
    good, msg, q, _ = pins.handle({"op": "add", "chat": "TEAMS-alex", "mid": "m-9", "text": "short one", "title": "  Teams  note "})
    check(good and q["title"] == "Teams note", "title trimmed: %r" % q["title"])
    xs = pins.view()["pins"]
    check([x["id"] for x in xs] == sorted([p["id"], q["id"]], reverse=True), "newest first: %r" % [x["id"] for x in xs])

    # text cap
    good, msg, big, _ = pins.handle({"op": "add", "chat": "ORDER-0002", "mid": "big", "text": "x" * 25000})
    check(good and len(big["text"]) == pins.MAX_TEXT and big["truncated"], "text capped at %d" % pins.MAX_TEXT)

    # retitle + validation
    good, msg, r, mb = pins.handle({"op": "title", "id": q["id"], "title": "Renamed"})
    check(good and r["title"] == "Renamed" and mb["op"] == "put", "retitle ok")
    good, msg, r, _ = pins.handle({"op": "title", "id": q["id"], "title": ""})
    check(good and r["title"] == "short one", "empty title falls back to the message start: %r" % r["title"])
    good, msg, r, _ = pins.handle({"op": "title", "id": q["id"], "title": "t" * (pins.MAX_TITLE + 1)})
    check(not good and "too long" in msg and r is None, "title length cap: %r" % msg)
    check(pins.find("TEAMS-alex", "m-9")["title"] == "short one", "rejected title not saved")
    good, msg, r, _ = pins.handle({"op": "title", "id": "P999", "title": "x"})
    check(not good and "unknown pin" in msg, "retitle unknown id: %r" % msg)
    good, msg, r, _ = pins.handle({"op": "add", "chat": "ORDER-1", "mid": "a", "text": "hi", "title": "y" * 500})
    check(not good and "too long" in msg, "add with a too-long title: %r" % msg)
    for bad, why in (({"op": "add", "mid": "a", "text": "hi"}, "chat is required"),
                     ({"op": "add", "chat": "ORDER-1", "text": "hi"}, "message id is required"),
                     ({"op": "add", "chat": "ORDER-1", "mid": "a", "text": "   "}, "empty message"),
                     ({"op": "nope"}, "unknown op"), ({"op": "put", "pin": {"id": "../x"}}, "bad pin")):
        good, msg, r, _ = pins.handle(bad)
        check(not good and msg == why, "%r -> %r (want %r)" % (bad, msg, why))
    good, msg, r, _ = pins.handle({"op": "add", "chat": "ORDER-1", "mid": "h", "text": "x", "host": "evil"})
    check(good and r["host"] == "", "unknown host dropped")

    # unpin by id and by chat+mid; unknown id
    good, msg, r, mb = pins.handle({"op": "unpin", "id": q["id"]})
    check(good and mb == {"action": "pin", "op": "unpin", "id": q["id"]} and pins.find("TEAMS-alex", "m-9") is None, "unpin by id")
    good, msg, r, _ = pins.handle({"op": "unpin", "id": q["id"]})
    check(not good and "unknown pin" in msg, "unpin twice: %r" % msg)
    good, msg, r, _ = pins.handle({"op": "unpin", "chat": "ORDER-0002", "mid": "big"})
    check(good and r["id"] == big["id"], "unpin by chat + message id")

    # mirror (put): upsert, older copy never wins, same chat+mid with another id replaces
    m = dict(p, title="From phone", updated=p["updated"] + 5)
    good, msg, r, mb = pins.handle({"op": "put", "pin": m})
    check(good and mb is None and pins.find("ORDER-0001", "u1")["title"] == "From phone", "put upserts, no re-mirror")
    good, msg, r, _ = pins.handle({"op": "put", "pin": dict(m, title="stale", updated=m["updated"] - 100)})
    check(pins.find("ORDER-0001", "u1")["title"] == "From phone", "older mirror ignored")
    good, msg, r, _ = pins.handle({"op": "put", "pin": dict(m, id="P1766900000999", title="other id", updated=m["updated"] + 1)})
    check(len([x for x in pins.all_pins() if x["chat"] == "ORDER-0001" and x["mid"] == "u1"]) == 1, "one pin per message after mirror")

    # corrupt file -> empty list, never a crash
    open(pins.PATH, "w").write("{not json")
    check(pins.view()["pins"] == [], "corrupt file reads as empty")
finally:
    shutil.rmtree(T, ignore_errors=True)

# wiring: both servers route GET /api/pins + action pin (and mirror it), the handover list carries the file
src_ph = open(os.path.join(DASH, "server.py")).read()
src_lp = open(os.path.join(DASH, "laptop_server.py")).read()
check('path == "/api/pins"' in src_ph and 'action == "pin"' in src_ph and "pins.handle(body)" in src_ph, "phone server routes")
check(re.search(r'action == "pin".{0,300}laptop_call', src_ph, re.S), "phone mirrors to the laptop")
check('u.path == "/api/pins"' in src_lp and 'action == "pin"' in src_lp and "pins.handle(body)" in src_lp, "laptop server routes")
check(re.search(r'action == "pin".{0,300}phone_call', src_lp, re.S), "laptop mirrors to the phone")
check(re.search(r'"/api/pins".{0,120}X-Dash', src_lp, re.S), "laptop GET needs X-Dash")
import bot_host  # noqa: E402
check("run/pins.json" in bot_host.STATE_FILES, "pins file is a handover file")

# browser half: the page builds, its JS parses, and the pin helpers behave (node, stubs)
NODE = shutil.which("node") or (sorted(glob.glob(os.path.expanduser("~/.nvm/versions/node/*/bin/node")))[-1:] or [None])[0]
import ui  # noqa: E402
import pinsui  # noqa: E402
page = ui.page("laptop")
check('data-pg="pinned"' in page and page.count('data-go="pinned"') == 2, "Pinned page + rail and bottom-bar buttons")
check("'pinned'" in page and "pinsLoad(true)" in page, "go() + #pinned route")
if NODE:
    d = tempfile.mkdtemp(prefix="pins-js-")
    try:
        f = os.path.join(d, "page.js")
        with open(f, "w") as fh:
            fh.write("\n".join(re.findall(r"<script>(.*?)</script>", page, re.S)))
        r = subprocess.run([NODE, "--check", f], capture_output=True, text=True)
        check(r.returncode == 0, "page JS parses: " + r.stderr[-400:])
        stub = r"""
const els={}; const el=id=>els[id]||(els[id]={id,innerHTML:'',textContent:'',value:'',hidden:true});
const $=el, document={addEventListener(){},querySelector(){return null}}, window={};
const esc=s=>(s==null?'':''+s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const plain=t=>String(t||'').replace(/\*\*/g,''), md=t=>'<p>'+esc(t)+'</p>', toast=()=>{}, setTimeout=()=>{};
const CH={name:'ORDER-0001',host:'laptop'}, DELMAP={}, sec='pinned', OWNER='Owner', OWNER_TZ='UTC';
function partyOf(it){return it.party==='owner'?'me':it.party||'claude';}
function chRender(){}
"""
        prog = stub + pinsui.JS + r"""
const out={};
PINS.list=[{id:'P2',chat:'ORDER-0001',mid:'u1',title:'Release <ask>',text:'deploy it',platform:'Claude',who:'Claude',created:2},
           {id:'P1',chat:'TEAMS-x',mid:'m',title:'Teams note',text:'other words',platform:'Teams',created:1}];
pinIndex();
const e1={id:'u1',text:'deploy it',party:'claude'}, e2={id:'u2',text:'hello',party:'owner'};
out.on=pinBtn(e1,{}); out.off=pinBtn(e2,{}); out.peek=pinBtn(e2,{peek:1}); out.tmp=pinBtn({id:'tmp1',text:'x'},{});
out.def=pinDefault('**Bold** start '+'y'.repeat(80)); out.short=pinDefault('  two   words ');
out.plat=[pinPlatform({src:'Chat'},'ORDER-1'),pinPlatform({},'TEAMS-a'),pinPlatform({},'ORDER-1')];
out.who=[pinWho(e1),pinWho(e2)];
out.menuOn=pinMenuHtml(e1); out.menuOff=pinMenuHtml(e2);
pinsRender(); out.all=el('pinList').innerHTML; out.cnt=el('pinCnt').textContent;
el('pinQ').value='teams'; pinsRender(); out.q=el('pinList').innerHTML; out.qcnt=el('pinCnt').textContent;
console.log(JSON.stringify(out));
"""
        r = subprocess.run([NODE, "-e", prog], capture_output=True, text=True)
        check(r.returncode == 0, "pins JS runs: " + r.stderr[-600:])
        o = json.loads(r.stdout)
        check('class="pinb on"' in o["on"] and "Release &lt;ask&gt;" in o["on"], "pinned marker: %r" % o["on"])
        check('class="pinb"' in o["off"] and 'data-pin="u2"' in o["off"], "pin button: %r" % o["off"])
        check(o["peek"] == "" and o["tmp"] == "", "no button in peeks / for temporary ids")
        check(o["def"].startswith("Bold start") and len(o["def"]) == 60 and o["short"] == "two words", "default title %r" % o["def"])
        check(o["plat"] == ["Google Chat", "Teams", "Claude"], "platform: %r" % o["plat"])
        check(o["who"] == ["Claude", "Owner"], "author: %r" % o["who"])
        check('data-mm="unpin"' in o["menuOn"] and 'data-mm="pint"' in o["menuOn"] and 'data-mm="pin"' in o["menuOff"], "menu rows")
        check(o["all"].index('data-pin-id="P2"') < o["all"].index('data-pin-id="P1"') and o["cnt"] == "2 pinned", "list order + count")
        check('data-pin-id="P1"' in o["q"] and 'data-pin-id="P2"' not in o["q"] and o["qcnt"] == "1 of 2 pinned", "search filter")
        check("data-pin-open=" in o["all"] and "data-pin-un=" in o["all"] and "data-pin-ti=" in o["all"], "card buttons")
    finally:
        shutil.rmtree(d, ignore_errors=True)
print("test_pins: %d checks OK%s" % (ok, "" if NODE else " (node not found: browser half skipped)"))
