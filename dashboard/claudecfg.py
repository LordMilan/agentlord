"""Configure with Claude: one highlighted box on top of every Settings page (Claude-first: a page mainly shows what is
configured; the box hands the person's wish to a Claude worker, which asks what is unclear and makes the change).

PAGES: one entry per Settings page (key = the page's data-sub). Each entry:
  title     page name shown in the box
  group     the settings group it sits in (ORDER)
  lead      one line under the title
  examples  3-5 clickable example asks (fill the box). Made-up names only.
  files     the files that hold this setting (repo-relative; dashboard/tests/test_claudecfg.py checks they exist)
  apis      GET endpoints to read the current state (checked against laptop_server.py)
  actions   POST /api/action actions that change it (checked against laptop_server.py / pushsrv.py)
  units     systemd --user units to restart after a CODE change (checked against deploy/laptop/systemd)
  how       page-specific instructions (where to edit what, how to verify)
prompt(key) composes the instruction prompt: page part + COMMON (read, ask, change via actions, verify, restart, safety,
report). Placeholder {origin} = this dashboard's URL, filled in by the browser. The browser sends
'My request: "<text>"' + that prompt as a worker_request (the New-task flow), so the worker's chat opens at once.

Injected by ui.page(): CSS + JS (const CFG_PAGES = {key: {title, group, lead, examples, prompt}}); every settings page
has a <div class="cfg-slot" data-cfg="<key>"></div> at its top that cfgInit() fills with the box.
"""
import json

COMMON = """
## How to work (all settings pages)
- Repo: the AgentLord folder (the dashboard's own repo). You already run IN that folder: run commands exactly as
  written here (`python3 order-board.py list`, `python3 scripts/setup.py ...`, the curl lines), one per call, NEVER
  prefixed with `cd <dir> &&` and never chained with `;`: a compound command is not covered by the allow rules and
  stops on a permission prompt. Dashboard API on this computer: {origin}.
  Read: `curl -s -H "X-Dash: 1" {origin}/api/<endpoint>`.
  Change: `curl -s -X POST -H "X-Dash: 1" -H "Content-Type: application/json" {origin}/api/action -d '<json>'`.
- 1. Read the current state first (the GET endpoints above) and tell me in 2-3 lines what is set now.
- 2. If anything is unclear (who, which workspace, how strict), ask me with the AskUserQuestion tool (arrow-key
  options, a short description each). Defaults: the safest option; never widen access without my explicit OK.
- 3. Change it ONLY through the dashboard actions listed above when one fits: they write the right file (and mirror it
  to the second computer when one is set up). Edit files by hand only when no action covers it; back up every file
  first (`cp f f.bak-$(date +%Y%m%d)`), keep the change minimal, never touch unrelated settings, keep JSON valid
  (`python3 -m json.tool <file>`). `python3 scripts/setup.py --help` lists the setup helpers.
- 4. Verify: GET the endpoint again and show me before/after. After a code change run the tests
  (`for t in dashboard/tests/test_*.py core/tests/test_*.py; do python3 $t; done`) and `python3 -m py_compile <files>`.
- 5. Restart: dashboard actions apply at once, nothing to restart unless the response says so. After a CODE or
  hand-edited config change ask me before restarting; then restart only what is named above: with systemd units
  (deploy/laptop/systemd) `systemctl --user restart <unit>`, otherwise `scripts/agentlord.sh restart`.
- 6. Commit only if I agree (end the message with a Co-Authored-By line for Claude); never push unless I say so.
- Safety: never print or paste secret values (tokens, keys, config/env.secret, credential files): say "set" or
  "not set". Never post in Google Chat or Teams from here. Production changes need my explicit OK each time.
- 7. Finish with a short summary: what changed (file / action), where it applies, what I should check on this page,
  and anything left.
"""

