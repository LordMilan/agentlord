#!/bin/bash
# Claude Code hook -> Telegram, phone only. Usage: tg-hook.sh <notify|stop|fail>
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:$HOME/.local/bin:$PATH"  # sessions can inherit a Termux-only PATH (no jq) -> replies silently dropped (2026-11-09)
# Stop replies are sent only when the prompt came from Telegram (bridge leaves /tmp/tg-pending-<session>).
DIR="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"  # repo root
# Telegram must be paired (TELEGRAM_CHAT_ID in config/env.secret, reorg 2026-12-07; was config.json)
[ -n "$TMUX" ] && grep -q '^TELEGRAM_CHAT_ID=[0-9-]' "$DIR/config/env.secret" 2>/dev/null || exit 0
INPUT=$(cat)
SESSION=$(tmux display-message -p '#S' 2>/dev/null)
PENDING="/tmp/tg-pending-$SESSION"
tg() { python3 "$DIR/scripts/tg_send.py" "[$SESSION]"; }  # Markdown on stdin -> Telegram HTML
# Laptop (2026-12-02, bots moved there): the owner's own tmux Claude sessions must not post to Telegram;
# notify/fail only for sessions a bot is driving (a pending marker, or a chat-orders worker).
if [ ! -d /data/data/com.termux ] && [ "$1" != stop ] && [ ! -f "$PENDING" ] && [ ! -f "/tmp/gc-pending-$SESSION" ]; then
  case "$SESSION" in ORDER-*) ;; *) exit 0 ;; esac
fi

case "$1" in
  notify)
    # Telegram only when the owner is needed: skip the idle "waiting for your input" notice of
    # workers; permission dialogs and real questions still go
    MSG=$(jq -r '.message // ""' <<<"$INPUT")
    case "$SESSION" in ORDER-*|TEAMS-*|CLIENT-*)
      grep -qiE 'permission|approv|confirm' <<<"$MSG" || exit 0 ;; esac
    SCREEN=$(tmux capture-pane -p -t "$SESSION" -S -15 2>/dev/null | sed '/^\s*$/d' | tail -12)
    printf '%s\n```\n%s\n```\n/key 1, /key Enter, /esc, or type a reply\n' \
      "$(jq -r '.message // "needs your input"' <<<"$INPUT")" "$SCREEN" | tg ;;
  stop)
    # Prompt came from Google Chat (gchat-bridge.py): reply there instead
    if [ -f "/tmp/gc-pending-$SESSION" ]; then
      THREAD=$(cat "/tmp/gc-pending-$SESSION")  # Chat thread to reply in (may be empty)
      rm -f "/tmp/gc-pending-$SESSION"
      jq -r '.last_assistant_message // "(done)"' <<<"$INPUT" | python3 "$DIR/core/gchat.py" "$THREAD"
      exit 0
    fi
    [ -f "$PENDING" ] || exit 0
    rm -f "$PENDING"
    jq -r '.last_assistant_message // "(done)"' <<<"$INPUT" | tg ;;
  fail)
    rm -f "$PENDING" "/tmp/gc-pending-$SESSION"
    echo "failed: $(jq -r '.error // .message // "error"' <<<"$INPUT" | cut -c1-500)" | tg ;;
esac
exit 0
