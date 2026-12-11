# Install AgentLord with Claude (guided interview)

You do not need to read the rest of the docs. After cloning, start Claude Code **in this folder** and paste:

```
Read INSTALL_WITH_AI.md and set up AgentLord for me. Interview me first.
```

Already installed (an older version, or a setup that was never finished)? Use **Settings > About > Update / install
with Claude** in the dashboard, or start Claude Code in this folder and paste:

```
Update AgentLord and finish setting it up. Follow the "Updating" section of INSTALL_WITH_AI.md.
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
  arrow-key picker. **One decision per question, the recommended option first** (label it "(Recommended)"), and a
  free-text answer (a name, a path, a token location) is still asked with AskUserQuestion: offer the detected or
  default value as the first option and let the built-in "Type something else" take the rest. Never ask a setup
  question as plain prose that the person has to answer by typing settings themselves. Ask in small rounds (max 4
  questions per round), in the order below. Skip questions whose answer follows from an earlier one.
- **Keep an interview checklist and tick it.** Before Round 0, make a todo list (your TodoWrite tool) with one item
  per round: Round 0 check, Round 1 about you, Round 1b projects, Round 2 connectors, one item for each connector
  round they choose (3a Google Chat, 3b Teams, 3c Telegram), Round 4 workspaces / rules / safety, Round 5 extras,
  Round 6 start and verify. Tick an item only when its questions are answered AND its commands are verified. Before
  you end a turn, look at the list: an unticked round means you go on with its next question. The install is done
  only when every item is ticked (or marked Not needed with the person's OK).
- **Long installs never end the interview.** Before anything that may take more than about 30 seconds
  (`setup.py deps --install`, `setup.py teams-install`, Node, Google Chrome, `pip`, `npm`), say in one sentence what
  it installs, roughly how long it takes, and that you keep asking meanwhile. Run it in the background (the Bash
  tool's `run_in_background`), then go on with questions that do not depend on it (Round 1 while Node installs,
  Round 4 while msteams installs). When it finishes, report it in one line ("Node 22 installed") and re-check with
  `python3 scripts/setup.py check`. **After ANY install step, the very next thing you do is the next unanswered
  interview question of your checklist**; an install never answers a question for them and never skips a round. If
  the next question really needs the install (`msteams login` needs msteams and Chrome), say that you are waiting for
  it and why, show its progress (its output so far), then continue with that question. **Never add your own "Other" option** ("Use another name", "Something else", "Type
  my own", "A different folder"): the picker always ends with its built-in "Type something else" row, so a second
  one only shows the same choice twice. Real choices only; the typed answer covers the rest.
- **Their data stays local.** Write only to the gitignored files in `config/` (see `config/README.md`): settings to
  `config/<name>.json`, secrets to `config/env.secret` (mode 600). Never edit tracked files, never commit, never print
  a secret back, never ask them to paste a password. For tokens, tell them where to paste it themselves (a file path or
  the dashboard field) or read it from a file path they give you.
- **One plain command per Bash call.** You already run in this folder: no `cd`, no `$VARIABLES`, no `$(...)`, no
  heredocs, no `;` / `&&` chains, no inline `python3 -c` scripts. Claude Code stops and asks the person about every
  one of those. Use `python3 scripts/setup.py <step>` for the config files and lookups below, and the Write tool for
  any other config file. This folder's `.claude/settings.json` already allows these helper commands, so they run
  without a prompt. Do not look into other folders or other installs on this computer yourself: the one exception
  is `python3 scripts/setup.py projects` / `claude-dirs` in the "Your projects" round, which list folder names,
  badges and login state only (they never read file contents or credentials).
- **Explain each step in one or two plain sentences**, then do it. After each part, verify it (commands below) and
  say what worked.
- **Ask before** installing system packages (`sudo apt ...`), creating systemd units, or anything that touches files
  outside this folder and `~/.config/agentlord/`.
- Finish with `python3 scripts/privacy_scan.py` (must be 0 hits; it proves nothing personal went into tracked files)
  and a summary of what is configured, what is not, and how to change it later in the dashboard.

### Round 0: check the machine (no questions)

Run `python3 scripts/setup.py check` and report it: OS, Python 3.10+, tmux, claude, git, optional tools, whether
systemd --user is there, whether the dashboard port is free (another port: set `DASH_PORT`, e.g. 8975) and whether
each Claude config folder is logged in. Rows marked `next` are steps of this install that simply have not happened
yet (no Claude login or token yet, a token still to copy, another install's Teams keeper to reuse): `check` ends with
"Next step: ..." for them. Present them as the next step, never as an error; only `MISS` rows are problems.

**Which Claude config folder is in use, and is it logged in?** Workers run as background processes that do not
inherit your terminal's environment, so the folder must be written down (a worker started with the wrong folder has
no login). `setup.py check` prints the folder THIS Claude session uses ("Claude folder of this session"), the
detected timezone, whether msteams is signed in, and whether each folder has a login (it uses `claude auth status`,
which spends no tokens and also sees the macOS Keychain). Do not run extra commands to find these out.

**Token login** (`claude setup-token`, or an API key): the person pastes it into `config/env.secret` as
`CLAUDE_CODE_OAUTH_TOKEN=...` (or `ANTHROPIC_API_KEY=...`) themselves, then `chmod 600 config/env.secret`. The
bots, the dashboard and every worker load it from there (`core/config.py`, `scripts/claude-env.sh`), so nothing
else is needed: no `tmux set-environment`, no launcher script. `claude auth status` says "not logged in" in that case
and your own Bash tool never sees the variable; `python3 scripts/setup.py check` is the check that counts. When the
Claude session you run in already has a token in its environment (they started `claude` with
`CLAUDE_CODE_OAUTH_TOKEN` set), `check` shows "Claude token of this session": ask whether to copy it, then run
`python3 scripts/setup.py claude-token` (writes `config/env.secret`, mode 600, never prints it) instead of making them
paste it. Optional, note only: Node 20+ and Google Chrome (Teams only, see below), `cryptography` for Python (push
notifications), systemd --user (Linux/WSL) for running as services.

**Which features need a browser:** only Microsoft Teams. Its sign-in (`msteams login`, and the Teams Login Keeper's
silent renew) opens **Google Chrome** (Microsoft Edge on Windows) through Playwright; a plain `chromium` package and
Playwright's own Chromium download do NOT work for it, so never install those for AgentLord. Google Chat, Telegram,
the dashboard and the workers need no browser at all. `setup.py check` shows the Chrome row as `--` (not needed)
until Teams is switched on, and as a missing requirement once it is. Installing Chrome is a system install (sudo):
ask in Round 3b, only if Teams was chosen.

**Missing dependencies:** `check` lists each one with the exact fix. Run `python3 scripts/setup.py deps --install`:
it installs everything that can be installed without sudo (Node into `~/.local/share/agentlord/node` or links an
existing nvm Node into `~/.local/bin`, Python `cryptography` with `pip --user`, Claude Code with its own user
installer, msteams when Teams is on). It is idempotent and allowed without prompts. System packages (tmux, git,
bubblewrap) are never installed by the setup: show the person the command `check` prints and ask them to run it.
Then run `check` again.

### Round 1: about you

1. **Your name** (shown on your own messages): options = the name from `git config user.name` or the login name
   (Recommended); the built-in typed answer covers the rest. **Timezone**: the detected one first (Recommended;
   `check` already prints the current name, e.g. Asia/Kolkata for the legacy Asia/Calcutta), typed otherwise.
2. Which Claude Code config dir(s) workers may use (default: the one found in Round 0, first and Recommended). Offer
   each folder once: `CLAUDE_CONFIG_DIR=~/.claude` and "the default ~/.claude" are the same folder, never two options.
3. What should the dashboard be called? **AgentLord (Recommended)**, or typed (also the installed app name).
4. **A phone as a second computer?** (single select, default first) **No, just this computer (Recommended)** /
   **Yes, an Android phone with Termux** (an optional backup host that takes over the bots when this computer is
   off). No: `python3 core/needed.py off phone` right away, and do not offer the phone again in Round 5. Yes: it is
   set up separately later (the phone guide); go on with this computer now.

Write them with `python3 scripts/setup.py owner "<name>" --tz <Area/City> --claude-dir <folder>` (always give the
folder when it is not the default `~/.claude`) and `python3 scripts/setup.py brand "<title>"`. Then prove a worker
would be logged in: `python3 core/claude_login.py` must say "logged in" for every folder. If it does not, have the person log in (`claude`, then `/login`) and repeat before
going on.

Folder trust: Claude asks "Do you trust the files in this folder?" the first time it runs somewhere, and a worker
started by a bot has nobody to answer it. AgentLord marks each worker's own folder trusted (in the Claude config
that worker uses) right before starting it, locally and on the remote machine, so nothing to do here. To pre-trust
a folder by hand: `python3 core/claude_trust.py <folder> [claude-config-folder]`.

### Round 1b: your projects (where workers start)

A worker is a Claude Code session. Started in the person's real project folder, with the Claude config folder they
normally use, it gets that project's `CLAUDE.md`, its memory (`<config>/projects/<encoded-folder>/memory`) and its
earlier sessions (`claude --resume` / `--continue` work there). Started anywhere else it knows none of that. Say this
in one sentence, then:

1. Run `python3 scripts/setup.py projects` (read-only). It lists candidate folders: project folders under the home
   folder (up to 3 levels: git repos, and plain folders with a `CLAUDE.md`, `package.json`, `pyproject.toml` and
   the like, git or not), folders that already have Claude history in any config folder (`<config>/projects`), and
   the folder you were started from, each with badges (`CLAUDE.md`, `memory N`, `N past sessions`), most-used first. The AgentLord folder itself
   is marked: never suggest it unless they say they work in it.
2. Ask **"Which folders do you really work in?"** with AskUserQuestion, **multiSelect**, the 3-4 most likely folders
   from that list as options (path as the label, the badges as the description); the built-in Other answer takes a
   typed path (more than 4: ask again with the next ones). Expand `~`; a path that does not exist: ask again.
3. Run `python3 scripts/setup.py claude-dirs --folder <path> [--folder <path> ...]` for the chosen folders. It lists
   every Claude config folder (`CLAUDE_CONFIG_DIR`, `~/.claude`, `~/.claude-*`), whether it is logged in (via
   `claude auth status --json`, no tokens spent) and how many past sessions each chosen folder has in it. Ask
   **"Which Claude config folder do you normally use for this work?"** (single select; options = the logged-in
   folders, the one with the most history for their folders first and marked Recommended). If they use different
   folders for different projects, ask per folder.
4. Ask **"Where should a task start when nothing more specific matches?"** (single select: their chosen folders, plus
   "My home folder"). Write it: `python3 scripts/setup.py workdir default <path> --config-dir <folder>`.
5. With more than one folder, ask **who or what goes where** (later, once people/spaces are known in Round 3/4, come
   back to this): per folder one of a person, a group (work = Google Chat, client = Teams, me = your own tasks), a
   space or chat id, or keywords in the ask. One command per route:
   `python3 scripts/setup.py workdir add <path> --person <key> | --group work|client|me | --space <id> | --keyword <word>
   [--label "<short name>"] [--config-dir <folder>]`. `python3 scripts/setup.py workdir show` prints the map with the
   badges; show it to them. The route's config folder is added to `config/owner.json` so the login check covers it,
   and each folder is marked trusted in that config folder (no "Do you trust this folder?" prompt for workers).

Everything lands in `config/workdirs.json` (gitignored, this computer only). Order of matching: person, space,
keyword, group, then the default; a folder that disappears is skipped (never the AgentLord folder as a fallback).
Changed later in the dashboard: Settings > Projects ("Change it with Claude").

### Round 2: where your team's asks come from (multiSelect)

- **Google Chat** (spaces and DMs of a Google Workspace account)
- **Teams** (Microsoft Teams chats via the msteams-mcp sign-in, no Azure app needed)
- **Telegram** (optional, off unless they pick it: your own remote control from the phone, and where workers ask
  you questions)
- **None for now** (dashboard + your own tasks only)

For each chosen connector run its round below and add it to your checklist. Whatever they choose, the dashboard's
own tasks (New task, Continue, schedules) always work: they run through the **task runner** (`chat-orders`,
`bots/chat_orders.py`), which every install starts, with or without Google Chat. It only also watches Google Chat
when Google Chat is set up. Never mark it Not needed (`needed.py` refuses).

**Mark what they do not want as Not needed** (right after this round, and again whenever they say no to something
later: the remote machine in Round 3b, the phone in Round 5). One command per connector; it also marks the bots that
only exist for it, so they are never started and the dashboard shows them grey "Not needed" instead of red:

```
python3 core/needed.py off telegram        # or: gchat, teams, remote, phone; a single bot works too (e.g. scheduler)
                                           # `off gchat` marks Notes -> Claude + Alarm Triage, never the task runner
