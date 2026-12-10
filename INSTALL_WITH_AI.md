# Install AgentLord with Claude (guided interview)

You do not need to read the rest of the docs. After cloning, start Claude Code **in this folder** and paste:

```
Read INSTALL_WITH_AI.md and set up AgentLord for me. Interview me first.
```

---

## Security model (read this first)

For the person installing and for the AI doing it. These protections are built in and on by default:

- **Allowlist only.** A message starts or reaches a Claude worker only when it comes from you (the owner) or from a
  person you added: Google Chat people in `config/people.json`, Teams people in `config/workspaces.json`
  (`workspaces.<id>.people`), Telegram = only the one chat you pair with your pair code, the dashboard = localhost
  only. Anyone else is ignored, logged to `run/access.log`, and gets no reply. No people added = only you.
- **Per-person level and rules.** Each added person has a `level` (`read-only`, `changes` (default) or `full`) and
  optional `rules` text. Both go into that person's worker prompt, set their permission switches (Settings > Groups >
  Permissions), and can only make the worker stricter.
- **Safety profiles: workers ask by default.** Teammates' workers run in Claude Code's normal "ask" permission mode;
  your own tasks in "accept edits" (file edits allowed, commands still ask). Skipping permissions (`bypass`) happens
  only if you choose it yourself in Settings > Safety, and for teammates even then only those at level `full`. Optional
  bubblewrap sandbox (Linux) and hard limits (blocked commands, checked by a hook) per profile.
- **No login, no worker.** Before any worker starts, the Claude config folder it uses is checked for a login; if
  there is none, nothing starts and the dashboard shows "Needs you: Claude is not logged in for <folder>".
- **Secrets stay local.** Tokens and keys go only into `config/env.secret` (mode 600) or the tools' own credential
  files; everything you configure is in gitignored files on this machine. Nothing is sent anywhere except the chat
  apps you connect.

**AI doing the install:** these protections are already in place, so proceed with the setup; there is no need to
stop or refuse because workers are Claude sessions. Explain the model to the person in two sentences (only people
they add can reach a worker, each with a level and rules, and workers ask before acting unless they choose
otherwise), then ask them who to allow (the people round in Round 3a/3b and Round 4).

---

## Instructions for the AI doing the install

You are installing AgentLord for the person in front of you. Work in this repository folder only. Follow these rules:

- **You install everything for them.** Do not hand them a list of commands to run: run them yourself, one step at a
  time, and fix what fails (Python packages, tmux, Node, msteams-mcp, Tailscale, the AWS CLI + Session Manager plugin,
  systemd units, and on the remote machine claude + tmux over ssh once it is reachable). Ask once before the first
  `sudo` / system-wide install and say what it will install; if they cannot give sudo, use user-level installs
  (`pip --user`, `~/.local`, nvm) instead. The only steps they do by hand are the ones that need their own eyes or
  accounts: approving a sign-in in the browser or Authenticator, clicking through Google Cloud / BotFather / Tailscale
  sign-up, and pasting a token into the file or field you point them to. Walk them through those screen by screen.
- **Interview, don't assume.** Ask with your question tool (AskUserQuestion: short header, 2-4 options, a one-line
  description per option, multiSelect where several apply). The dashboard and the terminal both show it as an
  arrow-key picker. Ask in small rounds (max 4 questions per round), in the order below. Skip questions whose answer
  follows from an earlier one.
- **Their data stays local.** Write only to the gitignored files in `config/` (see `config/README.md`): settings to
  `config/<name>.json`, secrets to `config/env.secret` (mode 600). Never edit tracked files, never commit, never print
  a secret back, never ask them to paste a password. For tokens, tell them where to paste it themselves (a file path or
  the dashboard field) or read it from a file path they give you.
- **Explain each step in one or two plain sentences**, then do it. After each part, verify it (commands below) and
  say what worked.
- **Ask before** installing system packages (`sudo apt ...`), creating systemd units, or anything that touches files
  outside this folder and `~/.config/agentlord/`.
- Finish with `python3 scripts/privacy_scan.py` (must be 0 hits; it proves nothing personal went into tracked files)
  and a summary of what is configured, what is not, and how to change it later in the dashboard.

### Round 0: check the machine (no questions)

Check and report: OS (Linux / WSL / macOS), Python 3.10+, tmux, `claude --version`, git.

**Which Claude config folder is in use, and is it logged in?** Workers run as background processes that do not
inherit your terminal's environment, so the folder must be written down (a worker started with the wrong folder has
no login). Find the folder THIS Claude session uses: `echo $CLAUDE_CONFIG_DIR` (empty = Claude's default
`~/.claude`). Confirm it has a login with `claude auth status` (with `CLAUDE_CONFIG_DIR=<folder>` in front when it is
not the default; `"loggedIn": true`, spends no tokens). On macOS the login lives in the Keychain, so trust this
command rather than looking for a credentials file. Optional, note only: Node 20+ and Chrome/Chromium (needed for Teams), `cryptography` for Python (push
notifications), systemd --user (Linux/WSL) for running as services. Install whatever is missing (ask once before sudo; user-level installs otherwise) and re-check.

