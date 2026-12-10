# Install AgentLord with Claude (guided interview)

You do not need to read the rest of the docs. After cloning, start Claude Code **in this folder** and paste:

```
Read INSTALL_WITH_AI.md and set up AgentLord for me. Interview me first.
```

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

Check and report: OS (Linux / WSL / macOS), Python 3.10+, tmux, `claude --version` and that Claude Code is logged in,
git. Optional, note only: Node 20+ and Chrome/Chromium (needed for Teams), `cryptography` for Python (push
notifications), systemd --user (Linux/WSL) for running as services. Install whatever is missing (ask once before sudo; user-level installs otherwise) and re-check.

### Round 1: about you

1. Your name (shown on your own messages) and timezone (detect from the system, confirm).
2. Which Claude Code config dir(s) workers may use (default: the one in use now).
3. What should the dashboard be called? (default "AgentLord"; also the installed app name).

Write `config/owner.json`, `config/brand.json`.

### Round 2: where your team's asks come from (multiSelect)

- **Google Chat** (spaces and DMs of a Google Workspace account)
- **Microsoft Teams** (chats via the msteams-mcp sign-in, no Azure app needed)
- **Telegram** (your own remote control: talk to your sessions from the phone)
- **None for now** (dashboard + your own tasks only)

For each chosen connector run its round below.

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
   claude or tmux is missing there, offer the install commands for the remote machine.
4. Which people / group chats should become tasks? (list recent chats with msteams, multiSelect), alias (e.g. CLIENT),
   check interval (default 60 s).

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
4. Teammate permissions: who may ask for what (read-only vs changes), per person.

### Round 5: extras (multiSelect)

- **Push notifications** to the browser/phone app (generate VAPID keys with `python3 core/webpush.py gen` into
  `config/env.secret`; `pip install --user cryptography` if missing).
- **Run as services** (systemd --user units from `deploy/laptop/systemd/`, paths adjusted to this folder; ask first).
- **Install the dashboard as an app** (explain: open http://localhost:8899 in Chrome/Edge, install icon).
- **Daily summary schedule** (example schedule).
- **Phone as backup host** (optional module, Android + Termux: point them to the phone guide; it is set up separately).

### Round 6: start and verify

1. Start the dashboard (`python3 dashboard/laptop_server.py`, or the services) and open http://localhost:8899.
2. Check `/api/status` and Settings > Connections: every chosen connector shows Connected; Remote machine "Test
   connection" passes.
3. Send one test ask through each connector (ask them to send "hello" from Chat/Teams) and show the worker appearing
   under Chats.
4. Run `python3 scripts/privacy_scan.py` (0 hits) and `git status` (no tracked file changed).
5. Summary table: connector, alias, where tasks run, safety mode, what is not set up and where to add it later.
