#!/bin/bash
# Start / stop AgentLord without systemd (macOS, WSL without systemd, a container, a quick try):
#   scripts/agentlord.sh start     dashboard + task runner (chat-orders) + the bots of every connector that is on
#   scripts/agentlord.sh stop      stops what this script started (pid files in run/pids/)
#   scripts/agentlord.sh status    what runs, with the log of each in run/<name>.out
#   scripts/agentlord.sh restart
#   ... start --port 8975         dashboard on another port (remembered in run/dash-port for later starts)
# Env: DASH_PORT (dashboard port, default 8899). A Claude token in config/env.secret (CLAUDE_CODE_OAUTH_TOKEN) is
# loaded by the bots themselves (core/config.py) and by every worker (scripts/claude-env.sh); it is never printed.
# With systemd --user units installed (deploy/laptop/systemd), use systemctl instead: this script refuses to start
# a second copy next to them.
set -u
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
cd "$ROOT" || exit 1
P="$ROOT/run/pids"; mkdir -p "$P"
CMD=${1:-}; shift || true
if [ "${1:-}" = "--port" ] && [ -n "${2:-}" ]; then
  case "$2" in *[!0-9]*) echo "bad port"; exit 2 ;; esac
  echo "$2" >"$ROOT/run/dash-port"
fi
[ -z "${DASH_PORT:-}" ] && [ -f "$ROOT/run/dash-port" ] && DASH_PORT=$(cat "$ROOT/run/dash-port")
[ -n "${DASH_PORT:-}" ] && export DASH_PORT

wanted() {  # name script, one per line: dashboard + task runner + the bots of the connectors that are on, minus Not needed
  echo "dashboard dashboard/laptop_server.py"
  python3 - <<'PY'
import sys
sys.path.insert(0, "core")
import conns
try:
    import needed
    off = needed.off
except Exception:
    off = lambda _n: False
on = {k for k, v in conns.all().items() if v.get("enabled")}
# chat-orders is the dashboard's task runner (New task / Continue / schedules): always started. It also watches
# Google Chat only when that is set up (2026-12-11: a Teams-only install never started it, so dashboard tasks hung).
want = [("chat-orders", "bots/chat_orders.py")]
if "gchat" in on:
    want += [("gchat-bridge", "bots/gchat_bridge.py")]
if "teams" in on:
    want += [("teams-requests", "bots/teams_mediator.py"), ("teams-keeper", "bots/teams_keeper.py")]
if "telegram" in on:
    want += [("telegram", "bots/telegram_bridge.py")]
want += [("scheduler", "bots/scheduler.py")]
for name, script in want:
    if not off(name):  # marked Not needed (core/needed.py): never started, e.g. a Teams login keeper run elsewhere
        print(name, script)
PY
}

alive() {  # pid file -> running and really that script (never trust a stale pid)
  local pid
  pid=$(cat "$P/$1.pid" 2>/dev/null) || return 1
  [ -n "$pid" ] && ps -p "$pid" -o args= 2>/dev/null | grep -qF "$2"
}

start() {
  if command -v systemctl >/dev/null 2>&1 && systemctl --user is-active --quiet bot-dashboard 2>/dev/null; then
    echo "AgentLord runs as systemd --user services here: use systemctl --user (status|restart) bot-*"; exit 1
  fi
  tmux has-session -t KEEPER 2>/dev/null || tmux new-session -d -s KEEPER "sleep infinity"  # keeps the tmux server up
  wanted | while read -r name script; do
    [ -f "$script" ] || continue
    if alive "$name" "$script"; then echo "  $name: already running"; continue; fi
    nohup python3 "$script" >>"run/$name.out" 2>&1 </dev/null &
    echo $! >"$P/$name.pid"
    echo "  $name: started (log run/$name.out)"
  done
  echo "Dashboard: http://localhost:${DASH_PORT:-8899}"
}

stop() {
  for f in "$P"/*.pid; do
    [ -f "$f" ] || continue
    name=$(basename "$f" .pid); pid=$(cat "$f")
    script=$(wanted | awk -v n="$name" '$1==n{print $2}')
    if [ -n "$script" ] && alive "$name" "$script"; then kill "$pid" && echo "  $name: stopped"; fi
    rm -f "$f"
  done
}

status() {
  wanted | while read -r name script; do
    if alive "$name" "$script"; then echo "  $name: running (pid $(cat "$P/$name.pid"))"; else echo "  $name: stopped"; fi
  done
}

case "$CMD" in
  start) start ;;
  stop) stop ;;
  restart) stop; sleep 1; start ;;
  status) status ;;
  *) sed -n '2,10p' "$0"; exit 2 ;;
esac
