"""Compaction lifecycle handlers."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from types import MappingProxyType

from codex_tweaks.contracts import HookEvent
from codex_tweaks.errors import LockUnavailable
from codex_tweaks.event_log import CrossProcessLock
from codex_tweaks.handlers.base import HandlerResult
from codex_tweaks.paths import ensure_private_directory, is_within
from codex_tweaks.runtime import RuntimeContext


def _session_state_path(event: HookEvent, runtime: RuntimeContext) -> Path | None:
    if not event.session_id:
        return None
    session_hash = hashlib.sha256(event.session_id.encode("utf-8")).hexdigest()
    directory = runtime.plugin_data / "state" / "sessions"
    if not is_within(directory, runtime.plugin_data):
        raise ValueError("session state path escaped PLUGIN_DATA")
    ensure_private_directory(directory)
    return directory / f"{session_hash}.json"


def _read_compact_count(path: Path) -> int:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return 0
    count = value.get("compact_count") if isinstance(value, dict) else None
    return count if isinstance(count, int) and not isinstance(count, bool) and count >= 0 else 0


def _write_compact_count(path: Path, count: int) -> None:
    descriptor, temporary_name = tempfile.mkstemp(prefix=".compact-", suffix=".tmp", dir=path.parent)
    temporary_path = Path(temporary_name)
    try:
        try:
            os.fchmod(descriptor, 0o600)
        except OSError:
            pass
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump({"compact_count": count}, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def _increment_compact_count(event: HookEvent, runtime: RuntimeContext) -> int | None:
    path = _session_state_path(event, runtime)
    if path is None:
        return None
    with CrossProcessLock(path.with_suffix(".lock"), timeout_seconds=0.1):
        count = _read_compact_count(path) + 1
        _write_compact_count(path, count)
        return count


def handle_pre_compact(event: HookEvent, runtime: RuntimeContext) -> HandlerResult:
    """Record the compaction trigger without blocking compaction."""

    del runtime
    return HandlerResult(summary=MappingProxyType({"trigger": event.string("trigger")}))


def handle_post_compact(event: HookEvent, runtime: RuntimeContext) -> HandlerResult:
    """Record the completed compaction trigger without reading the transcript."""

    warnings: tuple[str, ...] = ()
    try:
        count = _increment_compact_count(event, runtime)
    except (LockUnavailable, OSError, ValueError) as exc:
        count = None
        warnings = (f"compact count update failed: {type(exc).__name__}",)
    return HandlerResult(
        summary=MappingProxyType({"trigger": event.string("trigger"), "compact_count": count}),
        warnings=warnings,
    )
