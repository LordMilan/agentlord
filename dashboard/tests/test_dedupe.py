"""Unit tests: one owner message from two sources shows once (the same question arrived via the dashboard and the
transcript). The owner name comes from config/owner.json (default "Owner")."""
import glob, json, os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.realpath(__file__))))
import activity, chatui
OWN = activity.config.owner_name()
ok = 0
def check(c, m):
    global ok
    assert c, m
    ok += 1
# 1. server side: the transcript copy is normalised (prefix stripped; Read <dash file> resolved)
d = tempfile.mkdtemp(); os.makedirs(d + "/orders")
f = d + "/orders/ORDER-1428-dash-091350.md"
open(f, "w").write(OWN + "'s answer (sent from the dashboard):\n\nwill we have at least 10 old verisons?\n")
cfg = {"bot_dir": d}
a = activity._classify(cfg, {"id": "u1", "t": 100, "role": "user", "text": OWN + " (from the dashboard): will we have at least 10 old verisons?"})
check(a["party"] == "owner" and a["src"] == "dashboard" and a["text"] == "will we have at least 10 old verisons?", a)
b = activity._classify(cfg, {"id": "u2", "t": 100, "role": "user", "text": "Read %s : %s's answer from the dashboard." % (f, OWN)})
check(b["party"] == "owner" and b["text"] == "will we have at least 10 old verisons?", b)
c = activity._classify(cfg, {"id": "u3", "t": 100, "role": "user", "text": "Read /etc/passwd : %s's answer" % OWN})
check(c["text"].startswith("Read /etc/passwd"), "files outside orders/ are never read")
i = activity._classify(cfg, {"id": "u4", "t": 1, "role": "user", "text": "[Request interrupted by user]"})
check(i["party"] == "system", i)
# 2. browser side: dedupeMsgs() run in node on the real function source
js = chatui.JS
src = js[js.index("function msgNorm"):js.index("function toolSum")]
import ui  # noqa: E402  the page's injected owner constants (OWNER, ownerRx) + the prefix helpers msgNorm uses
helpers = "".join(l + "\n" for l in js.splitlines() if l.startswith(("function dashPfxRx", "function dashAnsRx")))
src = ui.owner_js() + helpers + src
cases = {
  "optimistic+transcript": [
    {"kind": "msg", "id": "tmp1", "t": 1000, "party": "owner", "src": "dashboard", "text": "will we have at least 10 old verisons?"},
    {"kind": "msg", "id": "u1", "t": 1003, "party": "owner", "src": "dashboard", "text": "will we have  at least 10 old verisons?\n"}],
  "history+transcript-prefixed": [
    {"kind": "msg", "id": "h1", "t": 1000, "party": "owner", "src": "dashboard", "text": "will we have at least 10 old verisons?"},
    {"kind": "msg", "id": "u1", "t": 1050, "party": "owner", "src": "session", "text": OWN + " (from the dashboard): will we have at least 10 old verisons?"}],
  "chat+session bot post": [
    {"kind": "msg", "id": "c1", "t": 1000, "party": "bot", "src": "Chat", "text": "Done: PR #871 reviewed."},
    {"kind": "msg", "id": "u1", "t": 1010, "party": "owner", "src": "session", "text": "Done: PR #871 reviewed."}],
  "same text 5 min apart stays twice": [
    {"kind": "msg", "id": "a", "t": 1000, "party": "owner", "src": "dashboard", "text": "ok"},
    {"kind": "msg", "id": "b", "t": 1300, "party": "owner", "src": "dashboard", "text": "ok"}],
  "different speakers stay": [
    {"kind": "msg", "id": "a", "t": 1000, "party": "owner", "src": "dashboard", "text": "ok"},
    {"kind": "msg", "id": "b", "t": 1001, "party": "teammate", "src": "Chat", "text": "ok"}],
  "teammate follow-up + Chat copy (2026-12-10)": [
    {"kind": "msg", "id": "c1", "t": 1000, "party": "teammate", "src": "Chat", "who": "Zed", "text": "and the prod one?"},
    {"kind": "msg", "id": "u1", "t": 1040, "party": "teammate", "src": "chat-orders", "who": "Zed", "text": "and the prod one?", "instr": "Follow-up from Zed:..."}],
  "teammate same text twice in Chat stays": [
    {"kind": "msg", "id": "c1", "t": 1000, "party": "teammate", "src": "Chat", "text": "ok"},
    {"kind": "msg", "id": "c2", "t": 1100, "party": "teammate", "src": "Chat", "text": "ok"}],
}
prog = src + "\nconst C=" + json.dumps(cases) + ";const r={};for(const k in C)r[k]=dedupeMsgs(C[k]);console.log(JSON.stringify(r));"
# node from PATH, else the newest nvm install; without node the browser half is skipped (server half still ran)
node = shutil.which("node") or (sorted(glob.glob(os.path.expanduser("~/.nvm/versions/node/*/bin/node")))[-1:] or [None])[0]
if not node:
    print("dedupe tests: %d ok (node not found: browser checks skipped)" % ok)
    sys.exit(0)
r = json.loads(subprocess.run([node, "-e", prog], capture_output=True, text=True, check=True).stdout)
check(len(r["optimistic+transcript"]) == 1 and r["optimistic+transcript"][0]["id"] == "u1", r["optimistic+transcript"])
h = r["history+transcript-prefixed"]
check(len(h) == 1 and h[0]["srcs"] == ["dashboard", "session"], h)
cb = r["chat+session bot post"]
check(len(cb) == 1 and cb[0]["src"] == "Chat" and cb[0]["both"], cb)
check(len(r["same text 5 min apart stays twice"]) == 2, "5 min apart")
check(len(r["different speakers stay"]) == 2, "speakers")
tf = r["teammate follow-up + Chat copy (2026-12-10)"]
check(len(tf) == 1 and tf[0]["src"] == "Chat" and tf[0]["instr"] and tf[0]["both"], tf)
check(len(r["teammate same text twice in Chat stays"]) == 2, "teammate twice")
print("dedupe tests: %d/%d ok" % (ok, ok))
