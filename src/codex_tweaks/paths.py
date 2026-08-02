"""Safe path derivation for plugin-owned files."""

from __future__ import annotations

import os
from pathlib import Path


def default_plugin_root() -> Path:
    """Return the plugin root inferred from this source tree."""

    return Path(__file__).resolve().parents[2]


def default_plugin_data() -> Path:
    """Return the platform-neutral local state fallback used outside Codex."""

    xdg_state = os.environ.get("XDG_STATE_HOME")
    if xdg_state:
        return Path(xdg_state).expanduser() / "codex-tweaks"
    return Path.home() / ".local" / "state" / "codex-tweaks"


def ensure_private_directory(path: Path) -> None:
    """Create a directory and request owner-only permissions where supported."""

    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        path.chmod(0o700)
    except OSError:
        pass


def is_within(path: Path, root: Path) -> bool:
    """Return whether a lexical path resolves beneath the requested root."""

    try:
        path.resolve(strict=False).relative_to(root.resolve(strict=False))
    except (OSError, ValueError):
        return False
    return True
