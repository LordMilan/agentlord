"""Home's network topology draws only what is set up (2026-12-11, reported by a tester: a Microsoft Teams ONLY
install showed a GOOGLE CHAT source and Google Chat boxes). Runs the real hxTopo() from dashboard/home.py in node
with a stub SVG, for four configs (Teams only, Google Chat only, both, neither), wide and narrow, one computer and
two. The DASHBOARD -> Task Runner path is always drawn. Run: python3 dashboard/tests/test_topology.py"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import home  # noqa: E402

ok = 0


def check(c, m):
    global ok
    assert c, m
    ok += 1


js = home.JS
src = js[js.index("function hxTeamsLocal"):js.index("function hxPackets")]
src += "".join(l + "\n" for l in js.splitlines() if l.startswith("function hxConnQ"))
STUBS = r"""
const $=id=>id==='hxTopo'?SVG:(T[id]=T[id]||{});const T={};
let WIDTH=900;
const SVG={get parentNode(){return {clientWidth:WIDTH};},setAttribute(){},classList:{toggle(){}},querySelectorAll(){return [];},html:'',
  set innerHTML(v){this.html=v;},get innerHTML(){return this.html;}};
const HX={act:{workers:[]}}, HXRM={matches:true}, HX_W={work:'RUNNING',wait:'WAITING',ready:'READY',done:'DONE',exit:'EXITED'};
const HX_BOTS=['chat-orders','scheduler','teams-mediator','teams-keeper','telegram','gchat-bridge'].map(k=>[k,'bot-'+k,k,'']);
const HX_INFRA=[['bot-tmux','bot-tmux','tmux-keeper']];
const LABELS={'chat-orders':'Task Runner','scheduler':'Scheduler','teams-mediator':'Teams Requests','teams-keeper':'Teams Login Keeper',
  'telegram':'Telegram Remote','gchat-bridge':'Notes -> Claude'};
const botLabel=k=>LABELS[k]||k, botDesc=()=>'', LANE_W='WORK', LANE_C='CLIENT', HOST='laptop', HOSTNAME='';
let SINGLE=true, grpData=null;
const hxS=()=>({active:'laptop',beat:5,failover:600,seq:1,by:{}}), hxBot=()=>({c:'run',t:'serving'}), hxInfra=()=>({c:'run',t:'up'});
const hxRecent=()=>[], esc=s=>String(s), userOf=s=>s, firstName=s=>s, hxAgo=()=>'1m', hxWhen=()=>'1m', hxDur=()=>'5s';
function hxPackets(){}
"""
CONN = {"connected": {"status": "connected", "connected": True, "enabled": True},
        "not_needed": {"status": "not_needed", "connected": False, "enabled": False},
        "not_set_up": {"status": "not_set_up", "connected": False, "enabled": False}}


def conns(gchat, teams, telegram="not_needed"):
    return [dict(CONN[gchat], id="gchat"), dict(CONN[teams], id="teams"), dict(CONN[telegram], id="telegram")]


CASES = {
    "teams-only": conns("not_needed", "connected"),
    "gchat-only": conns("connected", "not_needed", "connected"),
    "both": conns("connected", "connected"),
    "neither": conns("not_needed", "not_set_up"),
    "teams switched on, sign-in pending": [dict(CONN["not_set_up"], id="gchat"),
                                           dict(CONN["not_set_up"], id="teams", enabled=True),
                                           dict(CONN["not_set_up"], id="telegram")],
    "gchat broken": [dict(CONN["not_set_up"], id="gchat", status="broken", enabled=True),
                     dict(CONN["not_needed"], id="teams"), dict(CONN["not_needed"], id="telegram")],
}
prog = STUBS + src + r"""
const C=%s, out={};
for(const k in C)for(const w of [900,380])for(const single of [true,false]){
  grpData={connections:C[k]}; WIDTH=w; SINGLE=single; hxTopo();
  const labels=[...SVG.html.matchAll(/<text x="[^"]*" y="-3">([^<]*)<\/text>/g)].map(m=>m[1]);
  const lanes=[...SVG.html.matchAll(/<text class="lnl"[^>]*>([^<]*)<\/text>/g)].map(m=>m[1]);
  out[k+'|'+w+'|'+single]={labels,lanes,show:hxTopoShow(C[k]),edges:(SVG.html.match(/class="eg /g)||[]).length};
}
grpData=null; WIDTH=900; hxTopo(); out.loading={labels:[...SVG.html.matchAll(/<text x="[^"]*" y="-3">([^<]*)<\/text>/g)].map(m=>m[1])};
console.log(JSON.stringify(out));
""" % json.dumps(CASES)
node = shutil.which("node") or (sorted(glob.glob(os.path.expanduser("~/.nvm/versions/node/*/bin/node")))[-1:] or [None])[0]
if not node:
    print("test_topology: skipped (node not found)")
    sys.exit(0)
r = subprocess.run([node, "-e", prog], capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-3000:]
R = json.loads(r.stdout)


def has(res, lab):
    return any(l == lab or l.startswith(lab) for l in res["labels"])


for k in CASES:
    for w in (900, 380):
        for single in (True, False):
            res, tag = R["%s|%d|%s" % (k, w, "true" if single else "false")], "%s w=%d single=%s" % (k, w, single)
            g, t = k in ("gchat-only", "both", "gchat broken"), k in ("teams-only", "both", "teams switched on, sign-in pending")
            check(res["show"]["gchat"] == g and res["show"]["teams"] == t, "%s: show %s" % (tag, res["show"]))
            check(has(res, "DASHBOARD") and has(res, "Task Runner"), "%s: dashboard -> task runner always: %s" % (tag, res["labels"]))
            check(has(res, "GOOGLE CHAT") == g, "%s: GOOGLE CHAT source %s: %s" % (tag, g, res["labels"]))
            check(has(res, "Notes -> Claude") == g, "%s: Notes -> Claude box only with Google Chat" % tag)
            check(has(res, "MS TEAMS") == t and has(res, "Teams Requests") == t, "%s: Teams source + Teams Requests %s" % (tag, t))
            check(any(l.startswith("CLIENT") for l in res["lanes"]) == t, "%s: Teams lane %s: %s" % (tag, t, res["lanes"]))
            check(any("Google Chat" in l for l in res["lanes"]) == g, "%s: lane title: %s" % (tag, res["lanes"]))
            check(has(res, "Telegram Remote") == (k == "gchat-only"), "%s: Telegram box only when set up" % tag)
            check(not any(l == "undefined" for l in res["labels"]), "%s: no empty boxes" % tag)
            check(res["edges"] >= 1, "%s: edges drawn" % tag)
check(not any(l in ("GOOGLE CHAT", "MS TEAMS") for l in R["loading"]["labels"]) and "DASHBOARD" in R["loading"]["labels"],
      "before /api/groups is read: no connector is guessed, the dashboard path is there: %s" % R["loading"]["labels"])
print("test_topology: %d checks OK" % ok)
