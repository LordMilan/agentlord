#!/bin/bash
# Pre-accept Claude Code's "Do you trust this folder?" prompt so sessions started remotely
# (Telegram, Google Chat, Termux aliases) never hang on it.
# Marks $HOME (Claude treats subfolders of a trusted folder as trusted) plus any extra
# folders given as arguments, in every Claude config on this machine. Safe to re-run.
# Usage: trust-folders.sh [extra-folder ...]
set -e
dirs=("$HOME" "$@")
for cfg in "$HOME"/.claude*/.claude.json "$HOME"/.claude.json; do
  [ -f "$cfg" ] || continue
  tmp=$(mktemp "$cfg.XXXX")
  jq --args '.projects = (.projects // {}) | reduce $ARGS.positional[] as $d (.;
      .projects[$d] = ((.projects[$d] // {}) + {hasTrustDialogAccepted: true}))' "${dirs[@]}" < "$cfg" > "$tmp"
  mv "$tmp" "$cfg"
  echo "trusted ${dirs[*]} in $cfg"
done
