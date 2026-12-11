#!/usr/bin/env python3
"""Demo mode: run the dashboard on fictional data, fully isolated from your real setup.

  python3 scripts/demo.py start [--port 8990]   build the demo and start it (prints the URL)
  python3 scripts/demo.py status                is it running, where
  python3 scripts/demo.py stop                  stop everything and delete the demo dir
  python3 scripts/demo.py starting              (while running) start a new task, to show its start progress

What it builds (default dir /tmp/agentlord-demo, override with AGENTLORD_DEMO_DIR):
  app/    a copy of this repo's code (git ls-files), so every runtime file (orders/, run/, config/local, logs)
          lands in the copy and never in your checkout
  u/      a fake HOME with a fake Claude config dir (fictional transcripts), fake ~/.aws, gcloud, gh
  bin/    stubs first on PATH: tmux (always -L agentlord-demo, socket inside the demo dir), systemctl, journalctl,
          ssh, gh, aws, gcloud. Nothing reaches your real tmux server, systemd units or accounts.
The dashboard runs with a clean environment (env -i style): only PATH, HOME, LANG, TZ, CLAUDE_CONFIG_DIR,
TMUX_TMPDIR, DASH_PORT, BOT_HOST. Every name, order and message in here is invented.
"""
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import uuid

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
BASE = os.path.realpath(os.environ.get("AGENTLORD_DEMO_DIR") or "/tmp/agentlord-demo")
APP, HOMED, BIN = os.path.join(BASE, "app"), os.path.join(BASE, "u"), os.path.join(BASE, "bin")
CLAUDE = os.path.join(HOMED, ".claude")
STATE = os.path.join(BASE, "demo-state.json")
MARKER = os.path.join(BASE, ".agentlord-demo")
POINTER = "/tmp/agentlord-demo.json"
SOCK = "agentlord-demo"
OWNER = "Alex Morgan"
TZ_NAME = "Europe/Lisbon"
NOW = time.time()


# ------------------------------------------------------------------------------------------------- helpers
def iso(t, ms=False):
    s = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t))
    return s + (".%03dZ" % int((t % 1) * 1000) if ms else "Z")


def hm(t):
    return time.strftime("%H:%M", time.gmtime(t))


def logts(t):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(t))


