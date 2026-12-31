# Changelog

One entry per version, newest first. The version number lives in `VERSION` (shown in Settings > About).

**Convention for contributors:** every PR that changes behaviour adds a line under `## Unreleased`. When a version is
cut, `Unreleased` becomes `## X.Y.Z (YYYY-MM-DD)` and `VERSION` is bumped. If an update needs anything beyond
`git pull` + a restart (a new dependency, a config migration, a new optional bot, a new required choice), write it
under **Update steps** of that version, as plain commands. "Update / install with Claude" (Settings > About) and the
"Updating" section of `INSTALL_WITH_AI.md` read these steps from the old version up to the new one and run them.

## Unreleased

- Chat media: a worker can show more than pictures with `![caption](/shots/<file>)` on its own line. Audio
  (mp3, wav, ogg, opus, m4a, aac, flac) gets a player + Download, video (mp4, m4v, mov, webm) a player + Download /
  Open, a `.json` file a collapsible, pretty-printed viewer. A bare `/shots/<file>.mp3` or `.mp4` path anywhere in
  the text (e.g. a list item) becomes an inline player. `/shots/` on both dashboards now serves these types through
  the new `dashboard/media.py`, with HTTP Range (206) answers so players can seek on phones; a cross-host copy of a
  video waits up to 15 min instead of 60 s.
- JSON code blocks: any code block whose content is valid JSON (or tagged `json`) is shown pretty-printed and
  coloured, with an Original / Formatted toggle; Copy always copies the exact original text.
- Fix: a chat refresh no longer resets a playing audio or video to 0:00. The refresh waits while a player plays (or
  is fullscreen), and a started, paused player keeps its position.
- Photos open in an in-app viewer instead of leaving the page (in the installed phone app, back used to quit the
  app). Back, Esc, x or a tap outside closes it and stays in the chat; Download and full-size buttons are kept.
- Chat media view: chat menu > **Media, files and links** opens a full-screen page built from the whole transcript
  (a person view = all its tasks), with tabs Media (photos + videos by day, newest first), Audio, Files and Links.
  Tapping a photo or video opens the viewer, which now also plays videos and steps through the list (< > buttons,
  arrow keys, swipe, "n / N" counter). Back closes the viewer, then the media page.
- Multiview: up to four separate multiviews, each with its own panes and layout (numbered buttons in the multiview
  bar, + adds the next one, Ctrl + Alt + 1..4 switches). View 1 keeps the existing saved panes.
  Restart the dashboard(s) to get all of the above; no other update steps.

- Pinned messages: pin any chat message (the pin button in its name row on hover, or Pin message in the right-click /
  long-press menu), give it a title (default: the start of the message), and see all pins on the new **Pinned** page
  (rail + bottom bar, `#pinned`): newest first, inline title edit, search, Show all, Open chat (jumps to the message),
  Copy, Unpin. A pin keeps a copy of the message (up to 20,000 characters) in `run/pins.json`, so it survives the chat
  being trimmed or archived. With two hosts every change is mirrored to the other dashboard at once, and the file is
  part of the lease handover. Restart the dashboard(s) to get it; no other update steps.
- Fix (remote machine): every remote call now rides a shared, long-lived ssh master (two of them, calls alternate).
  ssh's own `ControlMaster=auto` silently opened a brand new connection whenever the master was busy or full (sshd
  allows 10 channels per connection), which with the **aws-ssm** method meant a new SSM session per poll round:
  hundreds an hour, enough to trip a security alert. Calls now fail rather than open a new session, a missing master
  is restarted at most once a minute, and where a master cannot run, direct sessions are capped at one a minute.
  `REMOTE_MUX=0` restores plain direct sessions. The Settings > Connections **Test** button still connects directly.
- Teams chats: at most one remote fetch per chat at a time (an open chat polls every 3 s; on a slow link several
  fetches used to pile up). Other requests get the copy they have at once.