python3 core/needed.py list                # what is needed / not needed
```

They can undo it any time with the Enable button on the card (Settings > Connections or Settings > Bots), or
`python3 core/needed.py on <id>`. A connector that is simply not set up yet (no login on this computer) shows grey
"Not set up" with "Set it up with Claude", never red; only something that was set up and now fails is red.

### Round 3a: Google Chat

1. Ask: **"Do you already have a Google Cloud OAuth Desktop client for the Chat API?"** (**No, walk me through it
   (Recommended)** / **Yes, I have the JSON file**). If not, walk them through it one screen at a time, confirming each
   with a short AskUserQuestion ("Done" / "I am stuck here"):
   create a project at console.cloud.google.com, enable "Google Chat API", OAuth consent screen (Internal if their
   Workspace allows, else Testing with themselves as test user), Credentials > Create OAuth client ID > Desktop app,
   download the JSON. Explain that a Workspace admin may have to allow it.
2. Ask for the **path** of the downloaded JSON with AskUserQuestion (a `client_secret_*.json` you can see in
   `~/Downloads` as the first option; never ask them to paste its contents). Store the path in `config/people.json`
   (`owner.credentials`), run the sign-in flow (`python3 scripts/gchat-reauth.py`), confirm the token file exists.
   Already signed in (a token file from an earlier setup)? `python3 scripts/setup.py gchat-cred <path>` copies it into
   `config/local/` (mode 600) and points `people.json` at it.
3. **Their own notes space** (a space with only them in it; `cc <task>` there reaches their own Claude session, and
   the answer comes back in the thread). Ask first: use an existing space that has only them in it
   (`python3 scripts/setup.py gchat-notes --space spaces/...`), or create one. Creating a space is a change in
   their Google account, so only after they say yes: `python3 scripts/setup.py gchat-notes --create "Claude notes"
   --yes` (without `--yes` it only explains). If a space with that name and only them in it already exists (an
   earlier setup), it is reused instead of making a second one (the one already in `config/people.json` first).
   Either way it also records their Chat user id. When `gchat-spaces` lists two spaces with the same name, each line
   carries the id tail, the created date and the member count (`[...a1b2c3, created 2026-12-11, 1 member]`) and
   the one in their config is marked `(your notes space now)`: offer that one first, and put those details in each
   option's description so the two can be told apart.
4. Which spaces and which people's DMs should become tasks? `python3 scripts/setup.py gchat-spaces` lists them; let
   them pick (multiSelect). Teammates go into `config/people.json`. None is fine (notes space only).
5. Alias for this connection (**WORK (Recommended)**, or typed: the short label on chats) and how often to check
   (**20 s (Recommended)** / **60 s**): `python3 scripts/setup.py conn gchat on --alias WORK --poll 20`.

### Round 3b: Teams (Microsoft Teams)

1. Install the Teams CLI after asking (one question: **Install it now (Recommended)** / **Skip Teams for now**;
   user-level, no sudo): `python3 scripts/setup.py teams-install`, in the background (npm takes a minute or two; go
   on with step 2's preparation or Round 4 questions meanwhile, then come back here). It installs the npm package
   **msteams-mcp** into `~/.local/share/agentlord/msteams`, links `~/.local/bin/msteams`, prints the version and
   whether Teams is already signed in. Do not search npm or install it by hand.
   **Google Chrome** (only needed for this sign-in): `python3 scripts/setup.py deps` shows the `Chrome (Teams sign-in)`
   row. Found, or already signed in: nothing to do. Missing and not signed in: ask **Install Google Chrome now
   (Recommended)** / **Skip Teams for now**. It is a system install (sudo, about 100 MB): show the command the row
   prints, run it in the background after their OK, tell them it runs, and continue the interview; come back to the
   sign-in when it is done. Never install `chromium` or `npx playwright install` instead: msteams does not use them.
   **Only if it says "not signed in"**: ask them to run `! msteams login` in this chat (a browser opens; they approve
   with Authenticator; the number also shows in the dashboard's "Waiting for you"). Already signed in (an earlier
   setup, or another install on this computer): skip the login.
   **Another AgentLord install on this computer already keeps this Teams login alive?** (`teams-install` and `check`
   say so when they see its keeper running; you do not have to look yourself.) Then ask one question:
   **Reuse that Teams login (Recommended)** / **Skip Teams for now**. Never offer a second keeper or a second
   `msteams login`: two login keepers refreshing one session log each other out. Use the same login (nothing to copy: msteams keeps it in `~/.teams-mcp-server`,
   shared by both installs) and switch this install's keeper off: `python3 core/needed.py off teams-keeper` before
   starting. `scripts/agentlord.sh` then never starts it and the dashboard shows it grey "Not needed"; the other
   install's keeper keeps the session fresh for both.
2. **Their own Teams identity**: `python3 scripts/setup.py teams-me` (reads `msteams me`: MRI `8:orgid:...`, email and
   full display name, saved to `config/owner.json` `"teams"`). This is how the bots recognise the owner's own messages.
   Never rely on the name typed in Round 1: Teams may show "Alex Morgan" where they typed "alex".
3. **Where should Teams tasks run?** (single select)
   - **On this computer (Recommended)**: a local Claude worker per person, right here. Nothing remote is needed: no
     ssh, no remote machine, no extra setup. Pick this unless the work tools only live on another machine.
   - **On a remote machine** (e.g. an AWS WorkSpace or another PC where the work tools and access live)
   On this computer: mark the remote machine Not needed (`python3 core/needed.py off remote`) and skip step 4.
4. Only if remote, **how do we reach it?** (single select, explain each):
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
   with one `ssh ... '<dir>/remote-agent.sh login'` (must print `LOGIN`; the same script runs locally as
   `deploy/workspace/worker-agent.sh` when tasks run on this computer). Settings > Connections > Remote machine >
   Test connection reports the same.
5. Which people / group chats should become tasks? (`python3 scripts/setup.py teams-chats` lists the chats,
   multiSelect), alias (**CLIENT (Recommended)**, or typed) and check interval (**60 s (Recommended)** / **120 s**):
   `python3 scripts/setup.py conn teams on --alias CLIENT --poll 60`. Only these
   people reach a worker; in a group chat everyone else is ignored.
   **Add each person by looking them up, never by a typed short name**: `python3 scripts/setup.py teams-person "<name
   or email>" [--level read-only|changes|full]` resolves them in Teams (`msteams people` / `person`) and saves MRI +
   email + full display name in `config/local/workspaces.json`. When a name matches several people it lists them: ask
   which one and run it again with the email. (The dashboard's Teams card has the same "Look up + add" box; entries
   that still hold only a name are resolved once when the Teams bot starts, and that is logged.)