def write(path, text, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    if mode:
        os.chmod(path, mode)


def wjson(path, obj, mode=None):
    write(path, json.dumps(obj, indent=1, ensure_ascii=False) + "\n", mode)


def env():
    return {"PATH": BIN + ":/usr/local/bin:/usr/bin:/bin", "HOME": HOMED, "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
            "TZ": "UTC", "CLAUDE_CONFIG_DIR": CLAUDE, "TMUX_TMPDIR": BASE, "BOT_HOST": "laptop", "TERM": "xterm-256color",
            "USER": "demo", "LOGNAME": "demo", "PYTHONDONTWRITEBYTECODE": "1"}


def enc(cwd):
    return "".join(c if c.isalnum() else "-" for c in cwd)


# ------------------------------------------------------------------------------------------------- stubs
STUB_TMUX = """#!/bin/sh
# demo: always the private demo socket inside the demo dir, never your own tmux server
unset TMUX
export TMUX_TMPDIR=%(base)s
exec %(real)s -L %(sock)s "$@"
"""

STUB_SYSTEMCTL = r'''#!/usr/bin/env python3
# demo systemctl: fictional unit states, no real systemd call
import sys, time
FAILED = set()
STOPPED = {"bot-alert"}          # marked Not needed in the demo config: shown grey, never red
MISSING = {"claude-cred-push"}    # single computer, no phone: no unit installed = grey "not installed"
a = sys.argv[1:]
if "--user" in a:
    a.remove("--user")
if not a or a[0] != "show":
    sys.exit(0)  # start/stop/restart: accepted, nothing happens
names = [x for x in a[1:] if x.endswith(".service")]
up = time.monotonic()
for i, n in enumerate(names):
    u = n[:-8]
    st = "failed" if u in FAILED else "inactive" if u in STOPPED else "active"
    if u in MISSING:
        st = "inactive"
    print("Id=" + n)
    print("LoadState=" + ("not-found" if u in MISSING else "loaded"))
    print("ActiveState=" + st)
    print("SubState=" + ("failed" if st == "failed" else "dead" if st == "inactive" else "running"))
    print("ActiveEnterTimestampMonotonic=%d" % int(max(1, up - 3600 * (3 + i) - 420 * i) * 1e6) if st == "active" else "ActiveEnterTimestampMonotonic=0")
    print("MainPID=%d" % (4100 + 37 * i if st == "active" else 0))
    print("NRestarts=%d" % (3 if st == "failed" else 0))
    print("UnitFileState=enabled")
    print("MemoryCurrent=%d" % ((38 + 9 * i) * 1048576) if st == "active" else "MemoryCurrent=[not set]")
    print("CPUUsageNSec=%d" % ((12 + 5 * i) * 10 ** 9))
    print("Result=" + ("exit-code" if st == "failed" else "success"))
    print()
'''

STUB_JOURNAL = """#!/bin/sh
echo "$(date -u '+%Y-%m-%dT%H:%M:%S') demo-host systemd[1]: Started demo unit (fictional log)."
"""

STUB_GH = """#!/bin/sh
if [ "$1" = auth ]; then
  echo "github.com"
  echo "  ✓ Logged in to github.com account acme-dev (keyring)"
  echo "  - Active account: true"
  exit 0
fi
echo "gh (demo stub): nothing to do" >&2; exit 1
"""

STUB_FAIL = """#!/bin/sh
echo "%(name)s: not available in demo mode" >&2
exit 255
"""


# ------------------------------------------------------------------------------------------------- config
PEOPLE = {
    "ada": {"name": "Ada Park", "user": "users/1001", "dm": "spaces/DMADA1", "email": "ada.park@example.com"},
    "sam": {"name": "Sam Rivera", "user": "users/1002", "dm": "spaces/DMSAM1", "email": "sam.rivera@example.com"},
    "lee": {"name": "Lee Chen", "user": "users/1003", "dm": "spaces/DMLEE1", "email": "lee.chen@example.com"},
    "priya": {"name": "Priya Nair", "user": "users/1004", "dm": "spaces/DMPRI1", "email": "priya.nair@example.com"},
    "maya": {"name": "Maya Ortiz", "user": "users/1005", "dm": "spaces/DMMAY1", "email": "maya.ortiz@example.com",
             "level": "read-only", "rules": "Support team: look things up and answer customers' questions. Never re-run "
                                            "jobs or change data; hand changes to Sam."},
}


def write_config():
    c = os.path.join(APP, "config")
    wjson(os.path.join(c, "owner.json"), {"name": OWNER, "timezone": TZ_NAME, "claude_config_dirs": ["~/.claude"]})
    wjson(os.path.join(c, "brand.json"), {"title": "AgentLord", "sub": "", "short": "AgentLord"})
    wjson(os.path.join(c, "people.json"), {
        "owner": {"user": "users/1000", "credentials": "~/.google_workspace_mcp/credentials/alex.morgan@example.com.json",
                  "notes_name": "Notes · Claude", "notes_space": "spaces/NOTES1"},
        "people": {k: {x: v[x] for x in ("name", "user", "dm", "level", "rules") if x in v} for k, v in PEOPLE.items()},
        "chat_orders": {"spaces": {"spaces/TEAM01": "Platform team", "spaces/OPS01": "Ops room"},
                        "senders": list(PEOPLE), "dms": ["ada", "sam", "priya", "maya"], "notes_space": "spaces/NOTES1",
                        "ignore_words": []}})
    wjson(os.path.join(c, "connections.json"), {"connections": {
        "gchat": {"alias": "WORK", "workspace": "work", "poll_s": 20, "enabled": True},
        "teams": {"alias": "CLIENT", "workspace": "client", "poll_s": 60, "enabled": True},
        "telegram": {"alias": "ME", "workspace": "me", "enabled": True}}})
    wjson(os.path.join(c, "workspaces.json"), {
        "workspaces": {
            "work": {"label": "WORK", "connection": "gchat", "cwd": "~/work", "executor": "local",
                     "rules_file": "rules/work.md", "pr_link": "https://github.com/acme-co/[\\w.-]+/pull/\\d+",
                     "permissions": {"groups": {"prod-read": ["ada", "lee"], "prod-full": ["ada"]}},
                     "envs": {"nonprod": ["dev", "staging"], "prod": ["prod"]},
                     "people": {k: {"name": v["name"]} for k, v in PEOPLE.items() if k != "sam"}},
            "client": {"label": "CLIENT", "connection": "teams", "cwd": "~/client", "executor": "remote",
                       "session_prefix": "CLIENT-teams-", "remote": {"host": "devbox.example.com", "dir": "~/agentlord-remote"},
                       "people": {"sam": {"name": "Sam Rivera", "email": PEOPLE["sam"]["email"]}}, "groups": {}},
            "me": {"label": "ME", "connection": "telegram", "cwd": "~", "executor": "local"}},
        "sessions": {"MAIN": {"cwd": "~", "account": "1", "workspace": "me"},
                     "WORK": {"cwd": "~/work", "account": "1", "workspace": "work"}}})
    wjson(os.path.join(c, "safety.json"), {"profiles": {"teammate": {
        "permission": "default", "sandbox": True, "gate_minutes": 30,
        "folders": {"rw": ["~/work"], "ro": ["~/.aws/config", "~/.config/gh"], "hidden": ["~/.ssh", "~/.secrets", "~/.aws/credentials"]},
        "limits": [{"pattern": "\\bterraform\\b.*\\bdestroy\\b", "reason": "terraform destroy", "kind": "command"},
                   {"pattern": "\\brm\\s+-[a-z]*r[a-z]*f?\\s+(/|~|\\$HOME)(\\s|$)", "reason": "recursive delete of / or home",
                    "kind": "command"},
                   {"pattern": "\\bgit\\s+push\\b.*(--force\\b|\\s-f\\b)", "reason": "force push", "kind": "command"}]}}})
    # the demo owner does not use alarm triage: "Not needed" (grey chip + Enable), never counted as a problem
    wjson(os.path.join(c, "local", "needed.json"), {"not_needed": {"alert-watcher": True}})
    # fictional connector secrets (not real tokens): Telegram shows as linked
    write(os.path.join(c, "env.secret"), "TELEGRAM_BOT_TOKEN=demo-token-not-real\nTELEGRAM_CHAT_ID=1001\n", 0o600)
    write(os.path.join(c, "rules", "work.md"),
          "You are a worker for the platform team (fictional demo rules).\n\n"
          "- Read the order board before you act; claim what you change.\n"
          "- Staging changes are fine. Production changes need the owner's OK first.\n"
          "- Deletes, and anything that cannot be undone, need the owner's OK first.\n"
          "- Reply in the thread you were asked in: short, one clear question at a time.\n")
    wjson(os.path.join(c, "schedules.json"), {"schedules": [
        {"id": "daily-summary", "title": "Daily summary", "label": "Daily summary", "group": "General",
         "desc": "Summarise yesterday's finished tasks", "time": "08:00", "days": ["mon", "tue", "wed", "thu", "fri"],
         "text": "Summarise the tasks finished yesterday in five lines.", "enabled": True, "same_chat": True, "host": "active",
         "chat": "ORDER-0805@laptop"},
        {"id": "dep-audit", "title": "Dependency audit", "label": "Dependency audit", "group": "WORK",
         "desc": "npm audit + pip-audit on acme-api and acme-web", "time": "07:30", "days": ["mon"],
         "text": "Run the dependency audit on acme-api and acme-web and list anything high or critical.",
         "enabled": True, "same_chat": True, "host": "active"},
        {"id": "cert-check", "title": "Certificate expiry check", "label": "Cert check", "group": "WORK",
         "desc": "Warn 21 days before a TLS certificate expires", "time": "06:45",
         "days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
         "text": "Check the TLS certificates of acme.example.com and api.acme.example.com.", "enabled": False,
         "same_chat": True, "host": "active"}]})
    wjson(os.path.join(c, "bot-host.json"), {
        "message": "", "failover_s": 600, "heartbeat_s": 60, "standby_poll_s": 120, "pins": {}, "auto_take_weekdays": False,
        "sync": {"enabled": False}, "peers": {},
        "instr_logs": {"deploy-watch": "deploy-watch.log"}})


def write_home():
    write(os.path.join(HOMED, ".aws", "config"),
          "[sso-session work]\nsso_start_url = https://acme-co.example.com/start\nsso_region = us-east-1\n\n"
          "[profile acme-dev]\nsso_session = work\nsso_account_id = %s\nsso_role_name = Developer\n\n"
          "[profile acme-staging]\nsso_session = work\nsso_account_id = %s\nsso_role_name = Developer\n\n"
          "[sso-session client]\nsso_start_url = https://client.example.com/start\nsso_region = eu-west-1\n\n"
          "[profile client-dev]\nsso_session = client\nsso_account_id = %s\nsso_role_name = ReadOnly\n"
          % ("1" * 12, "2" * 12, "3" * 12))
    wjson(os.path.join(HOMED, ".aws", "aws-login-state.json"), {"work": int(NOW - 2 * 3600), "client": int(NOW - 11 * 3600)})
    import hashlib
    for s, left in (("work", 40 * 60), ("client", -3 * 3600)):
        wjson(os.path.join(HOMED, ".aws", "sso", "cache", hashlib.sha1(s.encode()).hexdigest() + ".json"),
              {"expiresAt": iso(NOW + left), "refreshToken": "demo"})
    write(os.path.join(HOMED, ".config", "gcloud", "configurations", "config_default"),
          "[core]\naccount = alex.morgan@example.com\nproject = acme-demo\n")
    wjson(os.path.join(HOMED, ".google_workspace_mcp", "credentials", "alex.morgan@example.com.json"),
          {"token": "demo", "refresh_token": "demo", "scopes": ["chat.messages", "chat.spaces.readonly"]}, 0o600)
    wjson(os.path.join(CLAUDE, ".claude.json"), {"oauthAccount": {"emailAddress": "alex.morgan@example.com"}})
    wjson(os.path.join(CLAUDE, ".credentials.json"), {"claudeAiOauth": {
        "refreshToken": "demo", "refreshTokenExpiresAt": int((NOW + 20 * 86400) * 1000)}}, 0o600)
    for d in ("work/acme-api", "work/acme-web", "work/billing-svc", "client"):
        os.makedirs(os.path.join(HOMED, d), exist_ok=True)
    # Settings > Projects (core/workdirs.py): project folders with CLAUDE.md / memory, a second Claude config folder
    for d in ("work/acme-api", "work/billing-svc", "client"):
        write(os.path.join(HOMED, d, "CLAUDE.md"), "# %s\n\nFictional demo project notes.\n" % os.path.basename(d))
    write(os.path.join(CLAUDE, "projects", enc(os.path.join(HOMED, "work", "acme-api")), "memory", "MEMORY.md"),
          "- migrations use --lock-timeout=5s\n- staging deploys are fine without asking\n")
    write(os.path.join(CLAUDE, "projects", enc(os.path.join(HOMED, "work", "acme-api")), "memory", "testing.md"),
          "- run the API tests with make test\n")
    cl2 = os.path.join(HOMED, ".claude-client")
    wjson(os.path.join(cl2, ".claude.json"), {"oauthAccount": {"emailAddress": "alex.morgan@example.com"}})
    wjson(os.path.join(cl2, ".credentials.json"), {"claudeAiOauth": {
        "refreshToken": "demo", "refreshTokenExpiresAt": int((NOW + 20 * 86400) * 1000)}}, 0o600)
    for i in range(4):
        c = os.path.join(HOMED, "client")
        write(os.path.join(cl2, "projects", enc(c), "demo-%d.jsonl" % i), json.dumps({"type": "user", "cwd": c}) + "\n")
    write(os.path.join(cl2, "projects", enc(os.path.join(HOMED, "client")), "memory", "MEMORY.md"),
          "- the client's staging data is only reachable from the devbox\n")
    wjson(os.path.join(HOMED, ".claude-old", "settings.json"), {})
    wjson(os.path.join(APP, "config", "workdirs.json"), {
        "default": {"cwd": "~/work/acme-api", "config_dir": "~/.claude"},
        "routes": [{"label": "Billing", "person": "sam", "cwd": "~/work/billing-svc"},
                   {"label": "Invoices", "keywords": ["invoice", "billing"], "cwd": "~/work/billing-svc"},
                   {"label": "Frontend", "space": "spaces/TEAM01", "keywords": ["css", "react"], "cwd": "~/work/acme-web"},
                   {"label": "Client", "workspace": "client", "cwd": "~/client", "config_dir": "~/.claude-client"}]})


# ------------------------------------------------------------------------------------------------- transcripts
class Tx:
    """A fictional Claude Code transcript (same JSONL shape as a real one, invented content)."""

    def __init__(self, name, cwd, t0):
        self.sid, self.cwd, self.t, self.lines, self.parent = str(uuid.uuid4()), cwd, t0, [], None
        self.name = name

    def _base(self, typ, dt):
        self.t += dt
        u = str(uuid.uuid4())
        d = {"parentUuid": self.parent, "isSidechain": False, "type": typ, "uuid": u, "timestamp": iso(self.t, True),
             "userType": "external", "entrypoint": "cli", "cwd": self.cwd, "sessionId": self.sid, "version": "2.1.300",
             "gitBranch": "main"}
        self.parent = u
        return d

    def user(self, text, dt=20):
        d = self._base("user", dt)
        d["message"] = {"role": "user", "content": text}
        self.lines.append(d)
        return self

    def _asst(self, content, dt, stop):
        d = self._base("assistant", dt)
        d["message"] = {"model": "claude-demo", "id": "msg_demo_%s" % uuid.uuid4().hex[:16], "type": "message",
                        "role": "assistant", "content": content, "stop_reason": stop, "stop_sequence": None,
                        "usage": {"input_tokens": 12, "output_tokens": 180, "cache_read_input_tokens": 0,
                                  "cache_creation_input_tokens": 0}}
        d["requestId"] = "req_demo_%s" % uuid.uuid4().hex[:16]
        self.lines.append(d)

    def say(self, text, dt=25, end=True):
        self._asst([{"type": "text", "text": text}], dt, "end_turn" if end else None)
        if end:
            d = self._base("system", 1)
            d.update(subtype="turn_duration", durationMs=42000, level="info")
            self.lines.append(d)
        return self

    def tool(self, name, inp, out=None, dt=15):
        tid = "toolu_demo_%s" % uuid.uuid4().hex[:12]
        self._asst([{"type": "tool_use", "id": tid, "name": name, "input": inp}], dt, "tool_use")
        if out is not None:
            d = self._base("user", 6)
            d["message"] = {"role": "user", "content": [{"tool_use_id": tid, "type": "tool_result", "content": out,
                                                         "is_error": False}]}
            self.lines.append(d)
        return self

    def save(self, bot_dir=None, order=None):
        p = os.path.join(CLAUDE, "projects", enc(self.cwd), self.sid + ".jsonl")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            for d in self.lines:
                f.write(json.dumps(d, separators=(",", ":"), ensure_ascii=False) + "\n")
        os.utime(p, (self.t, self.t))
        if order:
            wjson(os.path.join(APP, "orders", order + "-session.json"),
                  {"session_id": self.sid, "config_dir": CLAUDE, "cwd": self.cwd, "started": int(self.lines[0] and NOW)})
        return p


def task_file(order, who, where, msg, t, extra=""):
    p = os.path.join(APP, "orders", "%s-%s.md" % (order, time.strftime("%Y%m%d%H%M", time.gmtime(t))))
    write(p, "From: %s in %s\nThread: \nMessage:\n%s\n\nCoordination with the other workers: read the order board first.\n%s"
          % (who, where, msg, extra and "\n" + extra + "\n"))
    os.utime(p, (t, t))
    return p


CHATS = {}  # space or thread -> [(person key | "bot", t, text)]: what the fake Google Chat module serves


def write_orders():
    od = os.path.join(APP, "orders")
    os.makedirs(od, exist_ok=True)
    W = lambda *p: os.path.join(HOMED, "work", *p)  # noqa: E731
    board, arch = {}, {}

    def entry(name, who, where, ask, t0, status, notes=(), result="", upd=None, thread=""):
        board[name] = {"sender": who, "where": where, "thread": thread, "ask": ask, "status": status, "keys": [],
                       "notes": list(notes), "result": result, "started": iso(t0), "updated": iso(upd or t0 + 600)}

    # ORDER-0915: working (spinner on screen, a Bash call still running)
    t0 = NOW - 34 * 60
    ask = "Can you bump Node to 22 in acme-web and make sure CI stays green? The 18 runtime goes out of support next month."
    tf = task_file("ORDER-0915", "Ada Park", "Platform team", ask, t0)
    tx = Tx("ORDER-0915", W("acme-web"), t0)
    tx.user("Read %s now and follow it." % tf, 2)
    tx.say("On it. I'll update `.nvmrc`, the CI image and `engines`, then run the full test suite.", 20, end=False)
    tx.tool("Bash", {"command": "git checkout -b chore/node-22", "description": "New branch"}, "Switched to a new branch 'chore/node-22'")
    tx.tool("Edit", {"file_path": W("acme-web", ".nvmrc"), "old_string": "18", "new_string": "22"}, "File updated")
    tx.tool("Edit", {"file_path": W("acme-web", ".github/workflows/ci.yml"), "old_string": "node-version: 18",
                     "new_string": "node-version: 22"}, "File updated")
    tx.tool("Bash", {"command": "npm ci && npm run build", "description": "Install and build"},
            "added 1214 packages in 41s\n> acme-web@3.8.0 build\n> vite build\n✓ built in 18.42s")
    tx.say("Build is clean on Node 22. Running the tests now (about 2 minutes).", 10, end=False)
    tx.tool("Bash", {"command": "npm test -- --runInBand", "description": "Full test suite"}, None, dt=8)
    tx.save(order="ORDER-0915")
    entry("ORDER-0915", "Ada Park", "Platform team", ask, t0, "active",
          ["%sZ claimed acme-web#node-22" % hm(t0 + 60), "%sZ build green on Node 22, tests running" % hm(tx.t)], upd=tx.t)

    # ORDER-1042: waiting for you (last message asks a question)
    t0 = NOW - 52 * 60
    ask = "The nightly export in billing-svc failed again last night. Can you find out why and fix it?"
    tf = task_file("ORDER-1042", "Sam Rivera", "DM with Sam Rivera", ask, t0)
    tx = Tx("ORDER-1042", W("billing-svc"), t0)
    tx.user("Read %s now and follow it." % tf, 2)
    tx.tool("Bash", {"command": "kubectl -n billing logs job/nightly-export-28411 --tail=40", "description": "Job logs"},
            "ERROR export: invoice 88213 has currency NULL\nTraceback (most recent call last):\n  ...\nValueError: unknown currency None")
    tx.tool("Grep", {"pattern": "currency", "path": W("billing-svc", "export")}, "export/rows.py:47: cur = CURRENCIES[row.currency]")
    tx.tool("Edit", {"file_path": W("billing-svc", "export", "rows.py"), "old_string": "cur = CURRENCIES[row.currency]",
                     "new_string": "cur = CURRENCIES.get(row.currency or row.account_currency)"}, "File updated")
    tx.tool("Bash", {"command": "pytest tests/export -q", "description": "Export tests"}, "23 passed in 4.11s")
    tx.say("Found it: three invoices created by the new import have no currency, so the export crashed on the first one. "
           "The fix falls back to the account's currency and adds a test for it (PR billing-svc#77, tests green).\n\n"
           "Should I deploy the fix to staging now, or wait for Lee's review first?", 30)
    tx.save(order="ORDER-1042")
    entry("ORDER-1042", "Sam Rivera", "DM with Sam Rivera", ask, t0, "active",
          ["%sZ cause: invoices without currency; fix in billing-svc#77" % hm(tx.t - 60),
           "%sZ waiting on Alex: deploy to staging now?" % hm(tx.t)], upd=tx.t)

    # ORDER-1130: interview mode (AskUserQuestion picker open)
    t0 = NOW - 19 * 60
    ask = "Please plan the Postgres 16 upgrade for acme-api. Keep the downtime short and tell me what you need from us."
    tf = task_file("ORDER-1130", "Lee Chen", "Platform team", ask, t0)
    tx = Tx("ORDER-1130", W("acme-api"), t0)
    tx.user("Read %s now and follow it." % tf, 2)
    tx.tool("Read", {"file_path": W("acme-api", "docs", "database.md")}, "Postgres 14.11, 180 GB, logical replication off")
    tx.tool("Bash", {"command": "psql -c 'select count(*) from pg_extension'", "description": "Extensions"}, " count \n-------\n     4")
    tx.say("Two choices decide the plan, so I'm asking before I write it.", 15, end=False)
    tx.tool("AskUserQuestion", {"questions": [
        {"question": "When should the Postgres 16 upgrade run?", "header": "Window", "multiSelect": False,
         "options": [{"label": "Saturday 06:00 UTC", "description": "Lowest traffic of the week"},
                     {"label": "Tuesday 22:00 UTC", "description": "Inside the regular change window"}]},
        {"question": "Which upgrade method should I plan for?", "header": "Method", "multiSelect": False,
         "options": [{"label": "pg_upgrade --link", "description": "About 10 minutes of downtime"},
                     {"label": "Logical replication", "description": "Near-zero downtime, two days of setup"}]}]},
        None, dt=10)
    tx.save(order="ORDER-1130")
    entry("ORDER-1130", "Lee Chen", "Platform team", ask, t0, "active", ["%sZ asked Alex: window + method" % hm(tx.t)], upd=tx.t)

    # ORDER-1205: finished (session closed)
    t0 = NOW - 2 * 3600
    ask = "Could you review acme-api#418 (rate limiter) and approve it if it looks good?"
    tf = task_file("ORDER-1205", "Priya Nair", "DM with Priya Nair", ask, t0)
    tx = Tx("ORDER-1205", W("acme-api"), t0)
    tx.user("Read %s now and follow it." % tf, 2)
    tx.tool("Bash", {"command": "gh pr diff 418 --repo acme-co/acme-api", "description": "PR diff"}, "+ class TokenBucket:\n+   ...")
    tx.tool("Bash", {"command": "gh pr checks 418 --repo acme-co/acme-api", "description": "CI checks"}, "All checks were successful")
    rep = ("Reviewed acme-api#418. The token bucket is correct and well tested; I left two small comments "
           "(a missing type hint, and the burst default should come from config). Approved.")
    tx.tool("Bash", {"command": "python3 gchat.py --thread spaces/DMPRI1 <<'EOF'\n%s\nEOF" % rep,
                     "description": "Reply in Priya's DM"}, "posted spaces/DMPRI1/messages/m3")
    tx.say(rep, 10)
    tx.save(order="ORDER-1205")
    entry("ORDER-1205", "Priya Nair", "DM with Priya Nair", ask, t0, "done",
          ["%sZ reviewing" % hm(t0 + 60)], "Approved acme-api#418 with 2 small comments.", upd=tx.t, thread="spaces/DMPRI1")
    CHATS["spaces/DMPRI1"] = [("priya", t0 - 20, ask), ("bot", t0 + 15, "\U0001f916 Checking, I'll update you here."),
                              ("bot", tx.t - 8, "\U0001f916 " + rep)]

    # ORDER-0740: done earlier today, session closed
    t0 = NOW - 5 * 3600
    ask = "Rotate the staging API key for acme-api and update the secret, please."
    tf = task_file("ORDER-0740", "Ada Park", "Platform team", ask, t0)
    tx = Tx("ORDER-0740", W("acme-api"), t0)
    tx.user("Read %s now and follow it." % tf, 2)
    tx.tool("Bash", {"command": "./scripts/rotate-key.sh staging", "description": "Rotate the key"}, "new key id k-staging-0042 active")
    tx.say("Done: the staging key is rotated (new key id k-staging-0042), the secret is updated and the old key is "
           "revoked. Health checks on staging are green.", 30)
    tx.save(order="ORDER-0740")
    entry("ORDER-0740", "Ada Park", "Platform team", ask, t0, "done", [], "Staging key rotated, secret updated, old key revoked.",
          upd=tx.t)

    # ORDER-0805: a scheduled task (clock icon), done
    t0 = NOW - 4 * 3600
    ask = "Summarise the tasks finished yesterday in five lines."
    tx = Tx("ORDER-0805", HOMED, t0)
    tx.user("%s (from the dashboard): %s" % (OWNER, ask), 2)
    tx.say("Yesterday:\n1. acme-web: login page fix shipped (Ada).\n2. billing-svc: invoice PDF footer corrected (Sam).\n"
           "3. acme-api: two dependency bumps merged.\n4. Staging DB disk raised to 200 GB.\n5. No incidents.", 40)
    tx.save(order="ORDER-0805")
    entry("ORDER-0805", OWNER, "dashboard", ask, t0, "done", [], "Daily summary posted.", upd=tx.t)
    wjson(os.path.join(od, "ORDER-0805-scheduled.json"), {"id": "daily-summary", "title": "Daily summary", "t": int(t0)})

    # finished "setup" chats: Claude configures the dashboard for the owner (Claude-first settings)
    t0 = NOW - 3 * 3600 - 20 * 60
    ask = "Set up the remote machine where client workers run (Settings > Connections > Remote machine)."
    tx = Tx("ORDER-1310", HOMED, t0)
    tx.user("%s (from the dashboard): %s" % (OWNER, ask), 2)
    tx.say("I'll ask two quick questions, then do the setup myself.", 10, end=False)
    tx.tool("AskUserQuestion", {"questions": [
        {"question": "How can this computer reach the remote machine?", "header": "Reach", "multiSelect": False,
         "options": [{"label": "SSH alias", "description": "It is already in ~/.ssh/config"},
                     {"label": "AWS SSM", "description": "An EC2 / WorkSpace registered with Systems Manager, no open port"},
                     {"label": "Tailscale", "description": "Both machines join the same tailnet; plain SSH over it"}]},
        {"question": "Can the machine be stopped when nobody uses it?", "header": "Wake", "multiSelect": False,
         "options": [{"label": "Always on", "description": "Nothing to start first"},
                     {"label": "AWS WorkSpace", "description": "Start it automatically when it is stopped"}]}]},
        'User has answered your questions: "How can this computer reach the remote machine?"="Tailscale", '
        '"Can the machine be stopped when nobody uses it?"="Always on". You can now continue with the answers in mind.', dt=40)
    tx.tool("Bash", {"command": "tailscale status | grep devbox", "description": "Find the machine on the tailnet"},
            "devbox.example.com  devbox  alex@  linux  -")
    tx.tool("Bash", {"command": "ssh-keygen -t ed25519 -f ~/.ssh/remote_agent -N '' -C agentlord", "description": "Create a key"},
            "Your public key has been saved in ~/.ssh/remote_agent.pub")
    tx.say("Add this line to `~/.ssh/authorized_keys` on devbox, then tell me when it's there:\n\n"
           "`ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI...demo agentlord`", 20)
    tx.user("done", 60)
    tx.tool("Bash", {"command": "python3 -c \"import sys;sys.path.insert(0,'core');import remote;"
                     "print(remote.save({'method':'ssh','host':'devbox.example.com','user':'alex','key':'~/.ssh/remote_agent'}));"
                     "print(remote.test())\"", "description": "Save and test"},
            "(True, 'remote machine saved (ssh devbox.example.com)')\n(True, 'connected (Linux); claude and tmux found')")
    tx.say("Saved and tested: **reachable**. devbox answers over Tailscale SSH, and claude and tmux are installed there. "
           "The Remote machine card now shows it; client workers will start on devbox.", 20)
    tx.save(order="ORDER-1310")
    entry("ORDER-1310", OWNER, "dashboard", ask, t0, "done", [], "Remote machine saved and tested: reachable.", upd=tx.t)

    t0 = NOW - 2 * 3600 - 45 * 60
    ask = ("Configure worker safety for me. What I want: teammates' workers only see ~/work, never ~/.ssh or ~/.secrets, "
           "ask before changes, and can never run terraform destroy.")
    tx = Tx("ORDER-1335", HOMED, t0)
    tx.user("%s (from the dashboard): %s" % (OWNER, ask), 2)
    tx.tool("Bash", {"command": "curl -s -H 'X-Dash: 1' http://127.0.0.1:8899/api/safety", "description": "Current settings"},
            '{"profiles": {"teammate": {"permission": "default", "sandbox": false, "limits": []}, ...}}')
    tx.say("Here is the change for the **teammate** profile:\n\n"
           "| Setting | Before | After |\n|---|---|---|\n"
           "| Permission | Ask | Ask |\n| Sandbox | off | on |\n| Read-write | - | ~/work |\n"
           "| Hidden | - | ~/.ssh, ~/.secrets, ~/.aws/credentials |\n"
           "| Hard limits | none | terraform destroy, rm -rf ~, git push --force |\n\n"
           "Saving it through the dashboard so both computers get it.", 30, end=False)
    tx.tool("Bash", {"command": "curl -s -X POST -H 'X-Dash: 1' http://127.0.0.1:8899/api/action -d @/tmp/teammate.json",
                     "description": "Save the teammate profile"}, '{"ok": true, "msg": "saved teammate: default, sandboxed, 3 limits"}')
    tx.tool("Bash", {"command": "curl -s -X POST -H 'X-Dash: 1' http://127.0.0.1:8899/api/action -d '{\"action\":\"safety_test\",\"profile\":\"teammate\"}'",
                     "description": "Test the sandbox"}, "~/work  read-write\n~/.ssh  hidden (empty)\n~/.secrets  hidden (empty)")
    tx.say("Done. Teammate workers now run sandboxed: ~/work is read-write, ~/.ssh and ~/.secrets are hidden (tested), "
           "and `terraform destroy` is blocked (2 sample commands blocked, 2 allowed). Applies to workers started from now on.", 20)
    tx.save(order="ORDER-1335")
    entry("ORDER-1335", OWNER, "dashboard", ask, t0, "done", [], "Teammate profile: sandbox on, 3 hard limits, tested.", upd=tx.t)

    t0 = NOW - 2 * 3600
    ask = "Connect Jira (acme.atlassian.example.com) so workers can read and comment on tickets."
    tx = Tx("ORDER-1402", HOMED, t0)
    tx.user("%s (from the dashboard): %s" % (OWNER, ask), 2)
    tx.say("Create an API token at id.atlassian.com > Security > API tokens, then paste it into "
           "`config/env.secret` as `JIRA_API_TOKEN=` yourself (I never ask you to paste it here). Tell me when it's saved.", 15)
    tx.user("saved", 90)
    tx.tool("Bash", {"command": "grep -c '^JIRA_API_TOKEN=' config/env.secret && stat -c %a config/env.secret",
                     "description": "Token present, file private"}, "1\n600")
    tx.tool("Bash", {"command": "curl -s -u alex@example.com:$JIRA_API_TOKEN https://acme.atlassian.example.com/rest/api/3/myself | jq -r .displayName",
                     "description": "Test the token"}, "Alex Morgan")
    tx.say("Token saved (file is private, 600) and **Test OK**: Jira answers as Alex Morgan. Workers can now read tickets "
           "and comment; I did not give them permission to change ticket status.", 20)
    tx.save(order="ORDER-1402")
    entry("ORDER-1402", OWNER, "dashboard", ask, t0, "done", [], "Jira token saved, test OK.", upd=tx.t)

    # ORDER-0955: needed the owner once (prod delete), answered with one tap, reply posted in the thread
    t0 = NOW - 3 * 3600 - 30 * 60
    ask = "Can you drop the old audit_log_2023 table in prod? It's 400 GB and nothing reads it any more."
    tf = task_file("ORDER-0955", "Ada Park", "Platform team", ask, t0)
    tx = Tx("ORDER-0955", W("acme-api"), t0)
    tx.user("Read %s now and follow it." % tf, 2)
    tx.tool("Bash", {"command": "psql \"$PROD_RO\" -c \"select pg_size_pretty(pg_total_relation_size('audit_log_2023'))\"",
                     "description": "Table size (read-only)"}, " pg_size_pretty \n----------------\n 402 GB")
    tx.tool("Grep", {"pattern": "audit_log_2023", "path": W()}, "No matches found")
    q = ("Nothing references audit_log_2023 (402 GB). Dropping it deletes production data, and Ada's level is "
         "\"changes\", so I need your OK first.\n\nDrop it now, after a snapshot?")
    tx.tool("Bash", {"command": "python3 gchat.py --thread spaces/TEAM01/threads/T0955 <<'EOF'\nThis deletes production data, "
                     "so I've asked Alex first. I'll update you here.\nEOF", "description": "Tell Ada"}, "posted")
    tx.say(q, 20)
    t_ans = tx.t + 6 * 60
    tx.user("%s (from the dashboard): Yes. Snapshot first, then drop it." % OWNER, 6 * 60)
    tx.tool("Bash", {"command": "./scripts/db-snapshot.sh prod audit-log-2023-final", "description": "Snapshot first"},
            "snapshot snap-prod-0187 complete (402 GB)")
    tx.tool("Bash", {"command": "psql \"$PROD\" -c 'drop table audit_log_2023'", "description": "Drop the table"}, "DROP TABLE")
    rep = "Done: snapshot snap-prod-0187 taken, then audit_log_2023 dropped. 402 GB freed on the prod database."
    tx.tool("Bash", {"command": "python3 gchat.py --thread spaces/TEAM01/threads/T0955 <<'EOF'\n%s\nEOF" % rep,
                     "description": "Reply in the thread"}, "posted")
    tx.say(rep, 10)
    tx.save(order="ORDER-0955")
    entry("ORDER-0955", "Ada Park", "Platform team", ask, t0, "done",
          ["%sZ waiting on Alex: drop a prod table (402 GB)?" % hm(t0 + 90), "%sZ Alex: yes, snapshot first" % hm(t_ans)],
          "Snapshot taken, table dropped, 402 GB freed.", upd=tx.t, thread="spaces/TEAM01/threads/T0955")
    CHATS["spaces/TEAM01/threads/T0955"] = [
        ("ada", t0 - 20, ask), ("bot", t0 + 15, "\U0001f916 Checking, I'll update you here."),
        ("bot", t0 + 95, "\U0001f916 This deletes production data, so I've asked Alex first. I'll update you here."),
        ("bot", tx.t - 8, "\U0001f916 " + rep), ("ada", tx.t + 120, "Perfect, thanks!")]

    # ORDER-1110: a read-only teammate (support); the sandboxed worker answers within her rules, nobody else needed
    t0 = NOW - 80 * 60
    ask = "Customer 4471 says their March invoice export is missing. Can you check and re-run it for them?"
    tf = task_file("ORDER-1110", "Maya Ortiz", "DM with Maya Ortiz", ask, t0, "Access level of Maya Ortiz (set by the owner): "
                   "read-only: look things up and answer; every change (any env) needs the owner first.\nRules for Maya Ortiz: "
                   "Support team: look things up and answer customers' questions. Never re-run jobs or change data; hand "
                   "changes to Sam.\nWorker safety: teammate profile, sandboxed (~/work read-write; ~/.ssh, ~/.secrets hidden).")
    tx = Tx("ORDER-1110", W("billing-svc"), t0)
    tx.user("Read %s now and follow it." % tf, 2)
    tx.tool("Bash", {"command": "./scripts/exports.sh list --customer 4471 --month 2026-03", "description": "Find the export (read-only)"},
            "export-2026-03-4471.csv  212 rows  created 2026-04-01 02:04 UTC  link expired 2026-12-02")
    tx.tool("Bash", {"command": "./scripts/exports.sh link --customer 4471 --month 2026-03 --days 7", "description": "New download link"},
            "https://billing.acme.example.com/exports/4471/2026-03?t=7d")
    rep = ("The March export is not missing: export-2026-03-4471.csv exists (212 rows). The customer's download link "
           "expired on 2 Dec. Here is a fresh one, valid 7 days: https://billing.acme.example.com/exports/4471/2026-03\n"
           "Your access is read-only, so I did not re-run anything. If the file itself looks wrong, Sam can re-run it.")
    tx.tool("Bash", {"command": "python3 gchat.py --thread spaces/DMMAY1 <<'EOF'\n%s\nEOF" % rep, "description": "Reply to Maya"}, "posted")
    tx.say(rep, 10)
    tx.save(order="ORDER-1110")
    entry("ORDER-1110", "Maya Ortiz", "DM with Maya Ortiz", ask, t0, "done", ["%sZ read-only lookup" % hm(t0 + 60)],
          "Export exists; sent a fresh 7-day link. Nothing re-run (read-only).", upd=tx.t, thread="spaces/DMMAY1")
    CHATS["spaces/DMMAY1"] = [("maya", t0 - 20, ask), ("bot", t0 + 15, "\U0001f916 Checking, I'll update you here."),
                              ("bot", tx.t - 8, "\U0001f916 " + rep), ("maya", tx.t + 90, "That's it, they have it now. Thank you!")]

    # ORDER-1225: working, stopped on a permission screen (teammate workers ask first); answered from the chat
    t0 = NOW - 6 * 60
    ask = "The staging queue workers look stuck since the last deploy. Can you restart them?"
    tf = task_file("ORDER-1225", "Lee Chen", "Platform team", ask, t0)
    tx = Tx("ORDER-1225", W("acme-api"), t0)
    tx.user("Read %s now and follow it." % tf, 2)
    tx.tool("Bash", {"command": "kubectl -n staging get pods -l app=queue-worker", "description": "Queue worker pods"},
            "queue-worker-7d9c-2xk4p  1/1  Running  0  3h12m\nqueue-worker-7d9c-9fz7q  1/1  Running  0  3h12m")
    tx.say("Both workers are up but have processed nothing for 41 minutes. Restarting them.", 15, end=False)
    tx.tool("Bash", {"command": "kubectl -n staging rollout restart deploy/queue-worker",
                     "description": "Restart the staging queue workers"}, None, dt=5)
    tx.save(order="ORDER-1225")
    entry("ORDER-1225", "Lee Chen", "Platform team", ask, t0, "active", ["%sZ restarting staging queue workers" % hm(tx.t)],
          upd=tx.t, thread="spaces/TEAM01/threads/T1225")
    CHATS["spaces/TEAM01/threads/T1225"] = [("lee", t0 - 20, ask), ("bot", t0 + 15, "\U0001f916 Checking, I'll update you here.")]
    CHATS["spaces/DMSAM1"] = [("sam", NOW - 52 * 60 - 20, "The nightly export in billing-svc failed again last night. "
                                                          "Can you find out why and fix it?"),
                              ("bot", NOW - 52 * 60 + 15, "\U0001f916 Checking, I'll update you here.")]
    CHATS["spaces/TEAM01/threads/T1130"] = [("lee", NOW - 19 * 60 - 20, "Please plan the Postgres 16 upgrade for acme-api. "
                                             "Keep the downtime short and tell me what you need from us."),
                                            ("bot", NOW - 19 * 60 + 15, "\U0001f916 Checking, I'll update you here.")]
    board["ORDER-1042"]["thread"] = "spaces/DMSAM1"
    board["ORDER-1130"]["thread"] = "spaces/TEAM01/threads/T1130"

    wjson(os.path.join(od, "board.json"), board)

    # older orders (archive, shown up to 14 days)
    old = [("ORDER-0612", "Sam Rivera", "DM with Sam Rivera", 2, "Add a retry to the invoice webhook in billing-svc",
            "Retry with backoff added (billing-svc#74), deployed to staging."),
           ("ORDER-1418", "Lee Chen", "Platform team", 3, "Why is the acme-api p95 latency up since Monday?",
            "A missing index on orders.customer_id; added it, p95 back to 120 ms."),
           ("ORDER-1003", "Priya Nair", "DM with Priya Nair", 5, "Write release notes for acme-web 3.8",
            "Release notes drafted and posted in the thread."),
           ("ORDER-1550", "Ada Park", "Platform team", 6, "Clean up the unused feature flags in acme-web",
            "Removed 9 stale flags (acme-web#205)."),
           ("ORDER-0930", "Sam Rivera", "Ops room", 9, "Set up an alert when the export job runs longer than 1 h",
            "Alert added; it posts in the Ops room.")]
    hist = [  # (who, where, ask, result, needed-note or "")
        ("Ada Park", "Platform team", "Bump the eslint config in acme-web", "eslint config bumped, lint clean (acme-web#198).", ""),
        ("Lee Chen", "Platform team", "Is staging on the same Redis version as prod?", "Yes, both run Redis 7.2.5.", ""),
        ("Priya Nair", "DM with Priya Nair", "Summarise the open PRs on acme-api", "6 open PRs summarised in the thread.", ""),
        ("Sam Rivera", "DM with Sam Rivera", "Why did invoice PDF 88120 render without a logo?", "A CDN timeout; re-rendered it.", ""),
        ("Maya Ortiz", "DM with Maya Ortiz", "Which plan is customer 3920 on?", "Team plan, 14 seats, renews 3 Jan.", ""),
        ("Ada Park", "Platform team", "Scale prod web from 4 to 6 pods for the launch", "Scaled to 6 after Alex's OK.", "waiting on Alex: prod scale"),
        ("Lee Chen", "Platform team", "Add a dashboard panel for queue depth", "Panel added to the staging dashboard.", ""),
        ("Maya Ortiz", "DM with Maya Ortiz", "Did customer 5102's payment go through?", "Yes, paid 9 Dec 14:02 UTC.", ""),
        ("Sam Rivera", "Ops room", "Rotate the export job's service account key", "Key rotated after Alex's OK.", "waiting on Alex: key rotation"),
        ("Priya Nair", "DM with Priya Nair", "Fix the broken link in the acme-web footer", "Fixed (acme-web#201).", ""),
        ("Ada Park", "Platform team", "Upgrade the staging Kubernetes node pool", "Node pool on 1.31, all pods healthy.", ""),
        ("Lee Chen", "Platform team", "Why are CI runs slower this week?", "Cache key changed; fixed, runs back to 6 min.", ""),
        ("Maya Ortiz", "DM with Maya Ortiz", "Export the usage report for customer 2280", "Report link sent (read-only lookup).", ""),
        ("Sam Rivera", "DM with Sam Rivera", "Add a unit test for the VAT rounding", "Test added (billing-svc#79).", ""),
        ("Priya Nair", "DM with Priya Nair", "Approve the copy change in acme-web#203", "Reviewed and approved.", ""),
        ("Ada Park", "Platform team", "Delete the old staging buckets", "4 buckets deleted after Alex's OK.", "waiting on Alex: delete buckets"),
        ("Lee Chen", "Platform team", "Check the TLS expiry on api.acme.example.com", "Valid until 3 Mar; renewal is automatic.", ""),
        ("Maya Ortiz", "DM with Maya Ortiz", "How many seats does customer 4471 use?", "11 of 15 seats.", ""),
        ("Sam Rivera", "DM with Sam Rivera", "Re-run the failed export for 30 Nov", "Re-run done, 1,204 rows.", ""),
        ("Priya Nair", "DM with Priya Nair", "Draft the incident summary for Tuesday", "Draft posted in the thread.", ""),
        ("Ada Park", "Platform team", "Pin the Python base image to 3.12.8", "Pinned in acme-api and billing-svc.", ""),
        ("Lee Chen", "Platform team", "Change the prod alert threshold for 5xx", "Threshold 2% after Alex's OK.", "waiting on Alex: prod alert change"),
        ("Maya Ortiz", "DM with Maya Ortiz", "Is the EU region affected by today's incident?", "No, only us-east was affected.", ""),
        ("Sam Rivera", "Ops room", "Why did last night's backup take 2 hours?", "Vacuum ran at the same time; moved it.", ""),
        ("Priya Nair", "DM with Priya Nair", "List the feature flags older than 90 days", "12 flags listed in the thread.", ""),
        ("Ada Park", "Platform team", "Add Dependabot to billing-svc", "Dependabot enabled, weekly.", ""),
        ("Lee Chen", "Platform team", "Benchmark the new JSON serializer", "1.8x faster, numbers in the thread.", ""),
        ("Maya Ortiz", "DM with Maya Ortiz", "Send customer 3301 their last 3 invoices", "Links sent (read-only lookup).", "")]
    for i, (who, where, ask, res, need) in enumerate(hist):
        name = "ORDER-%02d%02d" % (8 + (i * 7) % 11, (i * 13) % 60)
        t0 = NOW - (1 + (i * 29) // len(hist)) * 86400 - (2 + i % 7) * 3600
        while name in arch or name in board:
            name += "x"
        arch[name] = {"sender": who, "where": where, "thread": "", "ask": ask, "started": iso(t0), "updated": iso(t0 + 1500),
                      "ended": iso(t0 + 1500), "status": "done", "result": res, "src": "board", "last": iso(t0 + 1400),
                      "notes": ["%sZ %s" % (hm(t0 + 300), need)] if need else []}
        write(os.path.join(od, name + "-last-reply.md"), "<!-- t=%d src=transcript -->\n%s\n" % (int(t0 + 1400), res))
    for name, who, where, days, ask, res in old:
        t0 = NOW - days * 86400 - 3 * 3600
        arch[name] = {"sender": who, "where": where, "thread": "", "ask": ask, "started": iso(t0), "updated": iso(t0 + 1800),
                      "ended": iso(t0 + 1800), "status": "done", "result": res, "src": "board", "last": iso(t0 + 1700)}
        write(os.path.join(od, name + "-last-reply.md"), "<!-- t=%d src=transcript -->\n%s\n" % (int(t0 + 1700), res))
    wjson(os.path.join(od, "archive.json"), arch)

    # the owner's main session WORK (transcript found through <config>/sessions/<pane pid>.json)
    tx = Tx("WORK", W(), NOW - 70 * 60)
    tx.user("Which of our repos still pin Python 3.9?", 2)
    tx.tool("Grep", {"pattern": "python_requires|python-version", "path": W()}, "billing-svc/setup.cfg: python_requires = >=3.9")
    tx.say("Only billing-svc still allows 3.9 (setup.cfg). acme-api and acme-web are on 3.12 already.", 20)
    return tx.save(), tx.sid, tx.cwd


def write_logs():
    t = NOW
    L = lambda dt, s: "%s %s" % (logts(t - dt), s)  # noqa: E731
    write(os.path.join(APP, "chat-orders.log"), "\n".join([
        L(5 * 3600, "ask from Ada Park in Platform team -> ORDER-0740"),
        L(2 * 3600, "ask from Priya Nair (DM) -> ORDER-1205"),
        L(52 * 60, "ask from Sam Rivera (DM) -> ORDER-1042"),
        L(34 * 60, "ask from Ada Park in Platform team -> ORDER-0915"),
        L(19 * 60, "ask from Lee Chen in Platform team -> ORDER-1130"),
        L(60, "poll ok (2 spaces, 3 DMs)")]) + "\n")
    write(os.path.join(APP, "gchat-bridge.log"), L(70 * 60, "gchat msg 'which repos still pin python 3.9' -> WORK") + "\n")
    write(os.path.join(APP, "teams-mediator.log"), L(3 * 3600, "poll ok (1 chat)") + "\n")
    write(os.path.join(APP, "teams-keeper.log"), "\n".join([L(40 * 60, "login check: ok (token valid 52 min)"),
                                                             L(5 * 60, "login check: ok, renewed")]) + "\n")
    write(os.path.join(APP, "alert-watcher.log"), "\n".join([L(3 * 3600, "alarm acme-api-5xx-rate ALARM"),
                                                              "  -> not urgent (one spike, back to normal)"]) + "\n")
    write(os.path.join(APP, "bridge.log"), L(20 * 60, "telegram: /status from owner") + "\n")
    write(os.path.join(APP, "bot-host.log"), L(60, "heartbeat ok (laptop active)") + "\n")
    write(os.path.join(APP, "deploy-watch.log"), "\n".join([
        L(3 * 3600, "acme-web 3.8.1 deployed to staging"), L(2 * 3600, "billing-svc 2.4.0 deployed to prod"),
        L(25 * 60, "acme-api staging health check green")]) + "\n")
    write(os.path.join(APP, "dashboard", "laptop-history.log"), "")
    # Teams signed in (Teams Login Keeper state) and the remote machine for the CLIENT workspace
    wjson(os.path.join(APP, "run", "teams-login.json"), {"state": "ok", "checked": int(time.time()) - 240})
    wjson(os.path.join(APP, "config", "local", "remote.json"), {
        "method": "ssh", "host": "devbox.example.com", "user": "alex", "key": "~/.ssh/remote_agent", "port": 22,
        "dir": "~/agentlord-remote"})
    # knowledge (self-learning lessons)
    wjson(os.path.join(APP, "run", "lessons.json"), {"lessons": [
        {"id": "L1", "text": "acme-api migrations must run with --lock-timeout=5s, or they block writes during peak.",
         "why": "A migration held a lock for 4 minutes last month.", "scope": "work", "topic": "databases", "status": "active",
         "by": "worker", "sources": ["ORDER-1418"], "created": int(NOW - 3 * 86400), "updated": int(NOW - 3 * 86400), "seen": 3},
        {"id": "L2", "text": "billing-svc exports run at 02:00 UTC; never deploy billing-svc between 01:30 and 03:00 UTC.",
         "why": "", "scope": "work", "topic": "deploys", "status": "active", "by": "owner", "sources": [],
         "created": int(NOW - 6 * 86400), "updated": int(NOW - 6 * 86400), "seen": 1},
        {"id": "L3", "text": "Sam prefers one short summary message instead of step-by-step updates.",
         "why": "", "scope": "all", "topic": "people", "status": "active", "by": "worker", "sources": ["ORDER-0612"],
         "created": int(NOW - 2 * 86400), "updated": int(NOW - 2 * 86400), "seen": 2},
        {"id": "L5", "text": "In the client workspace, always run the test suite on the remote executor, never locally.",
         "why": "The local machine has no access to the client's staging data.", "scope": "client", "topic": "testing",
         "status": "active", "by": "owner", "sources": [], "created": int(NOW - 4 * 86400), "updated": int(NOW - 4 * 86400),
         "seen": 1},
        {"id": "L6", "text": "Dropping or deleting anything in prod: take a snapshot first, then ask Alex once with the size.",
         "why": "Alex answered \"snapshot first\" on ORDER-0955.", "scope": "work", "topic": "databases", "status": "active",
         "by": "worker", "sources": ["ORDER-0955"], "created": int(NOW - 3 * 3600), "updated": int(NOW - 3 * 3600), "seen": 1},
        {"id": "L4", "text": "Workers may restart the staging queue workers without asking.",
         "why": "Proposed after ORDER-0930.", "scope": "work", "topic": "permissions", "status": "proposed", "by": "worker",
         "sources": ["ORDER-0930"], "created": int(NOW - 86400), "updated": int(NOW - 86400), "seen": 1}]})


# ------------------------------------------------------------------------------------------------- tmux panes
SEP = "─" * 76
SCREENS = {
    "ORDER-0915": [
        "● Build is clean on Node 22. Running the tests now (about 2 minutes).", "",
        "● Bash(npm test -- --runInBand)", "  ⎿  PASS src/auth/login.test.ts", "     PASS src/cart/total.test.ts",
        "     PASS src/api/client.test.ts", "     … +58 suites", "",
        "{spin} Running the test suite… ({secs}s · ↓ 2.4k tokens · esc to interrupt)", "",
        SEP, "❯ ", SEP, "  ⏵⏵ accept edits on (shift+tab to cycle)"],
    "ORDER-1042": [
        "● Bash(pytest tests/export -q)", "  ⎿  23 passed in 4.11s", "",
        "● Found it: three invoices created by the new import have no currency, so the export crashed on the",
        "  first one. The fix falls back to the account's currency and adds a test for it (PR billing-svc#77,",
        "  tests green).", "",
        "  Should I deploy the fix to staging now, or wait for Lee's review first?", "",
        SEP, "❯ ", SEP, "  ? for shortcuts"],
    "ORDER-1130": [
        "● Two choices decide the plan, so I'm asking before I write it.", "",
        SEP, " ←  ☐ Window  ☐ Method  ✔ Submit  →", "",
        "When should the Postgres 16 upgrade run?", "",
        "❯ 1. Saturday 06:00 UTC", "     Lowest traffic of the week",
        "  2. Tuesday 22:00 UTC", "     Inside the regular change window",
        "  3. Type something.", "",
        "Enter to select · Tab/Arrow keys to navigate · Esc to cancel"],
    "ORDER-1225": [
        "● Both workers are up but have processed nothing for 41 minutes. Restarting them.", "",
        "● Bash(kubectl -n staging rollout restart deploy/queue-worker)", "  ⎿  Waiting…", "",
        SEP, " Bash command", " Restart the staging queue workers", "",
        "╌" * 76, " kubectl -n staging rollout restart deploy/queue-worker", "╌" * 76, "",
        " Do you want to proceed?", " ❯ 1. Yes",
        "   2. Yes, and don't ask again for kubectl -n staging rollout commands in ~/work/acme-api",
        "   3. No", "", " esc to cancel"],
    "WORK": [
        "> Which of our repos still pin Python 3.9?", "",
        "● Grep(python_requires|python-version)", "  ⎿  Found 1 file", "",
        "● Only billing-svc still allows 3.9 (setup.cfg). acme-api and acme-web are on 3.12 already.", "",
        SEP, "❯ ", SEP, "  ? for shortcuts"],
}

PANE_PY = r'''import os, sys, time, json
lines = json.load(open(sys.argv[1]))
try:  # like the real TUI: the input box sits at the bottom of the window
    rows = os.get_terminal_size().lines
except OSError:
    rows = 36
lines = [""] * max(0, rows - len(lines) - 1) + lines
spin = "{spin}" in "\n".join(lines)
t0 = time.time() - 72
frames = "✻✽✶✢"
i = 0
while True:
    out = "\n".join(lines).replace("{spin}", frames[i % 4]).replace("{secs}", str(int(time.time() - t0)))
    sys.stdout.write("\033[H\033[2J" + out)
    sys.stdout.flush()
    if not spin:
        while True:
            time.sleep(3600)
    i += 1
    time.sleep(2)
'''


def tmux(*a, check=True):
    return subprocess.run([os.path.join(BIN, "tmux")] + list(a), env=env(), capture_output=True, text=True, check=check)


def start_panes():
    sd = os.path.join(BASE, "screens")
    write(os.path.join(sd, "pane.py"), PANE_PY)
    for name, lines in SCREENS.items():
        wjson(os.path.join(sd, name + ".json"), lines)
        cwd = os.path.join(HOMED, "work") if name != "WORK" else os.path.join(HOMED, "work")
        tmux("new-session", "-d", "-s", name, "-x", "110", "-y", "36", "-c", cwd,
             "python3 %s %s" % (os.path.join(sd, "pane.py"), os.path.join(sd, name + ".json")))
    tmux("new-session", "-d", "-s", "KEEPER", "-c", HOMED, "sleep 1000000")


def register_work_session(sid, cwd):
    r = tmux("list-panes", "-t", "=WORK:", "-F", "#{pane_pid}")
    pid = (r.stdout.split() or [""])[0]
    if pid.isdigit():
        wjson(os.path.join(CLAUDE, "sessions", pid + ".json"), {"sessionId": sid, "cwd": cwd, "pid": int(pid)})


# ------------------------------------------------------------------------------------------------- heartbeat
BEAT = ["telegram-bridge", "gchat-bridge", "chat-orders", "teams-mediator", "alert-watcher"]


def beat_loop():
    """Keeps the fictional lease fresh and the bot markers alive (one tiny process, stopped with the demo)."""
    while True:
        t = int(time.time())
        wjson(os.path.join(APP, "bot-host-cache.json"), {"active": "laptop", "seq": 42, "confirmed": t})
        for s in BEAT:
            write(os.path.join(APP, "run", s + ".state"), "active %d %d\n" % (t, os.getpid()))
        time.sleep(20)



# The demo's stand-in for core/gchat.py (written over the copy in app/, never the repo): serves the fictional threads of
# run/demo-chat.json and records posts there. No network, no credentials.
FAKE_GCHAT = r"""import json, os, time
_RUN = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "run", "demo-chat.json")
OWNER, SPACE, MARK, CRED = "users/1000", "spaces/NOTES1", "\U0001f916", ""


def md(t):
    return t


def _load():
    try:
        return json.load(open(_RUN))
    except Exception:
        return {"threads": {}, "names": {}}


def api(method, path, body=None, params=None, poster=None, **kw):
    d = _load()
    space = "/".join(path.split("/")[:2])
    flt = (params or {}).get("filter") or ""
    thread = flt.split('thread.name = "')[1].rstrip('"') if 'thread.name = "' in flt else ""
    key = thread or space
    if method == "POST":
        key = ((body or {}).get("thread") or {}).get("name") or space
        d["threads"].setdefault(key, []).append(["owner", int(time.time()), (body or {}).get("text", "")])
        json.dump(d, open(_RUN, "w"))
        return {"name": "%s/messages/demo%d" % (space, int(time.time()))}
    if method != "GET" or not path.endswith("/messages"):
        return {}
    out = []
    for i, (who, t, text) in enumerate(d["threads"].get(key, [])):
        me = who in ("bot", "owner")
        out.append({"name": "%s/messages/m%d" % (space, i), "text": text,
                    "createTime": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t)),
                    "sender": {"name": OWNER if me else "users/" + d["names"].get(who, ["", who])[0],
                               "displayName": d["names"].get(who, ["", who])[1]}})
    return {"messages": out}
"""


def write_chat():
    names = {k: [v["user"].split("/")[1], v["name"]] for k, v in PEOPLE.items()}
    wjson(os.path.join(APP, "run", "demo-chat.json"), {"threads": {k: [list(m) for m in v] for k, v in CHATS.items()},
                                                       "names": names})
    write(os.path.join(APP, "core", "gchat.py"), FAKE_GCHAT)


def cmd_starting():
    """A new task the owner just started: request saved, worker up, Claude reading the setup (Start progress)."""
    st = load_state()
    if not st:
        raise SystemExit("demo not running")
    od, now, name = os.path.join(APP, "orders"), time.time(), "ORDER-1450"
    text = "Add a health check endpoint to acme-api and open a draft PR. Keep the change small and add a test."
    wjson(os.path.join(od, "requests", "done", "%d-%s.json" % (now, name)),
          {"ts": iso(now - 9), "name": name, "text": text, "at": iso(now - 8), "result": "started"})
    wjson(os.path.join(od, name + "-start.json"), {"picked": int(now - 8), "tmux": int(now - 7), "ready": int(now - 4),
                                                   "sent": int(now - 3)})
    tx = Tx(name, os.path.join(HOMED, "work", "acme-api"), now - 3)
    tx.user("%s (from the dashboard): %s" % (OWNER, text), 0)
    tx.tool("Read", {"file_path": os.path.join(HOMED, "work", "acme-api", "CLAUDE.md")}, "# acme-api", dt=1)
    tx.save(order=name)
    wjson(os.path.join(od, name + "-session.json"), {"session_id": tx.sid, "config_dir": CLAUDE, "cwd": tx.cwd,
                                                     "started": int(now - 7)})
    b = json.load(open(os.path.join(od, "board.json")))
    b[name] = {"sender": OWNER, "where": "dashboard", "thread": "", "ask": text, "status": "active", "keys": [], "notes": [],
               "result": "", "started": iso(now - 9), "updated": iso(now - 3)}
    wjson(os.path.join(od, "board.json"), b)
    sd = os.path.join(BASE, "screens")
    wjson(os.path.join(sd, name + ".json"), ["● Read(CLAUDE.md)", "  ⎿  Read 3 lines", "",
                                             "{spin} Reading the project… ({secs}s · esc to interrupt)", "",
                                             SEP, "❯ ", SEP, "  ? for shortcuts"])
    tmux("new-session", "-d", "-s", name, "-x", "110", "-y", "36", "-c", HOMED,
         "python3 %s %s" % (os.path.join(sd, "pane.py"), os.path.join(sd, name + ".json")), check=False)
    print("started %s" % name)
    return 0

# ------------------------------------------------------------------------------------------------- commands
def free_port(want):
    for p in [want] + list(range(want + 1, want + 40)):
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise SystemExit("no free port near %d" % want)


def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return None


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (OSError, TypeError):
        return False


def copy_code():
    files = subprocess.run(["git", "-C", REPO, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                           capture_output=True, check=True).stdout.decode().split("\0")
    for f in filter(None, files):
        src = os.path.join(REPO, f)
        if not os.path.isfile(src) or f.startswith(("docs/screenshots/",)):
            continue
        dst = os.path.join(APP, f)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst, follow_symlinks=False)


def git_repo():
    """app/ as a git checkout of a local, fictional origin that is two commits ahead (Settings > About: updates)."""
    e = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Demo",
             GIT_AUTHOR_EMAIL="demo@example.com", GIT_COMMITTER_NAME="Demo", GIT_COMMITTER_EMAIL="demo@example.com")
    g = lambda d, *a: subprocess.run(["git", "-C", d] + list(a), env=e, capture_output=True, check=True)  # noqa: E731
    origin, up = os.path.join(BASE, "origin.git"), os.path.join(BASE, "upstream")
    write(os.path.join(APP, "core", "gchat.py"), FAKE_GCHAT)  # committed, so About shows no local change
    try:
        g(APP, "init", "-q", "-b", "main")
        g(APP, "add", "-A")
        g(APP, "commit", "-q", "-m", "AgentLord (demo copy)")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", origin], env=e, capture_output=True, check=True)
        g(APP, "remote", "add", "origin", origin)
        g(APP, "push", "-q", "origin", "main")
        g(APP, "branch", "-q", "--set-upstream-to=origin/main")
        subprocess.run(["git", "clone", "-q", origin, up], env=e, capture_output=True, check=True)
        for msg in ("feat: reply styles per connection", "fix: faster start for new chats"):
            with open(os.path.join(up, "CHANGELOG.md"), "a") as f:
                f.write("\n- %s (demo)\n" % msg)
            g(up, "commit", "-q", "-am", msg)
        g(up, "push", "-q", "origin", "main")
    except (OSError, subprocess.CalledProcessError):
        pass  # no git: About just says it cannot check


def write_bin():
    real = shutil.which("tmux") or "/usr/bin/tmux"
    write(os.path.join(BIN, "tmux"), STUB_TMUX % {"base": BASE, "real": real, "sock": SOCK}, 0o755)
    write(os.path.join(BIN, "systemctl"), STUB_SYSTEMCTL, 0o755)
    write(os.path.join(BIN, "journalctl"), STUB_JOURNAL, 0o755)
    write(os.path.join(BIN, "gh"), STUB_GH, 0o755)
    for n in ("ssh", "scp", "aws", "gcloud", "claude", "msteams", "aws-login"):
        write(os.path.join(BIN, n), STUB_FAIL % {"name": n}, 0o755)


def cmd_start(port):
    st = load_state()
    if st and alive(st.get("dash_pid")):
        print("demo already running: http://127.0.0.1:%d/" % st["port"])
        return 0
    if os.path.exists(BASE):
        cmd_stop(quiet=True)
    os.makedirs(BASE)
    write(MARKER, "agentlord demo dir; safe to delete\n")
    write_bin()
    copy_code()
    git_repo()
    write_config()
    write_home()
    _, sid, cwd = write_orders()
    write_logs()
    write_chat()
    start_panes()
    register_work_session(sid, cwd)
    port = free_port(port)
    e = dict(env(), DASH_PORT=str(port))
    beat = subprocess.Popen([sys.executable, os.path.realpath(__file__), "_beat"], env=dict(e, AGENTLORD_DEMO_DIR=BASE),
                            cwd=BASE, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.5)
    log = open(os.path.join(BASE, "dashboard.log"), "w")
    dash = subprocess.Popen(["/usr/bin/python3", os.path.join(APP, "dashboard", "laptop_server.py")], env=e, cwd=APP,
                            start_new_session=True, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    wjson(STATE, {"port": port, "dash_pid": dash.pid, "beat_pid": beat.pid, "base": BASE, "started": int(time.time())})
    wjson(POINTER, {"base": BASE, "port": port})
    for _ in range(40):
        time.sleep(0.25)
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                break
        except OSError:
            if dash.poll() is not None:
                print(open(os.path.join(BASE, "dashboard.log")).read()[-2000:])
                raise SystemExit("dashboard exited early")
    print("demo running: http://127.0.0.1:%d/   (send header X-Dash: 1 for /api calls)" % port)
    print("demo dir: %s   stop with: python3 scripts/demo.py stop" % BASE)
    return 0


def cmd_stop(quiet=False):
    st = load_state() or {}
    for k in ("dash_pid", "beat_pid"):
        pid = st.get(k)
        if pid and alive(pid):
            try:
                os.killpg(pid, signal.SIGTERM)
            except OSError:
                pass
            for _ in range(20):
                if not alive(pid):
                    break
                time.sleep(0.1)
            if alive(pid):
                try:
                    os.killpg(pid, signal.SIGKILL)
                except OSError:
                    pass
    if os.path.exists(os.path.join(BIN, "tmux")):
        tmux("kill-server", check=False)
    else:  # the private demo socket only (never the default server)
        subprocess.run([shutil.which("tmux") or "tmux", "-L", SOCK, "kill-server"], env=dict(env(), TMUX_TMPDIR=BASE),
                       capture_output=True)
    if os.path.isdir(BASE) and os.path.exists(MARKER) and os.path.basename(BASE).endswith("agentlord-demo"):
        shutil.rmtree(BASE, ignore_errors=True)
    elif os.path.isdir(BASE) and not quiet:
        print("not deleting %s: no demo marker inside" % BASE)
    try:
        if json.load(open(POINTER)).get("base") == BASE:
            os.remove(POINTER)
    except Exception:
        pass
    if not quiet:
        print("demo stopped")
    return 0


def cmd_status():
    st = load_state()
    if st and alive(st.get("dash_pid")):
        print("running: http://127.0.0.1:%d/  (dir %s)" % (st["port"], BASE))
        return 0
    print("not running")
    return 1


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "status"
    if cmd == "start":
        port = 8990
        if "--port" in argv:
            port = int(argv[argv.index("--port") + 1])
        return cmd_start(port)
    if cmd == "stop":
        return cmd_stop()
    if cmd == "status":
        return cmd_status()
    if cmd == "starting":
        return cmd_starting()
    if cmd == "_beat":
        beat_loop()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
