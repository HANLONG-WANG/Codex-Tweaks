#!/usr/bin/env sh
set -eu

PLUGIN_ROOT_RESOLVED=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$PLUGIN_ROOT_RESOLVED"
export PYTHONDONTWRITEBYTECODE=1
exec python3 -m unittest discover -v