6. **Their own notes chat** (the Teams chat with themselves, id `48:notes`): ask **Use my Teams notes chat for my own
   tasks (Recommended)** / **No**. It is a way to give Claude their OWN tasks from Teams. Set `"notes_chat": "48:notes"` under `connections.teams` in `config/connections.json`. Only
   their own messages that start with `cc ` become tasks (session `<prefix>notes`, owner safety profile); the answer is
   posted back into that chat. Other notes they write there are left alone. Works with no teammates listed.

### Round 3c: Telegram (optional, default No)

Telegram is your own remote control (talk to your sessions from the phone) and where workers ask you questions. Run
this round only if they picked Telegram in Round 2; otherwise `python3 core/needed.py off telegram` and skip it.
Interview it step by step, one AskUserQuestion per step, exactly like the Google Chat and Teams rounds. You never read
`config/env.secret` itself (this folder's settings block it); `python3 scripts/setup.py secrets` lists its key names
only, and is how you check every step.

1. They chose Telegram in Round 2 (never pre-select or recommend it there: the default is No). Confirm, then the
   first question: **Do you already have a Telegram bot for AgentLord?** **No, create one with BotFather
   (Recommended)** / **Yes, I have its token** / **Skip Telegram after all** (skip: `python3 core/needed.py off
   telegram`, mark the item Not needed in your checklist, go to Round 4).
2. **Create the bot with @BotFather** (skip if they have one). One screen per question, each answered with
   **Done (Recommended)** / **I am stuck here** (stuck: help with that screen, then ask again):
   1. In Telegram, search **@BotFather** (blue check mark), open it, press **Start**.
   2. Send `/newbot`. BotFather asks for a display name: suggest "<their name>'s AgentLord".
   3. BotFather asks for a username: it must end in `bot` and be unique (e.g. `<name>_agentlord_bot`). "Sorry, this
      username is already taken" = try another; ask again until BotFather says "Done! Congratulations".
   4. BotFather's answer contains the **token** (two parts joined by a colon: digits, then a long random string).
      Tell them it is a password for the bot: do NOT
      paste it into this chat.
3. **Pair code first** (it also creates `config/env.secret` with mode 600 if it is missing): `python3 scripts/setup.py
   telegram-pair` stores a one-time pair code and prints it; tell them the code (they send it to the bot in step 5). Switch the connector on: `python3 scripts/setup.py conn telegram on`.
4. **Store the token** (single select): **I will paste it into config/env.secret myself (Recommended)** / **It is in a
   file: I give you the path**. Pasting: they open `config/env.secret` in an editor and add one line
   `TELEGRAM_BOT_TOKEN=<token>` (the file stays mode 600). A file path: read only that file and add the token to
   `config/env.secret` without printing it. Verify: `python3 scripts/setup.py secrets` shows `TELEGRAM_BOT_TOKEN set`;
   if not, ask again (never ask for the token in the chat). The pairing itself happens once the Telegram bot runs
   (Round 6): keep this checklist item open until then.
5. **In Round 6, after starting**: ask them to open their new bot in Telegram, press Start and send the pair code
   (**Sent it (Recommended)** / **The bot does not answer**). Then `python3 scripts/setup.py secrets` must show
   `TELEGRAM_CHAT_ID set`. Send one test message with `python3 scripts/tgsend.py "AgentLord is connected"` and ask
   **Did the test message arrive?** (**Yes (Recommended)** / **No**). No answer from the bot: read `run/telegram.out`
   (or `journalctl --user -u bot-telegram`), fix, try again. Only then tick Telegram.

### Round 4: workspaces, rules and safety

1. One workspace per connector by default (work = Google Chat, client = Teams). Ask **Keep the default names
   (Recommended)** / **Rename them**.
2. For each workspace: 3-6 rules in plain words. Ask with AskUserQuestion (multiSelect) offering the common ones first
   ("ask me before any production change", "never delete data", "reply in the asker's thread", "read-only unless I
   say so"); the typed answer adds their own. Write `config/workspaces.json` + `config/rules/<ws>.md`. Where its workers start
   comes from the "Your projects" round (`config/workdirs.json`); now that the people and spaces are known, add the
   routes from Round 1b step 5 (`setup.py workdir add ... --person <key>` / `--space <id>` / `--group client`). The
   workspace `cwd` is only the fallback when no workdir matches (a new empty folder:
   `python3 scripts/setup.py folder <path>`).
3. **Reply style** for what workers write in Google Chat / Teams as them. Show it with
   `python3 scripts/setup.py reply-style show` (short, first person, 1-3 lines per point, Chat formatting only, bare
   URLs, "about" instead of "~", one clear question when something is needed, same thread, English). Ask: **keep the
   default reply style?** (single select) **Keep (Recommended)** -> `python3 scripts/setup.py reply-style keep`;
   **Change** -> write their wording into `config/rules/reply-gchat.md` / `reply-teams.md` (`{owner}` = their name).
   Shown and editable later in Settings > Groups > Rules.
4. **Your own sessions** (ask this explicitly, one AskUserQuestion, single select, never skip it): "Your own sessions
   (the ones you start from the dashboard or your notes chat):"
   - **No prompts, full access (bypass)** - recommended if this is your own computer. ->
     `python3 scripts/setup.py safety --owner bypass`
   - **Ask before risky commands (acceptEdits)** - the install default. -> `python3 scripts/setup.py safety --owner acceptEdits`
   - **Ask for everything** -> `python3 scripts/setup.py safety --owner default`
   It is saved in `config/local/safety.json` (`profiles.owner.permission`) and changes with one click in Settings > Safety
   ("Your own sessions"). With bypass, the same command also pre-accepts Claude Code's one-time "Bypass Permissions
   mode" warning in your Claude folder(s) (`"skipDangerousModePermissionPrompt": true` in `<folder>/settings.json`,
   other settings kept), so a worker never stops (or exits) on that screen. It never changes the teammate / group
   profiles below: those never default to bypass. Any
   chat stopped on a permission card also offers "Allow everything for this chat" for that one chat.
5. **Worker safety** (explain the trade-off; one AskUserQuestion per bullet, the safest option first and Recommended):
   - Permission mode for teammates' tasks: ask every time (safest, the default), accept edits, or skip permissions (fastest,
     risky).
   - Sandbox teammates' workers (bubblewrap, Linux only): which folders they may write, read, and which are hidden.
   - Hard limits: commands that are always blocked (offer sensible defaults like `rm -rf /`, `terraform destroy`,
     `DROP TABLE`, deleting cloud resources).
   - Save the choice with `python3 scripts/setup.py safety --teammate default --limits suggested` (modes: default,
     acceptEdits, plan, bypass; `--owner` for their own tasks). Extra limits or folders: Settings > Safety.
