#!/bin/bash -l
# Remote (or local) agent for workspace Teams sessions (<prefix><key>, default CLIENT-teams-<key>).
# Install: copy this file, teams-rules.md, teams-settings.json, teams-guard.py and teams-tx.py into $AGENT_DIR on the
# executor host (default ~/agentlord-remote). The bots call it over ssh (executor "remote"; the ssh command comes from
# core/remote.py ssh_base(), set in Settings > Connections > Remote machine) or directly ("local"):
#   remote-agent.sh -s <session> status        -> "running" | "stopped"
#   remote-agent.sh new <session> [cwd]        -> "OK" | "EXISTS"   (starts tmux <session> running "run")
#   remote-agent.sh -s <session> send <base64> -> "OK"              (types the decoded text into the session)
#   remote-agent.sh -s <session> screen        -> last 40 lines of the pane
#   remote-agent.sh run [cwd]                  (inside tmux) Claude with the Teams rules + guard hook
# Env: AGENT_DIR (state dir), AGENT_CWD (default work dir), AGENT_CLAUDE_CONFIG (Claude config dir, default
# $CLAUDE_CONFIG_DIR or ~/.claude), AGENTLORD_OWNER (owner display name used in the rules, default "Owner").
# A new ask in a stopped session starts a fresh conversation; when the dashboard revives an ended ask it touches
# teams-sid/<S>.resume and the saved conversation is resumed instead.
set -u
D=${AGENT_DIR:-$HOME/agentlord-remote}
SELF=$(readlink -f "$0")
SRC=$(dirname "$SELF")
# rules/settings/guard: the copy in $AGENT_DIR wins, else the one next to this script (local executor = repo copy)
pick() { if [ -f "$D/$1" ]; then echo "$D/$1"; else echo "$SRC/$1"; fi; }
SESS=""
if [ "${1:-}" = "-s" ]; then SESS=${2:-}; shift 2; fi
CMD=${1:-}; shift || true
mkdir -p "$D/teams-sid" "$D/teams-out"
# the guard hook in teams-settings.json runs $AGENT_DIR/teams-guard.py: make sure a copy is there (local executor)
for f in teams-guard.py teams-tx.py; do [ -f "$D/$f" ] || { [ -f "$SRC/$f" ] && cp "$SRC/$f" "$D/$f"; }; done
[ -n "${AGENTLORD_OWNER:-}" ] && printf '%s' "$AGENTLORD_OWNER" > "$D/owner-name"

case "$CMD" in
  status)
    if tmux has-session -t "=$SESS" 2>/dev/null; then echo running; else echo stopped; fi ;;
  new)
    S=${1:?session}; CWD=${2:-${AGENT_CWD:-$HOME}}
    if tmux has-session -t "=$S" 2>/dev/null; then echo EXISTS; exit 0; fi
    tmux new-session -d -s "$S" -x 200 -y 50 "AGENT_DIR='$D' bash -l '$SELF' run '$CWD'" && echo OK ;;
  send)
    T=$(printf '%s' "${1:?base64 text}" | base64 -d) || exit 1
    tmux has-session -t "=$SESS" 2>/dev/null || { tmux new-session -d -s "$SESS" -x 200 -y 50 \
      "AGENT_DIR='$D' bash -l '$SELF' run '${AGENT_CWD:-$HOME}'"; sleep 8; }
    tmux send-keys -t "=$SESS" -l -- "$T" && sleep 1 && tmux send-keys -t "=$SESS" Enter && echo OK ;;
  screen)
    tmux capture-pane -p -t "=$SESS" | tail -40 ;;
  run)
    cd "${1:-${AGENT_CWD:-$HOME}}" 2>/dev/null || cd "$HOME"
    export CLAUDE_CONFIG_DIR=${AGENT_CLAUDE_CONFIG:-${CLAUDE_CONFIG_DIR:-$HOME/.claude}} PATH=$HOME/.local/bin:$PATH
    export AGENT_DIR=$D
    OWNER=$(cat "$D/owner-name" 2>/dev/null || echo Owner)
    S=$(tmux display -p '#S' 2>/dev/null); F="$D/teams-sid/$S"
    if [ -f "$F.resume" ] && [ -s "$F" ]; then rm -f "$F.resume"; A=(--resume "$(cat "$F")")
    else rm -f "$F.resume"; U=$(cat /proc/sys/kernel/random/uuid); echo "$U" > "$F"; A=(--session-id "$U"); fi
    RULES=$(sed "s/{OWNER}/$(printf '%s' "$OWNER" | sed 's/[\/&]/\\&/g')/g" "$(pick teams-rules.md)")
    claude --dangerously-skip-permissions "${A[@]}" --settings "$(pick teams-settings.json)" --append-system-prompt "$RULES"
    echo "Claude exited ($?)."
    exec bash -l ;;
  *)
    sed -n '2,13p' "$SELF"; exit 2 ;;
esac