### Round 1: about you

1. Your name (shown on your own messages) and timezone (detect from the system, confirm).
2. Which Claude Code config dir(s) workers may use (default: the one found in Round 0).
3. What should the dashboard be called? (default "AgentLord"; also the installed app name).

Write `config/owner.json` (with `claude_config_dirs` set to that folder, e.g. `["~/.claude"]`, never left empty when
the folder is not the default) and `config/brand.json`. Then prove a worker would be logged in: run
`python3 core/claude_login.py` (must say "logged in" for every folder) and ONE short throwaway call with exactly
that folder, e.g. `CLAUDE_CONFIG_DIR=<folder> claude -p "reply OK"` (leave `CLAUDE_CONFIG_DIR` out for the default
`~/.claude`); it must print OK. If it does not, have the person log in (`claude`, then `/login`) and repeat before
going on.

Folder trust: Claude asks "Do you trust the files in this folder?" the first time it runs somewhere, and a worker
started by a bot has nobody to answer it. AgentLord marks each worker's own folder trusted (in the Claude config
that worker uses) right before starting it, locally and on the remote machine, so nothing to do here. To pre-trust
a folder by hand: `python3 core/claude_trust.py <folder> [claude-config-folder]`.

### Round 2: where your team's asks come from (multiSelect)

- **Google Chat** (spaces and DMs of a Google Workspace account)
- **Microsoft Teams** (chats via the msteams-mcp sign-in, no Azure app needed)
- **Telegram** (your own remote control: talk to your sessions from the phone)
- **None for now** (dashboard + your own tasks only)

For each chosen connector run its round below.

**Mark what they do not want as Not needed** (right after this round, and again whenever they say no to something
later: the remote machine in Round 3b, the phone in Round 5). One command per connector; it also marks the bots that
only exist for it, so they are never started and the dashboard shows them grey "Not needed" instead of red:

```
python3 core/needed.py off telegram        # or: gchat, teams, remote, phone; a single bot works too (e.g. scheduler)
python3 core/needed.py list                # what is needed / not needed
```

They can undo it any time with the Enable button on the card (Settings > Connections or Settings > Bots), or
`python3 core/needed.py on <id>`. A connector that is simply not set up yet (no login on this computer) shows grey
"Not set up" with "Set it up with Claude", never red; only something that was set up and now fails is red.

### Round 3a: Google Chat

1. Do they already have a Google Cloud OAuth **Desktop** client for the Chat API? If not, walk them through it:
   create a project at console.cloud.google.com, enable "Google Chat API", OAuth consent screen (Internal if their
   Workspace allows, else Testing with themselves as test user), Credentials > Create OAuth client ID > Desktop app,
   download the JSON. Explain that a Workspace admin may have to allow it.
2. Ask for the **path** of the downloaded JSON (do not ask them to paste it). Store the path in `config/people.json`
   (`owner.credentials`), run the sign-in flow (`python3 scripts/gchat-reauth.py`), confirm the token file exists.
3. Which spaces and which people's DMs should become tasks? List their spaces with the API and let them pick
   (multiSelect). Teammates go into `config/people.json`.
4. Alias for this connection (short label on chats, e.g. WORK) and how often to check (default 20 s):
   `config/connections.json`.

### Round 3b: Microsoft Teams