6. **The people round** (who may ask, and how much): for every person added in Round 3, ask their level (one single
   select per person, **changes (Recommended)** first)
   (`read-only` = look things up and answer, `changes` = non-prod changes (default), `full` = may also ask for
   production work) and optional extra rules in plain words (e.g. "only the demo-api repo"). Write them as `level`
   and `rules` on that person's entry (`config/people.json` people / `config/workspaces.json` workspaces.<id>.people).
   Finer switches per person (prod read / writes / releases) are in Settings > Groups > Permissions.

### Round 5: extras (multiSelect)

- **Push notifications** to the browser/phone app (generate VAPID keys with `python3 core/webpush.py genkeys` into
  `config/env.secret`; `pip install --user cryptography` if missing).
- **Run as services** (systemd --user units from `deploy/laptop/systemd/`, paths adjusted to this folder; ask first).
  Install ONLY the units of the core path they chose: `bot-dashboard` + `bot-tmux` + `bot-chat-orders` ALWAYS (the
  task runner: it starts every dashboard New task / Continue, also on a Teams-only or dashboard-only install),
  `bot-gchat` for Google Chat, `bot-teams-requests` + `bot-teams` for Teams, `bot-telegram` if Telegram was chosen,
  `bot-scheduler`, and `bot-host` only with two computers (the phone module). Nothing else: Alarm Triage, Push, Login
  Sync, Order sync and Host Lease are optional and show as grey "Optional · off" until they are set up. Alarm
  Triage ships no script yet: its card says "Claude writes it for you", and Set up with Claude writes it.
  No systemd (macOS, WSL without systemd, a container): `scripts/agentlord.sh start` runs the dashboard, the task
  runner and the bots of the connectors that are on (`stop`, `status`, `restart`; logs in `run/<name>.out`).