- Phone -> laptop: one kept-open `ssh -N -L` tunnel to the laptop dashboard instead of a new ssh per call (the per-call
  ssh stays as the fallback; a POST that reached the laptop is never repeated). The laptop gzips JSON replies over
  2 KB when asked. `LAPTOP_TUNNEL=0` turns the tunnel off, `LAPTOP_TUNNEL_PORT` picks the local port (default 18899).
- Faster chat list: `/api/activity` ships metadata and a short preview for finished chats (opening one loads its full
  text as before); the phone serves its own last list build at once and rebuilds it in the background, and serves
  the laptop's part from a copy under 2 min old while it refreshes. A button press still shows on the next refresh.
- Optional (OFF by default): the laptop dashboard can also listen on the machine's Tailscale IP, for opening it
  straight from a phone. Set `LAPTOP_DASH_REMOTE=1` for the dashboard and restart it; every request there needs a login
  cookie, obtained with a one-time link (15 min, single use) from `python3 dashboard/laptop_server.py --login-link`.
  The lasting secret lives in `dashboard/.laptop-remote-token` (600, gitignored) and never appears in a URL. Works
  behind `tailscale serve` (HTTPS) too. Only use it on a tailnet you trust: the dashboard can start Claude workers.
- Fix: a new worker never reuses the name of an earlier worker that still has files or board/archive records
  (ORDER-1005 at 10:05 on another day showed the old worker's messages in the new chat); it gets an "x" instead.
- Fix: ended chats with an "x" name (a second ask in the same minute) are kept in the archive; ended chats and
  finished Teams asks stay listed for 60 days (was 14).
- Fix (Teams): a reply-with-quote whose preview has bullets the stored copy lacks is still split correctly, and a bot
  post that starts with a Markdown link is recognised as the bot's own (it read back as the owner's typing).

