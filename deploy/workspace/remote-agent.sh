#!/bin/bash -l
# Worker agent for workspace Teams sessions (<prefix><key>, default CLIENT-teams-<key>). Used LOCALLY too: when Teams
# tasks run "On this computer" (the default) the bots run it straight from the repo as deploy/workspace/worker-agent.sh
# (a symlink to this file) and nothing remote is needed. Only for "On a remote machine":
# Install: copy this file, teams-rules.md, teams-settings.json, teams-guard.py and teams-tx.py into $AGENT_DIR on the
# executor host (default ~/agentlord-remote). The bots call it over ssh (executor "remote"; the ssh command comes from
# core/remote.py ssh_base(), set in Settings > Connections > Remote machine) or directly ("local"):
#   remote-agent.sh -s <session> status        -> "running" | "stopped"
#   remote-agent.sh new <session> [cwd]        -> "OK" | "EXISTS"   (starts tmux <session> running "run")
#   remote-agent.sh -s <session> send <base64> -> "OK"              (types the decoded text into the session)
#   remote-agent.sh -s <session> screen        -> last 40 lines of the pane
#   remote-agent.sh login                      -> "LOGIN <dir>" | "NOLOGIN <dir>" (is Claude logged in here?)
#   remote-agent.sh run [cwd]                  (inside tmux) Claude with the Teams rules + guard hook
# Env: AGENT_DIR (state dir), AGENT_CWD (default work dir), AGENT_CLAUDE_CONFIG (Claude config dir, default
# $CLAUDE_CONFIG_DIR or Claude's own default ~/.claude), AGENTLORD_OWNER (owner display name used in the rules,
# default "Owner"), AGENT_PERMISSION (Claude permission mode: default | acceptEdits | plan | bypass; default
# "default" = ask. Only "bypass" adds --dangerously-skip-permissions, and the bots send it only when the owner chose
# bypass for this profile in Settings > Safety and the person's level is "full").
# `new` and `send` refuse to start a session when Claude has no login here (NOLOGIN), so a message never spins up a
# Claude that sits at the sign-in screen.
# A new ask in a stopped session starts a fresh conversation; when the dashboard revives an ended ask it touches
# teams-sid/<S>.resume and the saved conversation is resumed instead.
set -u
D=${AGENT_DIR:-$HOME/agentlord-remote}
SELF=$(readlink -f "$0")
SRC=$(dirname "$SELF")
# rules/settings/guard: the copy in $AGENT_DIR wins, else the one next to this script (local executor = repo copy)
# local executor: a Claude token kept in the repo's config/env.secret (no such file on a remote host: nothing happens)
[ -f "$SRC/../../scripts/claude-env.sh" ] && . "$SRC/../../scripts/claude-env.sh"
pick() { if [ -f "$D/$1" ]; then echo "$D/$1"; else echo "$SRC/$1"; fi; }
SESS=""
if [ "${1:-}" = "-s" ]; then SESS=${2:-}; shift 2; fi
CMD=${1:-}; shift || true
mkdir -p "$D/teams-sid" "$D/teams-out"
# the guard hook in teams-settings.json runs $AGENT_DIR/teams-guard.py: make sure a copy is there (local executor)
for f in teams-guard.py teams-tx.py; do [ -f "$D/$f" ] || { [ -f "$SRC/$f" ] && cp "$SRC/$f" "$D/$f"; }; done
[ -n "${AGENTLORD_OWNER:-}" ] && printf '%s' "$AGENTLORD_OWNER" > "$D/owner-name"
PERM=${AGENT_PERMISSION:-default}
case "$PERM" in default|acceptEdits|plan|bypass) ;; *) PERM=default ;; esac
CC=${AGENT_CLAUDE_CONFIG:-${CLAUDE_CONFIG_DIR:-}}
case "$CC" in *"'"*) echo "bad AGENT_CLAUDE_CONFIG"; exit 1 ;; esac
export PATH=$HOME/.local/bin:$PATH
# the inner command of a new tmux session (tmux does not pass this shell's env on)
inner() { echo "AGENT_DIR='$D' AGENT_PERMISSION='$PERM' AGENT_CLAUDE_CONFIG='$CC' bash -l '$SELF' run '$1'"; }
login_ok() {
  [ -n "${CLAUDE_CODE_OAUTH_TOKEN:-}${ANTHROPIC_API_KEY:-}" ] && return 0
  command -v claude >/dev/null 2>&1 || return 1
  if [ -n "$CC" ]; then out=$(CLAUDE_CONFIG_DIR="$CC" claude auth status --json 2>/dev/null </dev/null)
  else out=$(env -u CLAUDE_CONFIG_DIR claude auth status --json 2>/dev/null </dev/null); fi
  case "$out" in
    *'"loggedIn": true'*|*'"loggedIn":true'*) return 0 ;;
    *'"loggedIn"'*) return 1 ;;
  esac
  # older Claude Code without `auth status`: look for the credentials file
  grep -qs '"accessToken"' "${CC:-$HOME/.claude}/.credentials.json"
}

