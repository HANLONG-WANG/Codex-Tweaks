#!/usr/bin/env sh
set -eu

PLUGIN_ROOT_RESOLVED=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PLUGIN_DATA_TEMP=$(mktemp -d "${TMPDIR:-/tmp}/codex-tweaks-smoke.XXXXXX")
trap 'rm -rf "$PLUGIN_DATA_TEMP"' EXIT HUP INT TERM

OUTPUT=$(
  printf '%s' '{
    "session_id":"test-session",
    "transcript_path":null,
    "cwd":"/tmp",
    "hook_event_name":"Stop",
    "model":"test-model",
    "turn_id":"test-turn",
    "permission_mode":"default",
    "stop_hook_active":false,
    "last_assistant_message":"done"
  }' | PLUGIN_ROOT="$PLUGIN_ROOT_RESOLVED" PLUGIN_DATA="$PLUGIN_DATA_TEMP" "$PLUGIN_ROOT_RESOLVED/bin/codex-tweaks"
)

if [ "$OUTPUT" != '{}' ]; then
  exit 1
fi

EVENT_FILE=$(find "$PLUGIN_DATA_TEMP/logs" -name events.jsonl -type f -print -quit)
test -n "$EVENT_FILE"
python3 -c 'import json,sys; lines=open(sys.argv[1], encoding="utf-8").read().splitlines(); assert len(lines)==1; json.loads(lines[0])' "$EVENT_FILE"
printf '%s\n' 'smoke test passed'
