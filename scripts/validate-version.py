#!/usr/bin/env python3
"""Verify that required metadata copies match the canonical runtime version."""

from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "src"))

from codex_tweaks import __version__


def main() -> int:
    """Return nonzero if any required version-bearing file has drifted."""

    manifest = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
    errors: list[str] = []
    if manifest.get("version") != __version__:
        errors.append("plugin.json version does not match codex_tweaks.__version__")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    if f"## {__version__} " not in changelog:
        errors.append("CHANGELOG.md has no canonical version heading")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    if f"`{__version__}`" not in readme:
        errors.append("README.md has no canonical version marker")
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
