# AgentLord feature tour

Every screenshot here was taken from the built-in demo (`python3 scripts/demo.py start`); regenerate the whole set
with `python3 scripts/showcase.py` (`python3 scripts/demo.py starting` adds a chat that is still starting). The demo runs on invented
data only: the people (Alex Morgan as the owner; Ada Park, Sam Rivera, Lee Chen, Priya Nair, Maya Ortiz), the workspaces (WORK, CLIENT, ME), the repos
(acme-api, acme-web, billing-svc) and every message are made up. It runs in its own temp folder with its own tmux
server, so it cannot see a real setup.

**Design principle: Claude-first.** Every settings page mainly shows what is configured; a highlighted "Tell Claude
what you want" box starts a Claude worker that interviews you and makes the change through the dashboard's own
actions, and the manual forms are folded away. Safety and the Remote machine card already work this way.

The sections follow the order a new user meets them.

- [Install with AI](#install-with-ai)
- [Home: the command center](#home-the-command-center)
- [Chats](#chats)
- [A chat with its threads](#a-chat-with-its-threads)
- [People: Timeline and Tasks](#people-timeline-and-tasks)
- [Interview mode](#interview-mode)
- [Waiting for you](#waiting-for-you)
- [Multiview](#multiview)
- [New task (with voice)](#new-task-with-voice)
- [Setting things up with Claude](#setting-things-up-with-claude)
- [Settings: Bots](#settings-bots)
- [Settings: Connections and the remote machine](#settings-connections-and-the-remote-machine)
- [Settings: Projects (where workers start)](#settings-projects-where-workers-start)
- [Settings: Safety](#settings-safety)
- [Settings: Groups and access](#settings-groups-and-access)
- [Settings: Scheduled](#settings-scheduled)
- [Settings: Knowledge](#settings-knowledge)
- [Settings: Notifications](#settings-notifications)
- [Settings: Look and keys](#settings-look-and-keys)
- [Settings: About](#settings-about)
- [On the phone](#on-the-phone)

## Install with AI

You do not read setup docs. Start Claude Code in the cloned folder and paste one line; Claude interviews you in small
rounds (arrow-key pickers), installs what is missing and writes only your local, gitignored config. See
[INSTALL_WITH_AI.md](../INSTALL_WITH_AI.md).

![Claude checks the machine, then asks where asks come from](screenshots/03-install-start.webp)

![The people round](screenshots/04-install-people.webp)

![The safety round](screenshots/05-install-safety.webp)

![Round 6: everything started and verified](screenshots/06-install-done.webp)

## Home: the command center

One look at everything: which computer runs the bots, the bots and their links, live workers, what waits for you, and
an attention radar that puts the things needing a human in the middle.

![Home](screenshots/01-home.webp)

Autonomy, the share of asks the bots handled alone:

![Autonomy](screenshots/02-autonomy.webp)

## Chats

Every task is a chat: a teammate's ask from Google Chat or Teams, your own task, or a scheduled run. Filters for
"Waiting for you", "Working" and "Done"; one row per person or per task.

## A chat with its threads

The worker's Claude Code transcript and the chat thread merged into one conversation, with tool calls folded. Reply
to Claude, or post in the teammate's chat as yourself. Right-click (long-press) a message to copy it or have it read
aloud.

Each ask takes one of three paths, depending on the person's access and on what Claude knows.

**Answered alone:**

![Answered alone](screenshots/08-story-alone.webp)

**Needs you, then your answer lands in the thread:**

![Needs you](screenshots/09-story-needs-you.webp)

![Answered](screenshots/10-story-answered.webp)

**Limited group (read-only, sandboxed):**

![Limited group](screenshots/11-story-limited.webp)

## People: Timeline and Tasks

Click a teammate to see all their asks as threads (Timeline) or as a task list (Tasks), each with its own reply box.

![A person's asks as order cards](screenshots/07-ask-cards.webp)

## Interview mode

When Claude asks a question with options (AskUserQuestion), the dashboard shows it as a picker: tap an option or
type your own answer, no terminal needed.

![Interview picker](screenshots/09-story-needs-you.webp)

## Waiting for you

Only what needs you: questions, permission prompts and asks waiting on your answer. "Clear" remembers the question
itself, so the same question never comes back.

![A stuck permission prompt, answered from the chat](screenshots/16-stuck-screen.webp)

## Multiview

Up to four chats side by side, each a full live chat with its own composer. Keys switch panes.

![Multiview](screenshots/14-multiview.webp)

## New task (with voice)

Start a worker with your own task. The mic inside the box turns speech into text (browser speech recognition); you
check it and press Start: nothing is sent by voice alone.

A new worker shows each start step, with tips while it loads:

![Start progress](screenshots/15-start-progress.webp)

## Setting things up with Claude

Settings are changed by talking to Claude. Each of these is a finished setup chat: Claude asks with the picker
(SSH alias, AWS SSM or Tailscale), does the work, saves through the dashboard's own actions and tests the result.

![Configure with Claude](screenshots/19-configure-with-claude.webp)

![What Claude changed](screenshots/20-claude-configured.webp)

## Settings: Bots

Each bot as a card with its status, uptime and actions, grouped by workspace. A "Needs attention" block lists only
the ones that are not running, with Start and Logs right there. A bot you do not use is marked **Not needed**
(grey chip, an Enable button to undo); it is never started and never counted as a problem. A bot whose chat app is
not set up yet shows grey "not set up", never red.

## Settings: Connections and the remote machine

Google Chat, Microsoft Teams and Telegram, each with an editable alias (the short label on chats and badges) and a
poll interval. The Remote machine card says in one line how client workers are reached; "Set it up with Claude"
starts a worker that interviews you and does the setup, "Fill in myself" opens the form (SSH / Tailscale, an ssh
alias or AWS SSM, optional AWS WorkSpace wake-up). A connector you have not set up shows grey "Not set up" with
"Set it up with Claude"; one you do not want can be marked "Not needed" (its bots stay off) and enabled again later.

![Connections](screenshots/23-connections.webp)

## Settings: Projects (where workers start)

Who starts where: per person, space, keyword or group, the project folder a worker starts in and the Claude config
folder it uses, so it picks up that project's `CLAUDE.md`, its memory and its earlier sessions (resume / continue work
there). Badges show what Claude already knows in each folder and whether the config folder is logged in. The install
interview fills it in ("Your projects": your git repos and folders with Claude history are offered as choices); to
change it, tell Claude in the highlighted box. Manual editing is just Remove.

## Settings: Safety

How workers run, per profile (you, teammates, the remote machine): permission mode, a bubblewrap sandbox with
read-write / read-only / hidden folders, and hard limits (regex rules a hook checks before every command or file
write). By default workers **ask permission**: teammates and the remote machine in Ask mode, your own sessions in
Accept edits.

![Safety](screenshots/21-safety.webp)

## Settings: Groups and access

A group is a set of people and chat spaces with the rules their workers follow. Access shows, read from the live
config, what a worker can reach and which limits are instructions rather than technical restrictions.

![Who has what access](screenshots/12-access-rules.webp)

![Workspace rules and reply style](screenshots/22-reply-styles.webp)

## Settings: Scheduled

Recurring and one-time tasks that run in the same chat every time, with Run now and pause.

![Scheduled](screenshots/17-schedules.webp)

## Settings: Knowledge

A knowledge base Claude learns into and reads from, kept separate per workspace.

![Knowledge](screenshots/13-knowledge.webp)

## Settings: Notifications

Web push to the installed app when something needs you, one per new ask, never for cleared items.

![Notifications](screenshots/24-notifications.webp)

## Settings: Look and keys

Themes (dimmed, light, neon terminal, auto) and keyboard shortcuts.

![Home in the neon theme](screenshots/25-home-neon.webp)

## Settings: About

Updates: the installed version, "Up to date" or "N updates available" with the new changes and a GitHub compare
link (checked once a day; a badge on Settings when updates exist). **Update / install with Claude** updates AND
finishes or repairs the install in one chat; "Update now (no Claude)" is a plain pull + restart.

![About: updates available](screenshots/26-about-update.webp)

<p>
</p>

Rename the dashboard (title, subtitle, app name); it is "AgentLord" by default.

## On the phone

The same dashboard as an installable app: the list is home, a chat opens full screen.

<p>
<img src="screenshots/28-phone-home.webp" width="250" alt="Phone: home">
<img src="screenshots/27-phone-needs-you.webp" width="250" alt="Phone: waiting for you">
</p>
