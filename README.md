# AgentLord

**One dashboard for Claude Code workers that answer your team's messages.**
Developed by [@LordMilan](https://github.com/LordMilan).

> **Status: early extraction (phase 1 of 8).** This repo is being cut out of a working private setup. It starts and
> runs with the example config, but setup is still manual and parts are still specific to the original setup.
> See [docs/ROADMAP.md](docs/ROADMAP.md) for the roadmap. Not ready for general use yet.

![AgentLord: the command center](docs/screenshots/02-home.png)

## Features at a glance

| | | |
|---|---|---|
| [![Install with AI](docs/screenshots/01-install-interview.png)](docs/SHOWCASE.md#install-with-ai)<br>**Install with AI** | [![Chats](docs/screenshots/04-chat.png)](docs/SHOWCASE.md#a-chat-with-its-threads)<br>**Chats and threads** | [![Interview mode](docs/screenshots/07-interview-picker.png)](docs/SHOWCASE.md#interview-mode)<br>**Interview mode** |
| [![Multiview](docs/screenshots/09-multiview.png)](docs/SHOWCASE.md#multiview)<br>**Multiview** | [![Bots](docs/screenshots/11-settings-bots.png)](docs/SHOWCASE.md#settings-bots)<br>**Bots** | [![Connections](docs/screenshots/12-connections.png)](docs/SHOWCASE.md#settings-connections-and-the-remote-machine)<br>**Connections + remote machine** |
| [![Safety](docs/screenshots/14-safety.png)](docs/SHOWCASE.md#settings-safety)<br>**Worker safety** | [![Phone](docs/screenshots/22-phone-chats.png)](docs/SHOWCASE.md#on-the-phone)<br>**On the phone** | [![Waiting for you](docs/screenshots/08-needs-you.png)](docs/SHOWCASE.md#waiting-for-you)<br>**Waiting for you** |

The full tour, one section per feature: [docs/SHOWCASE.md](docs/SHOWCASE.md). Try it without any setup:
`python3 scripts/demo.py start` (fictional data, its own tmux server and temp folder; `stop` removes everything). Regenerate every screenshot with `python3 scripts/showcase.py`.

## Design principle: Claude-first

The dashboard mainly **shows** what is configured. To change something you tell Claude what you want: a highlighted
"Tell Claude what you want" box (or "Set it up with Claude") starts a worker that interviews you and configures it
through the dashboard's own actions. Manual forms are still there, folded away under "Edit manually" / "Fill in
myself". Today the Safety and Projects pages and the Remote machine card work this way; the other settings pages follow.

## What it does

- Turns messages from Google Chat, Microsoft Teams or Telegram into tasks, each handled by its own Claude Code
  session in tmux (local, or on a remote machine over ssh).
- A web dashboard (installable as an app) to follow every task: chat view, multiview, "Waiting for you",
  interview-mode answers (arrow-key pickers for Claude's questions), voice input and read aloud, slash commands,
  copy/delete, push notifications.
- Workers start in your real project folders (per person, space, keyword or group) with the Claude config folder you
  normally use, so they get that project's CLAUDE.md, memory and earlier sessions (Settings > Projects).
- Worker safety per profile: permission mode (workers ask by default), an optional bubblewrap sandbox, hard limits.
- A knowledge base Claude learns into and reads from, kept separate per workspace.
- Recurring and one-time schedules that run in the same chat.
- Every connector is optional; the dashboard plus local workers run with none of them.

## Install (guided by Claude)

The recommended way: [INSTALL_WITH_AI.md](INSTALL_WITH_AI.md).

```bash
git clone https://github.com/LordMilan/agentlord.git && cd agentlord && claude
```
Then paste: `Read INSTALL_WITH_AI.md and set up AgentLord for me. Interview me first.`
Claude interviews you (which chat apps, where Teams tasks run: this computer or a remote machine over SSH alias / AWS
SSM / Tailscale, safety settings, extras), installs everything, writes only your local config and checks each part.

## Updating

Settings > About shows the installed version and checks for updates once a day (a badge on Settings when there are
some). **Update / install with Claude** updates AgentLord and finishes or repairs the install in one chat, keeping
your config, logins and local changes; **Update now** (folded under it) is a plain pull + restart. From a terminal:
start `claude` in this folder and paste `Update AgentLord and finish setting it up. Follow the "Updating" section of
INSTALL_WITH_AI.md.` What changed per version: [CHANGELOG.md](CHANGELOG.md).

## Quick start (manual)

```bash
git clone https://github.com/LordMilan/agentlord.git && cd agentlord
for f in owner people schedules bot-host; do cp config/$f.example.json config/$f.json; done
cp config/env.example config/env.secret && chmod 600 config/env.secret
python3 dashboard/laptop_server.py        # http://localhost:8899
```

Requirements: Python 3.10+, tmux, Claude Code (logged in). Optional: `cryptography` (push), Node + Chrome
(Teams sign-in), systemd --user units in `deploy/laptop/systemd/`.

Every file under `config/` and what goes in it (secret or not) is described in [config/README.md](config/README.md);
only the `*.example.*` files are tracked. A `./setup` script and adding connections from the dashboard (Settings > Connections > Add) come in later phases.

## Security

- **Allowlist:** only you and the people you add (`config/people.json`, Teams people in `config/workspaces.json`, your
  paired Telegram chat) can start or reach a worker. Anyone else is ignored and logged (`run/access.log`), no reply.
- **Per person:** a `level` (`read-only` / `changes` / `full`) and optional `rules` text, injected into that
  person's worker prompt; they can only make it stricter.
- **Workers ask by default** (Claude Code's normal permission mode; your own tasks: accept edits). Skipping
  permissions only if you pick `bypass` in Settings > Safety (for teammates: only those at level `full`). Optional
  bubblewrap sandbox and hard limits per profile.
- **No login, no worker:** a worker only starts when its Claude config folder is logged in; otherwise the dashboard
  tells you which folder to log in.
- The dashboard listens on 127.0.0.1 only. Secrets live in `config/env.secret` (mode 600) and your own credential
  files; `config/*` except the examples is gitignored. Details: [INSTALL_WITH_AI.md](INSTALL_WITH_AI.md#security-model-read-this-first).

## Contributing

Issues and pull requests are welcome. Before every commit, run the privacy scan; it must report `0 hit(s)`:

```bash
python3 scripts/privacy_scan.py
```

Add a line under `## Unreleased` in [CHANGELOG.md](CHANGELOG.md) for every change in behaviour (and "Update steps"
when an update needs more than a pull + restart).

Never commit real names, ids, hosts or secrets: put them in your own `config/` files (gitignored) and keep examples
fictional.

## License

Apache-2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE).
