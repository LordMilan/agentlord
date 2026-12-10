# config/

Everything specific to you lives here, in files that git ignores. Only `*.example.*` files (and this README) are
tracked: copy an example, drop `.example`, and edit the copy. Tracked code holds only generic defaults (owner
"Owner", timezone "UTC", aliases WORK / CLIENT / ME).

| File | Secret? | What goes in it |
|---|---|---|
| `env.secret` (from `env.example`) | **yes**, mode 600 | `KEY=value` lines: bot tokens, pair codes, chat ids, VAPID keys, client secrets. Read with `core/config.py get()`; an environment variable of the same name wins. |
| `owner.json` | no | `name` (your display name, also the label of your own messages), `timezone` (IANA, e.g. `Europe/Berlin`), `claude_config_dirs` (Claude Code config dirs workers may use; account 1 = first; empty = the bot process's `CLAUDE_CONFIG_DIR`, else `~/.claude`). Set it: services do not inherit your terminal's environment. A worker only starts when its dir is logged in (`python3 core/claude_login.py` shows each dir). |
| `people.json` | no (personal data) | `owner` (your Chat user id, Google OAuth file path, notes space name), `people` (teammates: name, chat user id, DM space; optional `level` `read-only`/`changes`/`full` and `rules` text) = **the Google Chat allowlist**: nobody else reaches a worker, `chat_orders` (watched spaces, senders, DMs, `notes_space`, `ignore_words`). |
| `workspaces.json` | no | Workspaces (`work`, `client`, `me`, ...): label, connection, working dir, executor `local` or `remote` (+ `remote.host`, `remote.dir`), `session_prefix`, `envs`, `people` (Teams: **the allowlist**, match by `email`/`id` or exact `name`; optional `level` and `rules` per person), `permissions.groups` (seed for the permission switches), `pr_link`, rules; named owner `sessions` (`cwd`, `account`, `alias`, `route_words`). |
| `workdirs.json` (from `workdirs.example.json`) | no | **Where workers start**: `default` {`cwd`, `config_dir`} and `routes` (each with `person`, `space`, `keywords` and/or `workspace`, plus `cwd`, optional `config_dir`, `label`). A worker in your real project folder with your usual Claude config folder uses that project's `CLAUDE.md`, memory and earlier sessions. Written by `python3 scripts/setup.py workdir ...` (install interview, "Your projects") or Claude from Settings > Projects; read by `core/workdirs.py`. Per computer. |
| `rules/<workspace>.md` (from `rules/example.md`) | no | Long worker rule texts for a workspace (used when `workspaces.json` has no inline `rules`). |
| `connections.json` | no | Per connector (`gchat`, `teams`, `telegram`): `alias`, `workspace`, `poll_s`, `enabled` (Teams also `account`, the sign-in email). Read by `core/conns.py`. |
| `brand.json` | no | Dashboard `title`, `sub`, `short`. |
| `schedules.json` | no | Recurring tasks (time in your timezone). |
| `safety.json` (optional) | no | Worker safety per profile (`owner`, `teammate`, `remote`): `permission` (`default` = ask, `acceptEdits`, `plan`, `bypass`), `sandbox` (bubblewrap) + `folders` (`rw`, `ro`, `hidden`), `limits` (regex rules checked by `core/guard.py`), `gate_minutes`. Defaults: workers **ask permission** (teammate + remote `default`, owner `acceptEdits`), no sandbox, no limits. Edit it in Settings > Safety (written to `local/safety.json`). |
| `remote.json` (optional) | no | The remote machine for the client workspace (Settings > Connections > Remote machine): `method` (`ssh` default, `ssh-alias`, `aws-ssm`), `host`, `user`, key **path**, `port`, `dir`, optional `claude_config_dir` (Claude config folder there; empty = its default), optional AWS WorkSpace wake. Empty = not configured. |
| `bot-host.json` | no | Host lease / failover / sync options, `peers` (how to reach the other host; optional phone module), `instr_logs`. Single machine: keep the example. |
| `local/needed.json` | per host | Connectors / bots marked **Not needed** (`{"not_needed": {"telegram": true}}`): grey in the dashboard, never counted as a problem, their services kept off. Set with the Not needed / Enable buttons or `python3 core/needed.py off|on <id>`. |
| `local/<name>.json` | per host | Overrides deep-merged over `<name>.json`. Everything the dashboard creates or edits (connections, aliases, title, people, rules, schedules, switches) is written here, never to a tracked file. |

Runtime files the bots write (state, logs, `orders/`, `run/` incl. `run/access.log` = ignored messages from people you did not add and `run/claude-login-needs.json`, `chat-orders-perms.json`, `dashboard/.dash-token`) are gitignored at the repo root.

Never commit anything in this folder except the examples. Run `python3 scripts/privacy_scan.py` before pushing.
