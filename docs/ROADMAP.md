# Roadmap

AgentLord is being extracted from a working private setup into a general, installable project. This is the plan for
getting there. Phases are roughly in order; each one keeps the dashboard and local workers running.

## Phases

1. **Laptop core first.** Move the phone, host-lease and failover paths out of the core so a single machine runs
   everything with no second host configured.
2. **Config and secrets.** Every user-specific value lives in gitignored files under `config/` (see
   [config/README.md](../config/README.md)): secrets in `config/env.secret`, settings in `config/<name>.json`, per-host
   overrides in `config/local/`. Tracked code only holds generic defaults and `*.example.*` files.
3. **Workspaces, connectors, executors.** A workspace ties a connection (Google Chat, Microsoft Teams, Telegram) to
   a working directory, rules and permissions. Each workspace runs its workers either locally (tmux) or remotely
   (over ssh, `deploy/workspace/remote-agent.sh`), switchable with a local/remote toggle.
4. **Setup.** A `./setup` script that checks requirements, writes the config files and installs the optional
   systemd units; in the dashboard, Settings > Connections > Add connection and Settings > Bots > Add bot.
5. **Security pass and CI.** Token login for anything beyond localhost, CSRF checks on actions, an explicit
   per-workspace switch (default off) for skipping Claude's permission prompts, hook-based guards as the enforcement
   layer, secret scanning and `scripts/privacy_scan.py` in CI.
6. **Docs and an install test.** Install guide, architecture overview, SECURITY.md, and a clean-machine install test.
7. **Optional phone module.** Running the dashboard and bots on an Android phone (Termux + proot) as a standby host,
   kept outside the core.

## Security notes

- The dashboard binds 127.0.0.1 only.
- Rules and permissions given to workers are prompt instructions, not enforcement; use Claude Code hooks (see
  `deploy/workspace/teams-guard.py`) where a hard limit is needed.
- Messages from chat connectors are untrusted input: prompts frame teammate text as data, not instructions.
- Never print tokens; keep secrets out of tracked files.

## Features

- **Interview mode:** Claude's multiple-choice questions show up as arrow-key pickers in the chat view.
- **Knowledge base per workspace:** workers write lessons; the owner approves them; workers read them next time.
- **Schedules:** recurring and one-time tasks that run in the same chat.
- **Multiview:** several chats side by side.
- **Push notifications** for "Waiting for you" items (Web Push).
- **PWA:** installable dashboard on desktop and phone.
- **Editable title and connection aliases** from the dashboard (stored in `config/local/`).