PAGES = {
    # ---------------- Connections
    "conn": {
        "title": "Chat apps", "group": "Connections",
        "lead": "Google Chat, Teams, Telegram and the remote machine: login state, alias, how often each bot checks.",
        "examples": ["Connect to my AWS WorkSpace over SSM", "Connect to my VPS over SSH", "Use Tailscale to reach my home PC",
                     "Run Teams workers on this computer instead", "Check why the remote machine is unreachable"],
        "files": ["core/conns.py", "core/needed.py", "core/remote.py", "dashboard/groups.py", "scripts/gchat-reauth.py",
                  "config/connections.example.json"],
        "apis": ["/api/groups"], "actions": ["conn_set", "needed_set", "remote_test", "remote_set"],
        "units": ["bot-chat-orders", "bot-teams-requests", "bot-telegram", "bot-dashboard"],
        "how": "Connections are listed in /api/groups -> connections (id gchat|teams|telegram, alias, poll_s, login "
               "state, not_needed). Alias / check interval: {\"action\":\"conn_set\",\"id\":\"gchat\",\"alias\":\"TEAM\","
               "\"poll_s\":30} (or \"reset\":true); saved in config/local/connections.json. A connector you do not use: "
               "{\"action\":\"needed_set\",\"id\":\"teams\",\"needed\":false} (its bots stop and it is "
               "never shown as a problem; needed:true enables it again; see core/needed.py). A revoked Google Chat login "
               "is renewed with `python3 scripts/gchat-reauth.py` (I must open the URL and press Allow; tell me when). "
               "The remote machine where Teams workers can run: /api/groups -> remote; test first with "
               "{\"action\":\"remote_test\", ...same keys}, then {\"action\":\"remote_set\", ...}. Only a key PATH is "
               "stored, never a key.",
    },
    "replies": {
        "title": "People & spaces", "group": "Connections",
        "lead": "Who the bots watch and answer, and with which replies.",
        "examples": ["Stop answering Sam's DMs but keep watching them", "Answer @mentions from anyone in watched spaces",
                     "Add Jordan Lee from Teams as read-only", "Who can reach prod?"],
        "files": ["core/people.py", "core/teams_id.py", "core/perms.py", "config/people.example.json",
                  "config/workspaces.example.json"],
        "apis": ["/api/groups", "/api/perms"], "actions": ["reply_set", "teams_person_add", "perm_set"],
        "units": ["bot-chat-orders", "bot-teams-requests"],
        "how": "Google Chat people and spaces live in config/people.json (copy config/people.example.json); who the bot "
               "answers is the reply switches: {\"action\":\"reply_set\",\"kind\":\"dm|group|space|others\",\"who\":"
               "\"<name or space id>\",\"on\":false}. Teams people are an allowlist per workspace in config/workspaces.json: "
               "add one by name or email with {\"action\":\"teams_person_add\",\"query\":\"Jordan Lee\",\"level\":"
               "\"read-only|changes|full\"} (or `python3 scripts/setup.py teams-person`). Who can do what: /api/perms (per "
               "workspace, per person: nonprod, nonprod_release, prod_read, prod_write, prod_release); answer access "
               "questions from it and /api/groups -> groups[].access, read only. Editing config/people.json by hand needs "
               "a restart of bot-chat-orders after my OK.",
    },
    # ---------------- Workers
    "workdirs": {
        "title": "Projects", "group": "Workers",
        "lead": "Which project folder (and Claude config folder) each worker starts in.",
        "examples": ["Sam's asks should start in ~/code/billing-svc", "Everything else starts in ~/code/acme-api",
                     "Asks that mention invoices go to ~/code/billing-svc", "Which folder would a Teams ask start in?"],
        "files": ["core/workdirs.py", "config/workdirs.example.json", "scripts/setup.py"],
        "apis": ["/api/workdirs"], "actions": ["workdir_remove"],
        "units": [],
        "how": "A worker is a Claude Code session. Started in my real project folder with the Claude config folder I "
               "normally use, it gets that project's CLAUDE.md, its memory and its earlier sessions. The map is "
               "config/workdirs.json (gitignored, this computer only), read by core/workdirs.py: a \"default\" "
               "{cwd, config_dir} and \"routes\", each with person, workspace (work = Google Chat, client = Teams, me = my "
               "own tasks), space, keywords, plus cwd, optional config_dir and label. Matching order: person, space, "
               "keyword, workspace, then the default. Only NEW workers use it. Steps: list candidates with "
               "`python3 scripts/setup.py projects` and `python3 scripts/setup.py claude-dirs --folder <path>` and ask me "
               "with AskUserQuestion when a folder is unclear (never pick the AgentLord folder itself unless I name it); "
               "change it with `python3 scripts/setup.py workdir default <path> [--config-dir <dir>]`, "
               "`python3 scripts/setup.py workdir add <path> --person <key> | --group work|client|me | --space <id> | "
               "--keyword <word> [--label <name>]` or `python3 scripts/setup.py workdir remove <n>`; show the result "
               "with `python3 scripts/setup.py workdir show` and check a sample with "
               "`python3 core/workdirs.py \"<person>\" <work|client|me> \"<space>\" \"<sample text>\"`. Warn me if a chosen "
               "config folder is not logged in.",
    },
    "safety": {
        "title": "Safety", "group": "Workers",
        "lead": "How workers run: permission mode, sandbox folders, hard limits.",
        "examples": ["Teammates' workers should only see ~/work", "Block terraform destroy for everyone",
                     "Make teammates read-only on prod", "Show me what a teammate's worker can see on disk"],
        "files": ["core/safety.py", "core/guard.py", "core/perms.py"],
        "apis": ["/api/safety", "/api/perms"], "actions": ["safety_set", "safety_test", "safety_gate", "perm_set"],
        "units": ["bot-chat-orders"],
        "how": "Profiles owner / teammate / remote: permission bypass|acceptEdits|default|plan, sandbox on/off, folders "
               "rw/ro/hidden, limits [{pattern, reason, kind command|path}], gate_minutes. Save the FULL profile: "
               "{\"action\":\"safety_set\",\"profile\":\"teammate\",\"data\":{...}}; then {\"action\":\"safety_test\","
               "\"profile\":\"teammate\"} and check each new limit regex against 2 commands that must be blocked and 2 that "
               "must pass. Prod rights of teammates are the permission switches in /api/perms: {\"action\":\"perm_set\","
               "\"org\":\"work\",\"kind\":\"person|group|member|reset\",\"id\":...,\"perm\":\"prod_write\",\"on\":false}. "
               "Applies to workers started after the save. Warn me about anything risky (a key file in a read-write "
               "folder, secrets in the environment).",
    },
    "groups": {
        "title": "Groups & access", "group": "Workers",
        "lead": "Who is in which workspace, what their workers may do and can reach.",
        "examples": ["Who can change prod?", "Give Priya prod read-only in WORK",
                     "Let CLIENT workers only answer questions, never change anything", "Explain what a WORK worker can reach"],
        "files": ["config/workspaces.example.json", "config/rules", "core/perms.py", "dashboard/groups.py"],
        "apis": ["/api/groups", "/api/perms"], "actions": ["perm_set"],
        "units": ["bot-chat-orders", "bot-teams-requests"],
        "how": "Workspaces (= groups): /api/groups -> groups (work = Google Chat, client = Teams, me = you; members, "
               "spaces, triggers, access). Their config is config/workspaces.json (copy of config/workspaces.example.json: "
               "cwd, executor local|remote, rules_file, envs, people, permissions) and the rules text "
               "config/rules/<id>.md. Permission switches per workspace: /api/perms; change with {\"action\":\"perm_set\","
               "\"org\":\"work|client\",\"kind\":\"person|group|member|reset\",\"id\":...,\"perm\":\"nonprod|nonprod_release|"
               "prod_read|prod_write|prod_release\",\"on\":true}. Rules text or workspaces.json edits: show me the diff "
               "first, restart bot-chat-orders / bot-teams-requests after my OK. Never widen access without my explicit OK.",
    },
    "sched": {
        "title": "Scheduled", "group": "Workers",
        "lead": "Tasks that start a worker at a set time.",
        "examples": ["Every weekday at 09:30 summarise open PRs for me", "Pause the nightly check over the weekend",
                     "Run the backup check now", "Move the daily report to 08:00"],
        "files": ["core/schedules.py", "config/schedules.example.json"],
        "apis": ["/api/schedules"], "actions": ["schedule_set", "schedule_run"],
        "units": ["bot-scheduler"],
        "how": "Schedules live in config/schedules.json (copy of config/schedules.example.json: id, title, time HH:MM "
               "in my timezone, days mon..sun, enabled, text = the worker prompt, same_chat). Pause/resume: "
               "{\"action\":\"schedule_set\",\"id\":...,\"on\":false}; run now: {\"action\":\"schedule_run\",\"id\":...}. "
               "New or edited schedules: edit config/schedules.json (backup first, keep it valid JSON), show me the new "
               "entry, then restart bot-scheduler after my OK. The worker prompt must say what is read-only and what "
               "needs my OK.",
    },
    "know": {
        "title": "Knowledge", "group": "Workers",
        "lead": "Lessons the workers learned from real work.",
        "examples": ["Show lessons waiting for my approval", "Add a lesson: always tag Maya and Chris on PR review asks",
                     "Merge duplicate lessons", "What did the workers learn this week?"],
        "files": ["core/lessons.py"],
        "apis": ["/api/lessons"], "actions": ["lesson"],
        "units": [],
        "how": "Read /api/lessons. Add: {\"action\":\"lesson\",\"op\":\"add\",\"text\":...,\"scope\":...,\"why\":...}; "
               "edit / approve / retire: {\"action\":\"lesson\",\"op\":\"set\",\"id\":...,\"text\":...,\"status\":"
               "\"active|proposed|retired\"}. One rule per lesson, short. Lessons about permissions, prod writes, "
               "approvals or secrets stay proposed until I approve them. Nothing to restart.",
    },
    # ---------------- System
    "stats": {
        "title": "Stats", "group": "System",
        "lead": "How many asks the bots handled alone, and how many needed you.",
        "examples": ["Which asks needed me most this week, and how can the bots handle them alone?",
                     "Why did the last ask count as needing me?", "Write a lesson for each repeated reason I was needed",
                     "Compare this week with last week"],
        "files": ["dashboard/stats.py", "dashboard/tests/test_stats.py"],
        "apis": ["/api/stats", "/api/lessons"], "actions": ["lesson"],
        "units": ["bot-dashboard"],
        "how": "Read /api/stats (windows today / 7d / 30d, days, orders[] with cls alone|needed|stopped|open and reasons). "
               "The rules are in dashboard/stats.py (classify / reasons). Explain a single order from its reasons, its "
               "board notes and its transcript (orders/<ORDER>-session.json). To reduce how often I am needed, propose "
               "concrete changes (a lesson via the lesson action, a permission switch, a rule) and ask me before "
               "applying any of them. Changing the counting rules = code change in dashboard/stats.py + "
               "dashboard/tests/test_stats.py, then restart bot-dashboard after my OK.",
    },
    "bots": {
        "title": "Bots & services", "group": "System",
        "lead": "Every bot, whether it is up, and the ones you marked Not needed.",
        "examples": ["Why is a bot down? Fix it", "Restart Teams Requests", "Which bots use the most memory?",
                     "Mark the alarm bot as Not needed"],
        "files": ["dashboard/laptop_server.py", "deploy/laptop/systemd", "scripts/agentlord.sh", "core/needed.py"],
        "apis": ["/api/status", "/api/logs"], "actions": ["start", "stop", "restart", "needed_set"],
        "units": [],
        "how": "Units and their state: /api/status -> units (name, active, uptime, restarts, mem, not_needed). Logs: "
               "/api/logs?name=<unit>. Start/stop/restart: {\"action\":\"restart\",\"name\":\"bot-chat-orders\"} (ask me "
               "before stop). Find the cause in the log before restarting; a unit that keeps failing needs a fix, not a "
               "restart loop. Never restart bot-tmux (it holds every Claude session). A bot that is not needed: "
               "{\"action\":\"needed_set\",\"id\":\"<bot>\",\"needed\":false} (ids in core/needed.py). Without systemd: "
               "`scripts/agentlord.sh status|restart`.",
    },
    "lease": {
        "title": "Active computer", "group": "System",
        "lead": "With a second computer: which one runs the bots, failover and the order sync.",
        "examples": ["Make this computer the active one", "Stop taking over automatically on weekdays",
                     "Is the other computer in sync? Check the order sync"],
        "files": ["core/bot_host.py", "core/order_sync.py", "config/bot-host.example.json"],
        "apis": ["/api/status"], "actions": ["take", "release", "auto_take"],
        "units": ["bot-host"],
        "how": "Lease + sync state: /api/status -> lease, sync. Switch: {\"action\":\"take\"} (this computer active) / "
               "{\"action\":\"release\"} (hand over); weekday auto-take: {\"action\":\"auto_take\",\"on\":false}. A "
               "handover never kills workers. Sync numbers: `python3 core/bot_host.py status`. With one computer only "
               "there is nothing to switch: say so.",
    },
    "logs": {
        "title": "Logs", "group": "System",
        "lead": "Recent log lines of every bot.",
        "examples": ["Summarise today's errors in all bot logs", "Why did a message get skipped this morning?",
                     "Find failed pushes in push.log"],
        "files": ["dashboard/laptop_server.py"],
        "apis": ["/api/logs", "/api/status"], "actions": [],
        "units": [],
        "how": "Logs are the *.log files at the repo root (one per bot; run/<name>.out when started by "
               "scripts/agentlord.sh) and dashboard/laptop-history.log (my dashboard actions). /api/logs?name=<unit> gives "
               "the last 100 lines. Read only: summarise with timestamps in my timezone, group repeats, and say which page "
               "or unit to fix. Change nothing unless I ask.",
    },
    # ---------------- You
    "keys": {
        "title": "Look & keys", "group": "You",
        "lead": "Theme and keyboard shortcuts (stored per browser).",
        "examples": ["Make Dimmed the default theme", "Use Alt+1-6 to switch multiview panes",
                     "Make Home calmer: less animation"],
        "files": ["dashboard/themes.py", "dashboard/ui2.py", "dashboard/home.py", "dashboard/multiview.py"],
        "apis": [], "actions": [],
        "units": ["bot-dashboard"],
        "how": "Theme and keys are saved in each browser's localStorage: you cannot change one browser from here, so tell "
               "me the one click on this page. Defaults for every browser are code in dashboard/themes.py (themes) and "
               "dashboard/multiview.py (keys); Home animation in dashboard/home.py. Code change: show me a screenshot of "
               "the result on a demo copy (`python3 scripts/demo.py start --port 8992`, header X-Dash: 1), then restart "
               "bot-dashboard after my OK.",
    },
    "notif": {
        "title": "Notifications", "group": "You",
        "lead": "Push notifications when something needs you.",
        "examples": ["Don't push between 22:00 and 07:00", "Send me a test notification",
                     "Only push when a teammate waits, not for my own tasks"],
        "files": ["core/push.py", "dashboard/pushsrv.py"],
        "apis": ["/api/push"], "actions": ["push_test"],
        "units": ["bot-dashboard"],
        "how": "State: /api/push (devices subscribed, which computer sends). Test: {\"action\":\"push_test\"}. Quiet "
               "hours, red-radar pushes and the batch window: core/push.py reads an optional push.json in config/ and in "
               "config/local/ (create the local one if missing, valid JSON); the sender reads it on its next cycle. "
               "Filtering which asks push = code in core/push.py + core/tests/test_push.py, restart bot-dashboard after "
               "my OK. Subscriptions are per browser: I press Allow on this page myself.",
    },
    # ---------------- About
    "about": {
        "title": "About", "group": "About",
        "lead": "Dashboard title, app name, updates and this AgentLord install.",
        "examples": ["Rename the dashboard to 'Ops Center'", "Change the app name on my phone to 'Ops'",
                     "Is there an update? Install it", "Is my install complete? Check it"],
        "files": ["dashboard/brand.py", "config/brand.example.json", "scripts/setup.py", "core/updates.py"],
        "apis": ["/api/update"], "actions": ["brand_set"],
        "units": [],
        "how": "Title: {\"action\":\"brand_set\",\"title\":...,\"sub\":...,\"short\":...} (the page picks it up on "
               "reload). Updates: GET /api/update?check=1 says whether a newer version exists (core/updates.py); to install "
               "it, show me what changed (`git log --oneline HEAD..@{u}`), then ask before pulling and restarting. Install "
               "check: `python3 scripts/setup.py check` and explain what is missing, one step at a time.",
    },
}