- **Install the dashboard as an app** (explain: open http://localhost:8899 in Chrome/Edge, install icon).
- **Daily summary schedule** (example schedule).
- **Phone as backup host**: only if they said Yes in Round 1 (question 4); point them to the phone guide (it is set
  up separately). They said No: it is already marked Not needed, do not ask again.

### Round 6: start and verify

1. Start everything: the services, or `scripts/agentlord.sh start` (dashboard + bots; another port:
   `scripts/agentlord.sh start --port 8975`, remembered for later starts), and open http://localhost:8899 (or that
   port). On one computer without a phone nothing else is needed: there is no lease to set up
   (`bot-host init` is only for the phone module). Then `python3 scripts/setup.py warm` starts their own Claude
   session now, so the first `cc ...` in the notes space / notes chat is answered in seconds instead of waiting for
   Claude to boot.
2. Check `/api/status` and Settings > Connections: every chosen connector shows Connected; Remote machine "Test
   connection" passes.
3. **Prove the task runner**: start one New task from the dashboard ("what is 2+2?") and show it reaching "Claude
   starting" within seconds (Settings > Bots: Task Runner (chat-orders) running). Telegram chosen: finish its pairing
   now (Round 3c step 5).
4. Send one test ask through each connector and show the worker appearing under Chats: from a teammate ("hello"),
   or from themselves with `cc what is 2+2?` in the Google Chat notes space / the Teams notes chat (the answer comes
   back in the same place).