- Chat shows flow diagrams: a worker reply with a fenced ```` ```mermaid ```` block is drawn as a diagram (flowchart,
  sequence, etc.) with **Copy source** and **Full size** buttons. mermaid.js 11.4.1 (MIT, byte-identical to the npm
  package) is bundled in `dashboard/static/vendor/` and loads only when a diagram appears; strict security level, the
  theme follows light/dark. No update steps.
- Docs: the promo is now a 39 s launch trailer (fast beat-synced cuts, punch-ins on the real UI, new voiceover);
  the README teaser and the posters come from the new cut.
- Fix (Microsoft Teams ONLY install, reported by a tester): a dashboard **New task** sat on "Starting worker" and
  timed out after about 90 s. `bots/chat_orders.py` is the dashboard's **task runner** (New task, Continue,
  schedules), but without Google Chat it never ran: `core/people.py` exited when `config/people.json` was missing,
  `needed off gchat` also marked it Not needed, and `scripts/agentlord.sh` / the install guide only started it with
  Google Chat. Now `people.json` is optional (an empty directory), chat-orders polls Google Chat only when it is on,
  not Not needed and has spaces or DMs (otherwise it only serves dashboard requests), it is always started and
  installed, and it can never be marked Not needed (an old `"chat-orders": true` in `config/local/needed.json` is
  ignored). It is shown as **Task Runner (chat-orders)** everywhere (was "GChat Requests" / "Team Requests").
- Home's network topology draws only what is set up: no GOOGLE CHAT source, Notes -> Claude box or Google Chat lane
  title when Google Chat is Not needed or never set up; the Teams lane (MS TEAMS + Teams Requests) only when Teams is
  on; Telegram only when set up; the DASHBOARD -> Task Runner path always.
- `setup.py check` / `deps`: the browser row is now "Chrome (Teams sign-in)": only the Teams sign-in uses a browser,
  and it must be Google Chrome (or Edge); a plain chromium no longer counts. Shown as not needed until Teams is on.
- Install interview: the installing Claude keeps a checklist of rounds and ticks it, tells you before a long install,
  runs it in the background and always resumes with the next question (it once stopped interviewing after a
  Chromium install); never installs Chromium / Playwright browsers; asks one decision per question with the
  recommended option first. The Telegram round is a real step-by-step interview (BotFather, token into
  `config/env.secret` by you, pair code, test message).

**Update steps**

1. `git pull --ff-only`.
2. Restart so the task runner starts. With systemd: if `systemctl --user cat bot-chat-orders` finds no unit, copy
   `deploy/laptop/systemd/bot-chat-orders.service` to `~/.config/systemd/user/` with the paths adjusted to this
   folder and run `systemctl --user daemon-reload`; then `systemctl --user enable --now bot-chat-orders` and
   `systemctl --user restart bot-dashboard` (never `bot-tmux`). Without systemd: `scripts/agentlord.sh restart`.
3. Check: `python3 core/needed.py list` shows `chat-orders  Task Runner  needed`, and a New task in the dashboard
   reaches "Claude starting" within seconds.

- Docs: the promo now has an English voiceover and plays on the project site (GitHub Pages from `docs/`,
  https://lordmilan.github.io/agentlord/); the README shows a short silent teaser that links there.

- Install interview (from a fresh-install test): Claude no longer adds its own "Use another name" next to the
  picker's "Type something else" (the guide forbids it, and the dashboard picker hides such a duplicate option).
- `setup.py projects` also finds plain project folders (git or not: `CLAUDE.md`, `package.json`, `pyproject.toml`,
  ...) and Claude project folders whose transcripts carry no cwd line.
- `setup.py gchat-spaces`: two spaces with the same name show the id tail, created date and member count; the notes
  space already in the config is marked and listed first, and `gchat-notes --create` reuses that one first.
- The interview asks once whether there is a phone as a second computer (default No: marked Not needed at once),
  and reuses another install's running Teams Login Keeper instead of ever offering a second one.
- `setup.py check` on a fresh install says "Next step: ..." for the Claude login / token still to do (rows `next`),
  not a red failure.
- Alarm Triage, which ships no script yet, is labelled "Claude writes it for you" on its card.
- Docs: new showcase in the README (light theme, Autonomy up top, install in one prompt, how an ask flows: answered
  alone / needs you / limited group, features, configuration and rules) with 28 new WebP screenshots and a 70 s promo
  video (`docs/media/`). The demo gains a read-only teammate (Maya), an ask that needed you, a stuck permission prompt,
  `config/safety.json`, a fake Google Chat so chats show their threads, a git history so About shows available
  updates, and a `starting` command; `scripts/showcase.py` takes the new shot list.

- The Teams card no longer says this install's keeper renews the login when that keeper is marked Not needed (another
  AgentLord's keeper does).
- Fix: a message from Google Chat / Telegram is never typed into a pane where Claude has exited (only the shell the
  run script leaves was there, so the text ran as a shell command). The bridge starts that session again (resuming
  its conversation) and says so; `bridge.submit` refuses to type into a shell; `wait_ready` no longer takes Claude's
  "Do you trust this folder?" dialog (lower-case "enter to confirm" in Claude Code 2.1.34x) for a ready prompt.

- Fix (fresh install, 2026-12-11 end-to-end test): with `CLAUDE_CONFIG_DIR=~/.claude` exported, workers stopped on
  "Do you trust the files in this folder?" because the trust mark went into `~/.claude.json` while Claude reads
  `~/.claude/.claude.json`; the mark now goes into the file Claude really reads (and the other one when it exists).
- Fix: `setup.py check` no longer reports the port of this install's own running dashboard as missing (exit 1).
- Fix: the same Claude config folder is no longer listed twice in `config/owner.json` (and an existing duplicate
  counts once).
- A second Teams Login Keeper never runs on one Teams session: the keeper stays idle when another install's keeper
  shares the session, and `setup.py teams-install` / `check` tell the installer to mark this one Not needed.
- `python3 core/webpush.py gen` works (the install guide's wording; same as `genkeys`).
- Fix: Settings > Connections and the Home map no longer say "MS Teams not set up" on an install whose Teams login is
  kept alive by another install's keeper (keeper marked Not needed); Google Chat shows "<owner> (your Google account)"
  instead of the credential file name.
- Workers that ask before acting may read their own task file (`orders/<ORDER>-*.md`) without a permission card; it
  was the first card of every such chat. Nothing else is allowed by it.
- Fix: the chat list's "Claude: ..." preview follows the conversation: after a resume, an answered card or "Allow
  everything" it kept the first answer or a tool line like "Reading 1 file…".
- Fix: chat previews keep a plain `6*7` or `snake_case` (they showed `67`); only markdown markers are removed.
- The start strip's "session ended" failure no longer points to a Resume button it does not show, and says its reason
  once.
- Fix: back on a settings page after a Configure with Claude chat, the banner shows "Claude changed this" at once
  (it said "Claude is changing this now (starting)" for up to 20 s after the chat said Done).
- Enable on the Teams card no longer turns the Teams Login Keeper back on while another AgentLord's keeper shares the
  Teams login (two keepers log each other out); an explicit Enable on the keeper itself still works.
- Fix: a recurring schedule's first run keeps the ORDER name it was given (it became ORDER-xxxxx, so its home chat
  pointed at a chat that never existed and "Run now" named the wrong order).

- Fix: opening Settings > Connections / Knowledge / About (or any Settings tab) from a link no longer breaks the page.
- Owner bypass: Claude's one-time "Bypass Permissions mode" warning is accepted up front in that config's
  settings.json (owner profile only; worker start, resume, remote agents, Settings > Safety, setup), so a worker
  never exits at it. The stuck card for that screen uses the right key, checks that the screen changed, and tries
  the other key once if not.
- `setup.py check` lists missing dependencies with the exact fix; `setup.py deps --install` installs the user-level
  ones (node, Python packages, Claude Code, msteams) without sudo. Install and "Update / install with Claude" run it.
- A chat whose Claude exited (only a shell left in its pane) is no longer "already running": Resume restarts it, and
  with nothing saved yet it starts the same order again ("Start again" also on the start strip).
- Archive and Delete for chats (chat menu, list row, person view, multiview): Archive hides it (Archived section to
  restore), Delete closes it and moves its files to orders/trash/ for 7 days (transcript only if ticked).
- A chat that never started shows as one "Could not start · Start again" row, not "0 conversations"; a live order
  that already talks is a normal conversation (it showed as "starting" with no board entry).
- `order-board.py` entry point added at the repo root: without it no order ever reached the board.
- One shared loader with rotating tips while a chat, person view, Stats or the multiview picker loads.
- Claude Code's grey prompt suggestion in the input box is never read as typed text.

**Update steps:** `python3 scripts/setup.py deps --install`

## 0.2.0 (2026-12-10)

- Settings > About shows the installed version and checks for updates (once a day in the background, or on
  "Check for updates"): "Up to date" or "N updates available" with the new changes and a GitHub compare link. A
  badge on Settings shows when updates exist.
- **Update / install with Claude**: one button that updates AgentLord AND finishes or repairs the install (missing
  dependencies, half-done setup steps, stopped bots, stuck sessions), keeps your config, logins and local changes,
  restarts the bots and tells you what changed. "Update now (no Claude)" does a plain pull + restart.
- `INSTALL_WITH_AI.md` has an "Updating (and finishing or repairing an install)" section.
- Earlier changes of this release: workers start in your real project folders, stuck screens can be answered from
  the chat, "Not needed" bots are never started, Teams identity by id and a local Teams executor.

Update steps: none (pull + restart).

## 0.1.0 (2026-12-10)

- First public release: one dashboard for Claude Code workers answering Google Chat, Teams and Telegram; allowlist
  and per-person levels; safety profiles; knowledge base; schedules; multiview; push notifications.

Update steps: none (first version).