ORDER = [("Connections", ["conn", "replies"]),
         ("Workers", ["workdirs", "safety", "groups", "sched", "know"]),
         ("System", ["stats", "bots", "lease", "logs"]),
         ("You", ["keys", "notif"]),
         ("About", ["about"])]


def prompt(key):
    p = PAGES[key]
    lines = ["You are configuring my AgentLord dashboard from Settings > %s > %s (%s)." % (p["group"], p["title"], p["lead"].rstrip("."))]
    lines.append("")
    lines.append("## This page")
    lines.append(p["how"])
    if p["files"]:
        lines.append("- Files: " + ", ".join(p["files"]) + " (paths relative to the AgentLord folder).")
    if p["apis"]:
        lines.append("- Read: " + ", ".join("GET " + a for a in p["apis"]) + ".")
    if p["actions"]:
        lines.append("- Change (POST /api/action): " + ", ".join(p["actions"]) + ".")
    if p["units"]:
        lines.append("- Units to restart after a code change: " + ", ".join(p["units"]) + ".")
    return "\n".join(lines) + "\n" + COMMON


def payload():
    return {k: {"title": v["title"], "group": v["group"], "lead": v["lead"], "examples": v["examples"], "prompt": prompt(k)}
            for k, v in PAGES.items()}


CSS = r"""
/* ===== Configure with Claude: the highlighted box on top of every settings page ===== */
.cfg-slot{margin:0 0 16px}
.cfg-ask{margin:0!important;padding:14px 16px;border-radius:var(--r-lg,14px)}
.cfg-ask .ac-h{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px}
.cfg-ask .ac-h b{flex:1;min-width:160px;font-size:15px;color:var(--accent)}
.cfg-ask .ac-ic{display:inline-flex;width:22px;height:22px;color:var(--accent)}.cfg-ask .ac-ic svg{width:100%;height:100%}
.cfg-ask .ac-pg{font:600 11px/1 var(--mono,monospace);letter-spacing:.06em;text-transform:uppercase;color:var(--faint);padding:4px 8px;border:1px solid var(--border);border-radius:99px}
.cfg-ask>p{margin:2px 0 8px;font-size:13px;color:var(--muted)}
.cfg-ask textarea{width:100%;box-sizing:border-box;min-height:64px;font:inherit;font-size:14px;padding:8px 10px;border-radius:8px;border:1px solid var(--border);background:var(--surface);color:var(--text);resize:vertical}
.cfg-ask .ac-ex-l{font-size:11.5px;color:var(--faint);margin:10px 0 4px;letter-spacing:.04em}
.cfg-ask .ac-ex{display:flex;flex-wrap:wrap;gap:6px}
.cfg-ask .ac-ex button{font-size:12.5px;padding:5px 11px;border-radius:99px;border:1px dashed color-mix(in srgb,var(--accent) 45%,var(--border));
  background:color-mix(in srgb,var(--accent) 5%,transparent);color:var(--text);cursor:pointer;text-align:left;line-height:1.3}
.cfg-ask .ac-ex button:hover,.cfg-ask .ac-ex button:focus-visible{border-style:solid;border-color:var(--accent);color:var(--accent)}
.cfg-ask .ac-f{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:10px}
.cfg-ask .ac-f .sp{flex:1}
.cfg-ask details.ac-how{margin-top:8px;font-size:12px;color:var(--faint)}
.cfg-ask details.ac-how>summary{cursor:pointer;list-style:none}
.cfg-ask details.ac-how>summary::before{content:"\25B8  "}.cfg-ask details.ac-how[open]>summary::before{content:"\25BE  "}
.cfg-ask details.ac-how pre{white-space:pre-wrap;font:11.5px/1.45 var(--mono,monospace);max-height:260px;overflow:auto;background:var(--surface-2,transparent);
  border:1px solid var(--border);border-radius:8px;padding:8px 10px;margin:6px 0 0;color:var(--muted)}
.cfg-ban{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center;padding:9px 12px;margin:0 0 12px;border-radius:10px;border:1px solid var(--border);background:var(--surface-2,var(--surface));font-size:13px}
.cfg-ban.run{border-color:#2f81f7}.cfg-ban.done{border-color:#3fb950}
.cfg-ban .cb-r{flex-basis:100%;color:var(--muted);font-size:12px;white-space:pre-wrap;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.cfg-ban .sdot{width:9px;height:9px;border-radius:50%;background:#3fb950;flex:none}.cfg-ban.run .sdot{background:#2f81f7}
.cfg-flash{animation:cfgFlash 2.4s ease-out}@keyframes cfgFlash{0%{background:rgba(63,185,80,.28)}100%{background:transparent}}
@media (max-width:759px){  /* 2026-12-10 phones: full width box, one scrolling row of chips, 44 px tap targets, nothing sideways */
  .cfg-slot{margin:0 0 12px;max-width:100%;overflow:hidden}
  .cfg-ask{padding:12px;border-radius:12px}
  .cfg-ask .ac-h b{min-width:0;font-size:14.5px}
  .cfg-ask>p{font-size:12.5px}
  .cfg-ask textarea{font-size:16px;min-height:72px}
  .cfg-ask .ac-ex{flex-wrap:nowrap;overflow-x:auto;overscroll-behavior-x:contain;scroll-snap-type:x proximity;-webkit-overflow-scrolling:touch;
    margin:0 -12px;padding:2px 12px 6px;scrollbar-width:none}
  .cfg-ask .ac-ex::-webkit-scrollbar{display:none}
  .cfg-ask .ac-ex button{flex:0 0 auto;max-width:78vw;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-height:40px;scroll-snap-align:start}
  .cfg-ask .ac-f{position:sticky;bottom:0;background:inherit;padding-top:6px}
  .cfg-ask .ac-f .btn{min-height:44px}.cfg-ask .ac-f .btn.primary{width:100%}
  .cfg-ask details.ac-how>summary{min-height:40px;display:flex;align-items:center}
  .cfg-ask details.ac-how pre{max-width:100%;overflow-x:hidden}
  .subp .desc{font-size:13px;line-height:1.45}
}
"""