5. Run `python3 core/claude_login.py` (every folder "logged in"), `python3 scripts/privacy_scan.py` (0 hits; it
   only looks at files git would commit, so their own gitignored config never counts) and `git status` (no tracked
   file changed).
6. Check your interview checklist: every round ticked (or marked Not needed with their OK). Summary table: connector,
   alias, where tasks run (`python3 scripts/setup.py workdir show`: folder and Claude config
   folder per person / group), safety mode, what is not set up and where to add it later.
7. Tell them in one line: "More bots can be set up later from Settings > Bots with **Set up with Claude**" (Alarm
   Triage, Push notifications, and the two-computer bots). Each opens a chat where Claude explains the bot, asks what
   it needs, installs it and ends with `python3 core/needed.py optional-on <id>`.

---

## Updating (and finishing or repairing an install)

Used by **Settings > About > Update / install with Claude** and by "Update AgentLord and finish setting it up". The
same steps fit three cases: an outdated install, a fresh install that was never finished, and one that stopped
working. Explain each step in one sentence, run it yourself, verify it. The rules of the install above still apply
(one plain command per Bash call, ask before sudo, never print a secret, never commit).

**Never lose the person's work.** Everything they configured is gitignored and git never touches it:
`config/local/`, `config/env.secret`, `config/people.json`, `config/workspaces.json`, the other `config/*.json`,
`config/rules/`, `run/`, `orders/`. Never delete, reset or overwrite those, never `git reset --hard`, `git clean`,
`git checkout -- .` or force anything. Keep every login (Claude config folders, the Google token file, the msteams
sign-in, ssh keys): an update never needs a new login.

