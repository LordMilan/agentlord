# Changelog

One entry per version, newest first. The version number lives in `VERSION` (shown in Settings > About).

**Convention for contributors:** every PR that changes behaviour adds a line under `## Unreleased`. When a version is
cut, `Unreleased` becomes `## X.Y.Z (YYYY-MM-DD)` and `VERSION` is bumped. If an update needs anything beyond
`git pull` + a restart (a new dependency, a config migration, a new optional bot, a new required choice), write it
under **Update steps** of that version, as plain commands. "Update / install with Claude" (Settings > About) and the
"Updating" section of `INSTALL_WITH_AI.md` read these steps from the old version up to the new one and run them.

## Unreleased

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
