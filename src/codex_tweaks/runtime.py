"""Per-invocation runtime context."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from codex_tweaks.paths import default_plugin_data, default_plugin_root


@dataclass(frozen=True)
class RuntimeContext:
    """Paths and process facts supplied to one dispatcher invocation."""

    plugin_root: Path
    plugin_data: Path
    pid: int
    environment: Mapping[str, str]

    @classmethod
    def from_environment(cls) -> "RuntimeContext":
        """Build a context from Codex plugin environment variables."""

        root_value = os.environ.get("PLUGIN_ROOT")
        data_value = os.environ.get("PLUGIN_DATA")
        root = Path(root_value).expanduser() if root_value else default_plugin_root()
        data = Path(data_value).expanduser() if data_value else default_plugin_data()
        return cls(
            plugin_root=root.resolve(strict=False),
            plugin_data=data.resolve(strict=False),
            pid=os.getpid(),
            environment=dict(os.environ),
        )
