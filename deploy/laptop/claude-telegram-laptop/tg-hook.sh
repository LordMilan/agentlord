#!/bin/bash
# Laptop LAPTOP session hook -> Telegram through the phone (bridge.py "laptop" trigger).
# Usage: tg-hook.sh <notify|stop|fail>. Only acts inside tmux session LAPTOP, and only while the
# prompt came from Telegram (laptop-session submit leaves /tmp/tg-pending-LAPTOP).
[ -n "$TMUX" ] || exit 0
SESSION=$(tmux display-message -p '#S' 2>/dev/null)
[ "$SESSION" = "LAPTOP" ] || exit 0
PENDING="/tmp/tg-pending-$SESSION"
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
LOG="$HERE/hook.log"
INPUT=$(cat)
case "$1" in
  notify)
    [ -f "$PENDING" ] || exit 0
    SCREEN=$(tmux capture-pane -p -t "$SESSION" -S -15 2>/dev/null | sed '/^\s*$/d' | tail -12)
    MSG=$(printf '%s\n```\n%s\n```\n/key 1, /key Enter, /esc, or reply to this\n' \
      "$(jq -r '.message // "needs your input"' <<<"$INPUT")" "$SCREEN") ;;
  stop)
    [ -f "$PENDING" ] || exit 0
    rm -f "$PENDING"
    MSG=$(jq -r '.last_assistant_message // "(done)"' <<<"$INPUT") ;;
  fail)
    [ -f "$PENDING" ] || exit 0
    rm -f "$PENDING"
    MSG="failed: $(jq -r '.error // .message // "error"' <<<"$INPUT" | cut -c1-500)" ;;
  *) exit 0 ;;
esac
# Send in the background with retries so a slow phone link never blocks Claude
( for i in 1 2 3; do
    if printf '%s\n' "$MSG" | "$HERE/tgsend" --prefix "[$SESSION]" >>"$LOG" 2>&1; then
      echo "$(date -u +%FT%TZ) sent $1 (${#MSG} chars)" >>"$LOG"; exit 0
    fi
    echo "$(date -u +%FT%TZ) send $1 failed, try $i" >>"$LOG"; sleep $((i * 20))
  done ) </dev/null >/dev/null 2>&1 &
disown
exit 0