1. **Where are we?** `git status --short --branch`, `git log -1 --format="%h %cI %s"`, `cat VERSION` (missing =
   older than 0.2.0), `python3 core/updates.py check` (behind / ahead counts, new commits, local changes; offline =
   say so and skip to step 4: finishing the install still works without the update).
2. **Keep local changes.** Tracked files they changed (`git status --short`): `git stash push -m agentlord-update`.
3. **Update.** `git fetch --quiet origin`, then `git pull --ff-only`. If that refuses because this copy has its own
   commits: `git rebase origin/main` (their commits on top; on a conflict, resolve it keeping their intent, or
   `git rebase --abort` and ask). Then `git stash pop` if you stashed in step 2; on a clash, merge by hand and keep
   their change, and tell them. Note the old and the new `VERSION`.
4. **Read what changed.** `CHANGELOG.md`, every version after the old one up to the new one. Do each version's
   **Update steps** in order (new dependencies, config migrations, renamed settings). New optional bots: list them in
   the summary; they are set up later from Settings > Bots ("Set up with Claude"), not now.
5. **Finish or repair the install.** `python3 scripts/setup.py check` and fix every missing required item (install
   missing tools user-level, or after asking once with sudo). Then compare with Rounds 0-6 above and finish what was
   left half-done, asking only what is missing:
   - owner, timezone and Claude folder written (`config/owner.json`); `python3 core/claude_login.py` says "logged in"
     for every folder (if not: they run `claude`, then `/login`);
   - connectors that are on in `config/connections.json` actually signed in (Settings > Connections shows
     Connected); connectors they never wanted are marked `python3 core/needed.py off <id>` instead of failing;
   - where workers start (`python3 scripts/setup.py workdir show`); safety saved (`config/safety.json`);
   - only ask (AskUserQuestion, 2-4 options) for a NEW REQUIRED choice the new version introduced or a step that
     was never answered. Do not re-run the whole interview.
