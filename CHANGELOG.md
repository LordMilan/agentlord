# Changelog

One entry per version, newest first. The version number lives in `VERSION` (shown in Settings > About).

**Convention for contributors:** every PR that changes behaviour adds a line under `## Unreleased`. When a version is
cut, `Unreleased` becomes `## X.Y.Z (YYYY-MM-DD)` and `VERSION` is bumped. If an update needs anything beyond
`git pull` + a restart (a new dependency, a config migration, a new optional bot, a new required choice), write it
under **Update steps** of that version, as plain commands. "Update / install with Claude" (Settings > About) and the
"Updating" section of `INSTALL_WITH_AI.md` read these steps from the old version up to the new one and run them.

## Unreleased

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