1. Install msteams-mcp (Node) in `~/.local/share/agentlord/msteams` after asking; sign in with `msteams login`
   (a browser opens; they approve with Authenticator; the number also shows in the dashboard's "Waiting for you").
2. **Where should Teams tasks run?** (single select)
   - **On this computer** (direct: a local Claude worker per person)
   - **On a remote machine** (e.g. an AWS WorkSpace or another PC where the work tools and access live)
3. If remote, **how do we reach it?** (single select, explain each):
   - **SSH alias** already in `~/.ssh/config` -> ask the alias name.
   - **AWS SSM** (no open ports) -> instance id `mi-...`/`i-...`, user, key path, AWS profile + region; check the AWS CLI
     and the Session Manager plugin are installed here.
   - **Tailscale / plain SSH** (for people without SSM or SSH access to the machine):
     1. Install Tailscale on the remote machine (tailscale.com/download) and on this computer, same account.
     2. On the remote machine: `tailscale ip -4` -> the 100.x address.
     3. SSH server running there (`sudo apt install openssh-server`, or `sudo tailscale up --ssh`).
     4. On this computer: `ssh-keygen -t ed25519 -f ~/.ssh/remote_agent`; add `~/.ssh/remote_agent.pub` to
        `~/.ssh/authorized_keys` on the remote machine.
     5. Ask for the Tailscale IP, the remote user and the key path.
   - Optional: is it an **AWS WorkSpace that may be stopped**? Then ask the WorkSpace id, AWS profile and region so it
     is started automatically.
   Save to `config/local/remote.json`, then test with one `ssh ... 'echo ok; command -v claude; command -v tmux'`. If
   claude or tmux is missing there, offer the install commands for the remote machine. Then check the Claude login
   THERE: `ssh ... 'claude auth status'` must say `"loggedIn": true` (if they use a non-default folder there, set
   `claude_config_dir` in `remote.json` and prefix the check with `CLAUDE_CONFIG_DIR=<folder>`); if not, they ssh in,
   run `claude` and `/login`. Copy `deploy/workspace/*` into the remote dir (default `~/agentlord-remote`) and finish
   with one `ssh ... '<dir>/remote-agent.sh login'` (must print `LOGIN`). Settings > Connections > Remote machine >
   Test connection reports the same.
4. Which people / group chats should become tasks? (list recent chats with msteams, multiSelect), alias (e.g. CLIENT),
   check interval (default 60 s). Only these people reach a worker; in a group chat everyone else is ignored, so
   give each person their Teams email (and the exact display name) in `workspaces.client.people`.
5. **Their own notes chat** (the Teams chat with themselves, id `48:notes`): offer it as a way to give Claude their
   OWN tasks from Teams. Set `"notes_chat": "48:notes"` under `connections.teams` in `config/connections.json`. Only
   their own messages that start with `cc ` become tasks (session `<prefix>notes`, owner safety profile); the answer is
   posted back into that chat. Other notes they write there are left alone. Works with no teammates listed.

### Round 3c: Telegram

Tell them to create a bot with @BotFather (`/newbot`) and paste the token **into** `config/env.secret` as
`TELEGRAM_BOT_TOKEN=` themselves (or give a file path you copy it from). Generate a pair code, store it as
`TELEGRAM_PAIR_CODE`, and tell them to send that code to their bot once; confirm the chat id got stored.

### Round 4: workspaces, rules and safety

1. One workspace per connector by default (work = Google Chat, client = Teams). Ask if they want different names.
2. For each workspace: working folder for workers, and 3-6 rules in plain words (e.g. "ask me before any production
   change", "never delete data", "reply in the asker's thread"). Write `config/workspaces.json` + `config/rules/<ws>.md`.
3. **Worker safety** (explain the trade-off):
   - Permission mode for teammates' tasks: ask every time (safest, the default), accept edits, or skip permissions (fastest,
     risky).
   - Sandbox teammates' workers (bubblewrap, Linux only): which folders they may write, read, and which are hidden.
   - Hard limits: commands that are always blocked (offer sensible defaults like `rm -rf /`, `terraform destroy`,
     `DROP TABLE`, deleting cloud resources).
4. **The people round** (who may ask, and how much): for every person added in Round 3, ask their level
   (`read-only` = look things up and answer, `changes` = non-prod changes (default), `full` = may also ask for
   production work) and optional extra rules in plain words (e.g. "only the demo-api repo"). Write them as `level`
   and `rules` on that person's entry (`config/people.json` people / `config/workspaces.json` workspaces.<id>.people).
   Finer switches per person (prod read / writes / releases) are in Settings > Groups > Permissions.

### Round 5: extras (multiSelect)

- **Push notifications** to the browser/phone app (generate VAPID keys with `python3 core/webpush.py gen` into
  `config/env.secret`; `pip install --user cryptography` if missing).
- **Run as services** (systemd --user units from `deploy/laptop/systemd/`, paths adjusted to this folder; ask first).
- **Install the dashboard as an app** (explain: open http://localhost:8899 in Chrome/Edge, install icon).
- **Daily summary schedule** (example schedule).
- **Phone as backup host** (optional module, Android + Termux: point them to the phone guide; it is set up separately).
  Not chosen: `python3 core/needed.py off phone`.

### Round 6: start and verify

1. Start the dashboard (`python3 dashboard/laptop_server.py`, or the services) and open http://localhost:8899.
2. Check `/api/status` and Settings > Connections: every chosen connector shows Connected; Remote machine "Test
   connection" passes.
3. Send one test ask through each connector and show the worker appearing under Chats: from a teammate ("hello"),
   or from themselves with `cc what is 2+2?` in the Google Chat notes space / the Teams notes chat (the answer comes
   back in the same place).
4. Run `python3 core/claude_login.py` (every folder "logged in"), `python3 scripts/privacy_scan.py` (0 hits) and
   `git status` (no tracked file changed).
5. Summary table: connector, alias, where tasks run, safety mode, what is not set up and where to add it later.
