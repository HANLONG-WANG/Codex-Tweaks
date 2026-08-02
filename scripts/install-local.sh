#!/usr/bin/env sh
set -eu

if [ "$#" -ne 1 ]; then
  printf '%s\n' "usage: $0 /absolute/path/to/repo-marketplace-root" >&2
  exit 2
fi

MARKETPLACE_ROOT=$1
MARKETPLACE_FILE="$MARKETPLACE_ROOT/.agents/plugins/marketplace.json"
PLUGIN_ROOT="$MARKETPLACE_ROOT/plugins/codex-tweaks"

if [ ! -f "$MARKETPLACE_FILE" ] || [ ! -f "$PLUGIN_ROOT/.codex-plugin/plugin.json" ]; then
  printf '%s\n' 'expected .agents/plugins/marketplace.json and plugins/codex-tweaks/' >&2
  exit 2
fi

codex plugin marketplace add "$MARKETPLACE_ROOT"
codex plugin add codex-tweaks@codex-tweaks-local

printf '%s\n' 'Restart or refresh Codex, start a new session, then review and trust the hook in /hooks.'
