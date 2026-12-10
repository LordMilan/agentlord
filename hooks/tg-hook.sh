#!/bin/bash
# Claude Code hook -> the reply goes back to Google Chat (notes space) or Telegram. Usage: tg-hook.sh <notify|stop|fail>
export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:$HOME/.local/bin:$PATH"  # sessions can inherit a Termux-only PATH (no jq) -> replies silently dropped (2026-11-09)
# Stop replies are sent only when the prompt came from Telegram (bridge leaves /tmp/tg-pending-<session>).
DIR="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"  # repo root
[ -n "$TMUX" ] || exit 0
INPUT=$(cat)
SESSION=$(tmux display-message -p '#S' 2>/dev/null)
PENDING="/tmp/tg-pending-$SESSION"
GCP="$DIR/run/gc-pending-$SESSION"  # set by gchat_bridge.py: the prompt came from the Google Chat notes space
# Telegram is optional: without a pairing (TELEGRAM_CHAT_ID in config/env.secret) only the Google Chat reply runs.
# 2026-12-10: this check used to exit first, so Chat notes replies were lost on installs without Telegram.
# field of the hook JSON (python, not jq: jq is often missing on a fresh machine)
js() { python3 -c 'import json,sys
try: d=json.loads(sys.argv[1] or "{}")
except ValueError: d={}
for k in sys.argv[2].split("|"):
    if d.get(k): print(d[k]); break
else: print(sys.argv[3])' "$INPUT" "$1" "$2"; }
TG_OK=0; grep -q '^TELEGRAM_CHAT_ID=[0-9-]' "$DIR/config/env.secret" 2>/dev/null && TG_OK=1
tg() { [ "$TG_OK" = 1 ] || { cat >/dev/null; return 0; }; python3 "$DIR/scripts/tg_send.py" "[$SESSION]"; }  # Markdown -> Telegram
# Laptop (2026-12-02, bots moved there): the owner's own tmux Claude sessions must not post to Telegram;
# notify/fail only for sessions a bot is driving (a pending marker, or a chat-orders worker).
if [ ! -d /data/data/com.termux ] && [ "$1" != stop ] && [ ! -f "$PENDING" ] && [ ! -f "$GCP" ]; then
  case "$SESSION" in ORDER-*) ;; *) exit 0 ;; esac
fi

case "$1" in
  notify)
    # Telegram only when the owner is needed: skip the idle "waiting for your input" notice of
    # workers; permission dialogs and real questions still go
    MSG=$(js message "")
    case "$SESSION" in ORDER-*|TEAMS-*|CLIENT-*)
      grep -qiE 'permission|approv|confirm' <<<"$MSG" || exit 0 ;; esac
    SCREEN=$(tmux capture-pane -p -t "$SESSION" -S -15 2>/dev/null | sed '/^\s*$/d' | tail -12)
    printf '%s\n```\n%s\n```\n/key 1, /key Enter, /esc, or type a reply\n' \
      "$(js message "needs your input")" "$SCREEN" | tg ;;
  stop)
    # Prompt came from Google Chat (gchat-bridge.py): reply there instead
    if [ -f "$GCP" ]; then
      THREAD=$(cat "$GCP")  # Chat thread to reply in (may be empty)
      rm -f "$GCP"
      js last_assistant_message "(done)" | python3 "$DIR/core/gchat.py" "$THREAD"
      exit 0
    fi
    [ -f "$PENDING" ] || exit 0
    rm -f "$PENDING"
    js last_assistant_message "(done)" | tg ;;
  fail)
    rm -f "$PENDING" "$GCP"
    echo "failed: $(js "error|message" error | cut -c1-500)" | tg ;;
esac
exit 0