6. **Clean up an older or stuck install.** `tmux ls`: an `ORDER-*` session that sits on "Do you trust the files in
   this folder?", a login screen or a crashed prompt, and is not working on anything, is stuck: show it to them and
   end it with `tmux kill-session -t <name>` (the order stays on the board and can be resumed). Never kill `KEEPER`
   or a session that is busy. Old pid files of bots that no longer run: `scripts/agentlord.sh status` shows them;
   `scripts/agentlord.sh stop` clears them.
7. **Test.** `python3 dashboard/tests/test_updates.py` and the other files in `dashboard/tests/` (each prints how many
   checks passed), and `python3 scripts/privacy_scan.py` (0 hits).
8. **Restart.** systemd --user units installed: `systemctl --user restart` the active `bot-*` units, but NEVER
   `bot-tmux` (it holds the live Claude workers, this chat included). Otherwise `scripts/agentlord.sh restart`. Then
   `curl -s http://localhost:8899/api/status` (or their port) must answer with JSON; retry for about
   30 seconds. Bots that should run but do not: read their log (`run/<name>.out` or `journalctl --user -u
   bot-<name>`), fix, restart.
9. **Tell them, in plain words:** old version -> new version; what changed for them (3-6 bullets from CHANGELOG.md,
   no git jargon); what you fixed or finished in the install; what still needs them (a login, a token to paste).
