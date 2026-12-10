# Sourced by worker launch scripts (core/bridge.py, bots/chat_orders.py, deploy/workspace/remote-agent.sh).
# A long-lived Claude login made with `claude setup-token` can live in config/env.secret as
# CLAUDE_CODE_OAUTH_TOKEN=... (or ANTHROPIC_API_KEY=...). tmux does not pass the bot's environment to a new
# session, so each worker exports it here, from the file, without ever printing it. A value already in the
# environment wins. No file or no key: nothing happens (the normal `claude` /login in the config dir is used).
_al_f="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." 2>/dev/null && pwd)/config/env.secret"
if [ -r "$_al_f" ]; then
  for _al_k in CLAUDE_CODE_OAUTH_TOKEN ANTHROPIC_API_KEY; do
    if [ -z "${!_al_k:-}" ]; then
      _al_v=$(sed -n "s/^$_al_k=//p" "$_al_f" | tail -n 1 | sed "s/^[\"']//; s/[\"']\$//")
      [ -n "$_al_v" ] && export "$_al_k=$_al_v"
    fi
  done
fi
unset _al_f _al_k _al_v
