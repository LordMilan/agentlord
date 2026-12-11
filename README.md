# AgentLord

**One dashboard for Claude Code workers that answer your team's messages.**
Developed by [@LordMilan](https://github.com/LordMilan).

> **Status: early extraction (phase 1 of 8).** This repo is being cut out of a working private setup. It starts and
> runs with the example config, but setup is still manual and parts are still specific to the original setup.
> See [docs/ROADMAP.md](docs/ROADMAP.md) for the roadmap. Not ready for general use yet.

![AgentLord Home in the light theme: the bots, live workers, what waits for you, and Autonomy](docs/screenshots/01-home.webp)

**Your teammates ask in Google Chat, Teams or Telegram. A Claude Code worker handles it, and only asks you when it
has to.** Autonomy shows how often that is:

![Autonomy, last 30 days: 78% of asks handled by the bots alone](docs/screenshots/02-autonomy.webp)

[![AgentLord in 15 seconds: an ask answered alone, one that needs you, Autonomy, a stuck prompt answered from the chat](docs/media/agentlord-teaser.webp)](https://lordmilan.github.io/agentlord/)

**[▶ Watch the 70 s promo with sound](https://lordmilan.github.io/agentlord/)**

Every screenshot and the promo come from the built-in demo: fictional people, teams and orders. Try it yourself with
no setup: `python3 scripts/demo.py start` (its own tmux server and temp folder; `stop` removes everything).

## Install in one prompt

Start Claude Code in the cloned folder and paste one line. Claude interviews you in short rounds (arrow-key pickers),
installs what is missing, writes only your local config and tests every part.

| | | |
|---|---|---|
| ![Claude checks the machine, then asks where asks come from](docs/screenshots/03-install-start.webp)<br>**1. Machine check, then where asks come from** | ![The people round: read-only, changes or full](docs/screenshots/04-install-people.webp)<br>**2. Who may ask, and how much** | ![Safety: your own sessions, teammates' sandbox and hard limits](docs/screenshots/05-install-safety.webp)<br>**3. Safety for you and for teammates** |

![Round 6: everything started and verified](docs/screenshots/06-install-done.webp)

## How an ask flows

A teammate writes in Google Chat or Teams. The ask becomes an order with its own Claude Code worker, and you see
every order per person:

![A teammate's asks as order cards](docs/screenshots/07-ask-cards.webp)

What happens next depends on the access that person has and on what Claude knows:

| Answered alone | Needs you | Limited group |
|---|---|---|
| ![The worker reviews a PR and replies in the DM](docs/screenshots/08-story-alone.webp) | ![The worker asks you with a picker](docs/screenshots/09-story-needs-you.webp) | ![A read-only teammate's sandboxed worker answers](docs/screenshots/11-story-limited.webp) |
| The person may ask for it and Claude knows how: it does the work and replies in the thread as you. Nobody waited. | A prod delete by someone at level "changes": the worker asks you. It lands in **For you**; one tap answers it. | A read-only support teammate: the worker runs sandboxed, answers within her rules and changes nothing. |
| | ![Your answer goes to the worker, the reply to the thread](docs/screenshots/10-story-answered.webp) | |
| | Your answer goes to the worker; the result is posted in the teammate's thread. | |

The rules behind it are visible per person (level, prod read / write / release, sandbox, hard limits, what the worker
can reach), and lessons learned from your answers keep the next ask from needing you:

| | |
|---|---|
| ![Who has what access](docs/screenshots/12-access-rules.webp)<br>**Groups & access** | ![A lesson learned from your answer](docs/screenshots/13-knowledge.webp)<br>**Knowledge: lessons learned** |

## Features

| | | |
|---|---|---|
| ![Multiview](docs/screenshots/14-multiview.webp)<br>**Multiview**: every live chat side by side | ![Start progress](docs/screenshots/15-start-progress.webp)<br>**Start progress**: each step of a new worker, with tips | ![A stuck permission prompt answered from the chat](docs/screenshots/16-stuck-screen.webp)<br>**Stuck screens**: answer any prompt from the chat |
| ![Schedules](docs/screenshots/17-schedules.webp)<br>**Schedules**: recurring tasks in the same chat | ![Stats](docs/screenshots/18-stats.webp)<br>**Stats**: alone vs needed you, per person and source | ![Phone](docs/screenshots/27-phone-needs-you.webp)<br>**Phone**: installable app with push |

## Configuration and rules: everything customizable

Every settings page mainly **shows** what is configured. To change something you tell Claude in the
**Configure with Claude** box: it asks if unsure, makes the change through the dashboard's own actions and tells you
what changed. The manual forms are still there, folded away.

| | |
|---|---|
| ![Configure with Claude on the Notifications page](docs/screenshots/19-configure-with-claude.webp)<br>**Configure with Claude** on every page | ![Claude configured worker safety](docs/screenshots/20-claude-configured.webp)<br>**What Claude changed**, as a before/after table |
| ![Safety](docs/screenshots/21-safety.webp)<br>**Safety**: your own sessions (bypass or ask), teammates sandboxed, hard limits | ![Rules and reply style](docs/screenshots/22-reply-styles.webp)<br>**Rules and reply styles** per group and connection |
| ![Connections](docs/screenshots/23-connections.webp)<br>**Connections**: Google Chat, Teams, Telegram, remote machine | ![Notifications](docs/screenshots/24-notifications.webp)<br>**Notifications**: Web Push for Needs you |
| ![Home in the neon theme](docs/screenshots/25-home-neon.webp)<br>**Themes**: light, dimmed, neon | ![About: updates available, Update / install with Claude](docs/screenshots/26-about-update.webp)<br>**About**: Update / install with Claude |

Regenerate every screenshot with `python3 scripts/showcase.py` (it checks each page with the privacy scan first). The
full tour: [docs/SHOWCASE.md](docs/SHOWCASE.md).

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