case "$CMD" in
  status)
    if tmux has-session -t "=$SESS" 2>/dev/null; then echo running; else echo stopped; fi ;;
  new)
    S=${1:?session}; CWD=${2:-${AGENT_CWD:-$HOME}}
    if tmux has-session -t "=$S" 2>/dev/null; then echo EXISTS; exit 0; fi
    login_ok || { echo "NOLOGIN ${CC:-$HOME/.claude}"; exit 3; }
    tmux new-session -d -s "$S" -x 200 -y 50 "$(inner "$CWD")" && echo OK ;;
  login)
    if login_ok; then echo "LOGIN ${CC:-$HOME/.claude}"; else echo "NOLOGIN ${CC:-$HOME/.claude}"; exit 3; fi ;;
  send)
    T=$(printf '%s' "${1:?base64 text}" | base64 -d) || exit 1
    tmux has-session -t "=$SESS" 2>/dev/null || { login_ok || { echo "NOLOGIN ${CC:-$HOME/.claude}"; exit 3; }
      tmux new-session -d -s "$SESS" -x 200 -y 50 "$(inner "${AGENT_CWD:-$HOME}")"; sleep 8; }
    # pane targets need "=<session>:" (exact session, its current window); a bare "=<session>" is only valid for
    # session commands and tmux 3.2 answers "can't find pane" (local Teams workers never got their ask, 2026-12-10)
    tmux send-keys -t "=$SESS:" -l -- "$T" && sleep 1 && tmux send-keys -t "=$SESS:" Enter && echo OK ;;
  screen)
    tmux capture-pane -p -t "=$SESS:" | tail -40 ;;
  run)
    cd "${1:-${AGENT_CWD:-$HOME}}" 2>/dev/null || cd "$HOME"
    # only export a config dir that was chosen: exporting ~/.claude itself makes Claude look for another login
    if [ -n "$CC" ]; then export CLAUDE_CONFIG_DIR=$CC; else unset CLAUDE_CONFIG_DIR; fi
    export AGENT_DIR=$D
    OWNER=$(cat "$D/owner-name" 2>/dev/null || echo Owner)
    S=$(tmux display -p '#S' 2>/dev/null); F="$D/teams-sid/$S"
    if [ -f "$F.resume" ] && [ -s "$F" ]; then rm -f "$F.resume"; A=(--resume "$(cat "$F")")
    else rm -f "$F.resume"; U=$(cat /proc/sys/kernel/random/uuid); echo "$U" > "$F"; A=(--session-id "$U"); fi
    RULES=$(sed "s/{OWNER}/$(printf '%s' "$OWNER" | sed 's/[\/&]/\\&/g')/g" "$(pick teams-rules.md)")
    if [ "$PERM" = bypass ]; then P=(--dangerously-skip-permissions); else P=(--permission-mode "$PERM"); fi
    # the reply folder, absolute: writing reply files there must never need a permission prompt (nobody is at this
    # keyboard; a "~/..." path in a shell command made Claude ask, 2026-12-10), so allow Write/Edit there only
    OUTD=$(cd "$D/teams-out" && pwd)
    # nobody is at this keyboard: pre-accept "Do you trust this folder?" for THIS folder and the reply folder only.
    # The reply folder is passed with --add-dir, and Claude asks "Adding a new directory ... trust it?" for an
    # untrusted one at start (fresh install, 2026-12-10)
    TJ="${CLAUDE_CONFIG_DIR:+$CLAUDE_CONFIG_DIR/.claude.json}"; TJ="${TJ:-$HOME/.claude.json}"
    python3 - "$TJ" "$PWD" "$OUTD" <<'PY' 2>/dev/null || true
import json, os, sys, tempfile
f = sys.argv[1]
j = json.load(open(f)) if os.path.exists(f) else {}
changed = False
for d in sys.argv[2:]:
    p = j.setdefault("projects", {}).setdefault(d, {})
    if not p.get("hasTrustDialogAccepted"):
        p["hasTrustDialogAccepted"] = changed = True
if changed:
    fd, t = tempfile.mkstemp(dir=os.path.dirname(f) or "."); os.write(fd, json.dumps(j, indent=2).encode()); os.close(fd)
    os.replace(t, f)
PY
    # bypass is only sent when the owner chose it (Settings > Safety): pre-accept Claude's one-time "Bypass Permissions
    # mode" warning in this config dir, else the worker exits at its default "No, exit" (2026-12-10). Same key Claude
    # writes on "Yes, I accept"; other settings kept, atomic rename.
    if [ "$PERM" = bypass ]; then
      python3 - "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/settings.json" <<'PY' 2>/dev/null || true
import json, os, sys, tempfile
f = sys.argv[1]
j = json.load(open(f)) if os.path.exists(f) and os.path.getsize(f) else {}
if isinstance(j, dict) and j.get("skipDangerousModePermissionPrompt") is not True:
    j["skipDangerousModePermissionPrompt"] = True
    os.makedirs(os.path.dirname(f), exist_ok=True)
    fd, t = tempfile.mkstemp(dir=os.path.dirname(f)); os.write(fd, (json.dumps(j, indent=2) + "\n").encode()); os.close(fd)
    if os.path.exists(f):
        os.chmod(t, os.stat(f).st_mode & 0o777)
    os.replace(t, f)
PY
    fi
    RULES="$RULES

Reply files (the .md / .need / .done / .lesson / .schedule files named in each message) go in $OUTD. Create them
with the Write tool at that absolute path, never with shell commands."
    W=(--add-dir "$OUTD" --allowedTools "Write(/$OUTD/**)" "Edit(/$OUTD/**)")
    claude "${P[@]}" "${A[@]}" "${W[@]}" --settings "$(pick teams-settings.json)" --append-system-prompt "$RULES"
    echo "Claude exited ($?)."
    exec bash -l ;;
  *)
    sed -n '2,20p' "$SELF"; exit 2 ;;
esac