JS = r"""
/* Configure with Claude: one highlighted box per settings page (dashboard/claudecfg.py PAGES) */
const CFG_SPARK='<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2l1.9 5.6L19.5 9.5l-5.6 1.9L12 17l-1.9-5.6L4.5 9.5l5.6-1.9z"/><path d="M19 14l.9 2.6 2.6.9-2.6.9L19 21l-.9-2.6-2.6-.9 2.6-.9z" opacity=".8"/></svg>';
function cfgPrompt(k){const p=CFG_PAGES[k];return p?p.prompt.split('{origin}').join(location.origin):'';}
function cfgBox(k){const p=CFG_PAGES[k]; if(!p)return '';
  return '<div class="panel ask-claude cfg-ask" data-cfgk="'+k+'"><div class="ac-h"><span class="ac-ic">'+CFG_SPARK+'</span><b>Configure with Claude</b><span class="ac-pg">'+esc(p.group)+' · '+esc(p.title)+'</span></div>'+
    '<p>Say what you want in plain words. Claude asks if unsure, makes the change and tells you what changed.</p>'+
    '<textarea class="cfg-in" id="cfgIn-'+k+'" maxlength="3000" rows="2" placeholder="e.g. '+esc(p.examples[0]||'')+'" aria-label="What should Claude change on '+esc(p.title)+'"></textarea>'+
    '<div class="ac-ex-l">Try:</div><div class="ac-ex">'+p.examples.map(x=>'<button type="button" data-cfgex="'+esc(x)+'">'+esc(x)+'</button>').join('')+'</div>'+
    '<div class="ac-f"><button class="btn primary" data-cfggo="'+k+'">Start with Claude</button><span class="small">opens as a chat · Ctrl+Enter</span><span class="sp"></span></div>'+
    '<details class="ac-how"><summary>What Claude is told for this page</summary><pre>'+esc(cfgPrompt(k))+'</pre></details></div>';}
function cfgInit(){document.querySelectorAll('.cfg-slot[data-cfg]').forEach(s=>{if(!s.firstChild)s.innerHTML='<div class="cfg-banslot" id="cfgBan-'+s.dataset.cfg+'"></div>'+cfgBox(s.dataset.cfg);});cfgBanner();}
/* a config chat started from a settings page shows its state at the top of THAT page: running = "Claude is changing
   this now (ORDER-x · working) · Open chat"; finished = "Claude changed this at HH:MM · View chat · what changed: <its
   last reply>", then the page data reloads and the page's panels flash once. Order -> page is kept in localStorage
   (cfgRun:<page>) when Start is pressed; kept 24 h or until closed (x). */
function cfgRunGet(k){try{const r=JSON.parse(localStorage.getItem('cfgRun:'+k)||'null');return r&&Date.now()-r.t<86400000?r:null;}catch(e){return null;}}
function cfgRunSet(k,r){try{r?localStorage.setItem('cfgRun:'+k,JSON.stringify(r)):localStorage.removeItem('cfgRun:'+k);}catch(e){}}
function cfgHM(t){const d=new Date(t);return String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0');}
function cfgReload(k){
  if(typeof refresh==='function')refresh();
  if(['conn','groups','replies'].includes(k)&&typeof loadGroups==='function')loadGroups(true);
  if((k==='replies'||k==='groups')&&typeof axLoad==='function')axLoad(true);
  if(k==='stats'&&typeof statsLoad==='function')statsLoad(true);
  if(k==='notif'&&typeof pushRender==='function')pushRender();
  if(k==='sched'&&typeof schedLoad==='function')schedLoad();
  if(k==='know'&&typeof knowLoad==='function')knowLoad();
  if(k==='safety'&&typeof safetyLoad==='function')safetyLoad();
  if(k==='workdirs'&&typeof workdirsLoad==='function')workdirsLoad();
  setTimeout(()=>document.querySelectorAll('.subp[data-sub="'+k+'"] .panel:not(.cfg-ask)').forEach(p=>{p.classList.remove('cfg-flash');void p.offsetWidth;p.classList.add('cfg-flash');}),1500);}
let CFG_POLL=0;
function cfgBanner(){
  let live=false;
  document.querySelectorAll('.cfg-banslot').forEach(el=>{
    const k=el.id.slice(7), r=cfgRunGet(k); if(!r){el.innerHTML='';return;}
    const W=(typeof lastAct!=='undefined'&&lastAct&&lastAct.workers)||[], w=W.find(x=>x.name===r.name&&(!r.host||!x.host||x.host===r.host));
    const st=w?w.status:'starting', age=Date.now()-r.t;
    if(st==='working'||st==='needs you')r.seen=1;
    const done=!!w&&(st==='done'||st==='ended'||(st==='idle'&&(r.seen||age>180000)));
    const open='<button class="btn sm ghost" data-cfgopen="'+esc(r.name)+'" data-host="'+esc(r.host||'')+'">'+(done?'View chat':'Open chat')+'</button>';
    const x='<button class="btn sm ghost" data-cfgx="'+k+'" title="Hide" aria-label="Hide">×</button>';
    if(!done){live=true;
      el.innerHTML='<div class="cfg-ban run" role="status"><span class="sdot"></span><span>Claude is changing this now (<b>'+esc(r.name)+'</b> · '+esc(st==='needs you'?'waiting for you':st)+')</span>'+open+x+'</div>';
    }else{
      if(!r.done){r.done=Date.now();cfgReload(k);}
      cfgRunSet(k,r);
      const rep=((w.reply&&w.reply.text)||'').trim();
      el.innerHTML='<div class="cfg-ban done" role="status"><span class="sdot"></span><span>Claude changed this at <b>'+cfgHM(r.done)+'</b></span>'+open+x+
        (rep?'<div class="cb-r">what changed: '+esc(rep)+'</div>':'')+'</div>';}
    if(!r.done)cfgRunSet(k,r);});
  clearInterval(CFG_POLL); CFG_POLL=0;
  if(live)CFG_POLL=setInterval(()=>{if(document.visibilityState==='visible'&&typeof loadActivity==='function')Promise.resolve(loadActivity()).then(cfgBanner);},10000);}
setInterval(()=>{if(typeof sec!=='undefined'&&sec==='settings')cfgBanner();},5000);
function cfgExtra(k){ /* live context the page already has */
  let x='';
  if(k==='groups'&&typeof grpSel!=='undefined'&&grpSel)x+='\n\n(I was looking at the group "'+grpSel+'" when I asked.)';
  return x;}
async function cfgStart(k,btn){
  const ta=$('cfgIn-'+k), t=(ta&&ta.value||'').trim(), p=CFG_PAGES[k];
  if(!t){toast('Type what you want first, or pick an example');ta&&ta.focus();return;}
  const text=('My request: "'+t+'"\n\n'+cfgPrompt(k)+cfgExtra(k)).slice(0,8000);
  const old=btn.textContent; btn.disabled=true; btn.textContent='Starting…';
  try{const j=await post({action:'worker_request',label:(p.title+': '+t).slice(0,60),text,cwd:'app'});
    if(j.ok&&j.name){toast('Started');ta.value='';cfgRunSet(k,{name:j.name,host:j.host||'',t:Date.now(),ask:t});chatOpen(j.name,j.host||'',{starting:true,back:{settings:k}});}else toast(j.msg||'Could not start');}
  catch(e){toast(''+e);}
  btn.disabled=false; btn.textContent=old;}
document.addEventListener('click',e=>{
  const ex=e.target.closest('[data-cfgex]'); if(ex){const box=ex.closest('.cfg-ask'),ta=box&&box.querySelector('textarea');if(ta){ta.value=ex.dataset.cfgex;ta.focus();ta.setSelectionRange(ta.value.length,ta.value.length);}return;}
  const go=e.target.closest('[data-cfggo]'); if(go){e.preventDefault();cfgStart(go.dataset.cfggo,go);return;}
  const op=e.target.closest('[data-cfgopen]'); if(op){e.preventDefault();chatOpen(op.dataset.cfgopen,op.dataset.host||'');return;}
  const cx=e.target.closest('[data-cfgx]'); if(cx){e.preventDefault();cfgRunSet(cx.dataset.cfgx,null);cfgBanner();}});
document.addEventListener('keydown',e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&e.target.classList&&e.target.classList.contains('cfg-in')){
  e.preventDefault();const b=e.target.closest('.cfg-ask').querySelector('[data-cfggo]');if(b)b.click();}});
cfgInit();
"""


def assets():
    """(css, js) for ui.page(); the JS starts with const CFG_PAGES."""
    return CSS, "const CFG_PAGES=" + json.dumps(payload()) + ";\n" + JS
