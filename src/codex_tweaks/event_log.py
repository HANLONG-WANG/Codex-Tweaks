"""Private, bounded, concurrent JSONL event and error logging."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
import traceback
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Mapping, TYPE_CHECKING

from codex_tweaks import __version__
from codex_tweaks.config import PluginConfig
from codex_tweaks.contracts import HookEvent, utc_now
from codex_tweaks.errors import LockUnavailable
from codex_tweaks.output_resolver import ProtocolOutput
from codex_tweaks.paths import ensure_private_directory, is_within
from codex_tweaks.redaction import sanitize_and_redact
from codex_tweaks.runtime import RuntimeContext

if TYPE_CHECKING:
    from codex_tweaks.dispatcher import DispatchResult


_DATE_DIRECTORY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class CrossProcessLock:
    """A portable best-effort exclusive file lock with a short deadline."""

    def __init__(self, path: Path, timeout_seconds: float = 0.1) -> None:
        self.path = path
        self.timeout_seconds = timeout_seconds
        self._handle: Any = None

    def __enter__(self) -> "CrossProcessLock":
        ensure_private_directory(self.path.parent)
        self._handle = self.path.open("a+b")
        try:
            self.path.chmod(0o600)
        except OSError:
            pass
        deadline = time.monotonic() + self.timeout_seconds
        while True:
            try:
                self._acquire_once()
                return self
            except (BlockingIOError, OSError) as exc:
                if time.monotonic() >= deadline:
                    self._handle.close()
                    self._handle = None
                    raise LockUnavailable(f"lock deadline exceeded: {self.path.name}") from exc
                time.sleep(0.005)

    def _acquire_once(self) -> None:
        if os.name == "nt":
            import msvcrt

            self._handle.seek(0)
            if self._handle.read(1) == b"":
                self._handle.write(b"0")
                self._handle.flush()
            self._handle.seek(0)
            msvcrt.locking(self._handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._handle is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                self._handle.seek(0)
                msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
        finally:
            self._handle.close()
            self._handle = None


def _json_bytes(value: Mapping[str, Any]) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
        default=str,
    ).encode("utf-8")


def _append_atomic(path: Path, data: bytes) -> None:
    flags = os.O_APPEND | os.O_CREAT | os.O_WRONLY
    descriptor = os.open(path, flags, 0o600)
    try:
        os.write(descriptor, data + b"\n")
    finally:
        os.close(descriptor)
    try:
        path.chmod(0o600)
    except OSError:
        pass


def _spool_record(runtime: RuntimeContext, target: str, data: bytes) -> None:
    spool = runtime.plugin_data / "spool"
    if not is_within(spool, runtime.plugin_data):
        raise ValueError("spool path escaped PLUGIN_DATA")
    ensure_private_directory(spool)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    final_path = spool / f"{target}-{timestamp}-{uuid.uuid4()}.json"
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{target}-", suffix=".tmp", dir=spool)
    temporary_path = Path(temporary_name)
    try:
        try:
            os.fchmod(descriptor, 0o600)
        except OSError:
            pass
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, final_path)
    except Exception:
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _merge_spool(runtime: RuntimeContext, target: str, destination: Path, limit: int = 10) -> None:
    spool = runtime.plugin_data / "spool"
    if not spool.is_dir():
        return
    for path in sorted(spool.glob(f"{target}-*.json"))[:limit]:
        if not is_within(path, spool) or path.is_symlink():
            continue
        try:
            data = path.read_bytes()
            value = json.loads(data.decode("utf-8"))
            if not isinstance(value, dict):
                raise ValueError("spool record is not an object")
            _append_atomic(destination, _json_bytes(value))
            path.unlink()
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
            try:
                path.replace(path.with_suffix(".invalid"))
            except OSError:
                pass


def _append_with_spool(
    runtime: RuntimeContext,
    target: str,
    destination: Path,
    lock_path: Path,
    data: bytes,
) -> None:
    try:
        with CrossProcessLock(lock_path, timeout_seconds=0.1):
            _merge_spool(runtime, target, destination, limit=10)
            _append_atomic(destination, data)
    except LockUnavailable:
        _spool_record(runtime, target, data)


def _write_version(runtime: RuntimeContext) -> None:
    path = runtime.plugin_data / "VERSION"
    if path.exists():
        return
    descriptor, temporary_name = tempfile.mkstemp(prefix=".VERSION-", dir=runtime.plugin_data)
    temporary_path = Path(temporary_name)
    try:
        try:
            os.fchmod(descriptor, 0o600)
        except OSError:
            pass
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(__version__ + "\n")
        os.replace(temporary_path, path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


def _cleanup_old_logs(logs_root: Path, retention_days: int) -> None:
    if not logs_root.is_dir():
        return
    today = datetime.now(timezone.utc).date()
    for child in logs_root.iterdir():
        if not _DATE_DIRECTORY_RE.fullmatch(child.name):
            continue
        try:
            child_date = date.fromisoformat(child.name)
        except ValueError:
            continue
        if (today - child_date).days <= retention_days:
            continue
        try:
            if child.is_symlink():
                child.unlink()
            elif child.is_dir():
                shutil.rmtree(child)
        except OSError:
            pass


def _prepare_paths(runtime: RuntimeContext, day: str, config: PluginConfig) -> Path:
    ensure_private_directory(runtime.plugin_data)
    logs_root = runtime.plugin_data / "logs"
    spool = runtime.plugin_data / "spool"
    sessions = runtime.plugin_data / "state" / "sessions"
    for path in (logs_root, spool, sessions):
        if not is_within(path, runtime.plugin_data):
            raise ValueError("plugin-owned path escaped PLUGIN_DATA")
        ensure_private_directory(path)
    if bool(config.section("logging").get("daily_rotation", True)):
        _cleanup_old_logs(logs_root, config.retention_days)
    day_path = logs_root / day
    if not is_within(day_path, runtime.plugin_data):
        raise ValueError("log date path escaped PLUGIN_DATA")
    ensure_private_directory(day_path)
    _write_version(runtime)
    return day_path


def _sensitive_keys(config: PluginConfig) -> tuple[str, ...]:
    values = config.section("redaction").get("redact_key_names", ())
    if isinstance(values, (tuple, list)):
        return tuple(str(value) for value in values)
    return ()


def _redact(value: Any, config: PluginConfig, *, enabled: bool | None = None) -> Any:
    redaction = config.section("redaction")
    active = bool(redaction.get("enabled", True)) if enabled is None else enabled
    result = sanitize_and_redact(
        value,
        sensitive_keys=_sensitive_keys(config),
        replacement=str(redaction.get("replacement", "[REDACTED]")),
        enabled=active,
        max_string_chars=config.max_string_chars,
    )
    return result


def _fit_record(record: dict[str, Any], max_bytes: int) -> bytes:
    data = _json_bytes(record)
    if len(data) <= max_bytes:
        return data
    if isinstance(record.get("input"), dict):
        record["input"]["redacted"] = {"_truncated": "[EVENT_SIZE_LIMIT]"}
        record["input"]["truncated"] = True
    processing = record.get("processing")
    if isinstance(processing, dict):
        processing["handler_summary"] = {"_truncated": "[EVENT_SIZE_LIMIT]"}
        processing["warnings"] = ["record reduced to max_event_bytes"]
    data = _json_bytes(record)
    if len(data) <= max_bytes:
        return data
    minimal = {
        "schema_version": 1,
        "record_id": record.get("record_id"),
        "recorded_at": record.get("recorded_at"),
        "plugin": {"name": "codex-tweaks", "version": __version__},
        "event": record.get("event", {}),
        "input": {"redacted": {"_truncated": "[EVENT_SIZE_LIMIT]"}, "truncated": True},
        "processing": {"mode": "observe", "warnings": ["record reduced to size limit"]},
        "output": record.get("output", {"kind": "empty", "exit_code": 0}),
    }
    data = _json_bytes(minimal)
    if len(data) > max_bytes:
        raise ValueError("max_event_bytes is too small for a minimal record")
    return data


def _fit_raw_record(record: dict[str, Any], max_bytes: int) -> bytes:
    data = _json_bytes(record)
    if len(data) <= max_bytes:
        return data
    record["raw"] = {"_truncated": "[EVENT_SIZE_LIMIT]"}
    record["truncated"] = True
    data = _json_bytes(record)
    if len(data) <= max_bytes:
        return data
    minimal = {
        "schema_version": 1,
        "record_id": record.get("record_id"),
        "recorded_at": record.get("recorded_at"),
        "plugin": {"name": "codex-tweaks", "version": __version__},
        "event_name": record.get("event_name"),
        "raw": {"_truncated": "[EVENT_SIZE_LIMIT]"},
        "truncated": True,
    }
    data = _json_bytes(minimal)
    if len(data) > max_bytes:
        raise ValueError("max_event_bytes is too small for a minimal raw record")
    return data


def append_event_log(
    event: HookEvent,
    dispatch_result: "DispatchResult",
    output: ProtocolOutput,
    started: float,
    runtime: RuntimeContext,
    config: PluginConfig,
    *,
    stdin_truncated: bool = False,
) -> None:
    """Append one redacted event envelope and optionally one bounded raw record."""

    if not config.logging_enabled:
        return
    day_path = _prepare_paths(runtime, event.received_at[:10], config)
    raw_input = dict(event.raw)
    if not bool(config.section("logging").get("include_cwd", True)):
        raw_input.pop("cwd", None)
    redacted_result = _redact(raw_input, config)
    summary_result = _redact(dict(dispatch_result.handler_result.summary), config)
    directive_names = list(dict.fromkeys(directive.kind.value for directive in dispatch_result.directives))
    warnings = [
        *event.validation_warnings,
        *config.warnings,
        *dispatch_result.handler_result.warnings,
        *output.warnings,
    ]
    if stdin_truncated:
        warnings.append("stdin_truncated=true")
    record_id = str(uuid.uuid4())
    record: dict[str, Any] = {
        "schema_version": 1,
        "record_id": record_id,
        "recorded_at": utc_now(),
        "plugin": {"name": "codex-tweaks", "version": __version__},
        "runtime": {
            "pid": runtime.pid,
            "duration_ms": round((time.monotonic() - started) * 1000, 3),
            "plugin_root": str(runtime.plugin_root),
            "plugin_data": str(runtime.plugin_data),
        },
        "event": {
            "name": event.event_name,
            "session_id": event.session_id,
            "turn_id": event.turn_id,
            "model": event.model,
        },
        "input": {
            "redacted": redacted_result.value,
            "raw_captured": config.capture_raw,
            "truncated": bool(redacted_result.truncated or stdin_truncated),
        },
        "processing": {
            "mode": config.mode,
            "directives": directive_names or ["PASS"],
            "processor_order": list(dispatch_result.processor_order),
            "handler_summary": summary_result.value,
            "warnings": warnings,
            "unknown_event": dispatch_result.unknown_event,
        },
        "output": {"kind": output.kind, "exit_code": 0},
    }
    data = _fit_record(record, config.max_event_bytes)
    _append_with_spool(
        runtime,
        "events",
        day_path / "events.jsonl",
        day_path / ".events.lock",
        data,
    )

    if config.capture_raw:
        bounded_raw = _redact(raw_input, config, enabled=False)
        raw_record: dict[str, Any] = {
            "schema_version": 1,
            "record_id": record_id,
            "recorded_at": utc_now(),
            "plugin": {"name": "codex-tweaks", "version": __version__},
            "event_name": event.event_name,
            "raw": bounded_raw.value,
            "truncated": bounded_raw.truncated,
        }
        raw_data = _fit_raw_record(raw_record, config.max_event_bytes)
        _append_with_spool(
            runtime,
            "raw",
            day_path / "raw-events.jsonl",
            day_path / ".raw.lock",
            raw_data,
        )


def append_error_log(
    exc: BaseException,
    event: HookEvent | None,
    started: float,
    runtime: RuntimeContext,
    config: PluginConfig | None = None,
    *,
    stdin_truncated: bool = False,
) -> None:
    """Best-effort append of a redacted diagnostic record; never raises."""

    try:
        active_config = config
        if active_config is None:
            from codex_tweaks.config import load_config

            active_config = load_config(runtime)
        day = datetime.now(timezone.utc).date().isoformat()
        day_path = _prepare_paths(runtime, day, active_config)
        trace = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-8192:]
        session_hash = (
            hashlib.sha256(event.session_id.encode("utf-8")).hexdigest()
            if event is not None and event.session_id
            else None
        )
        safe = _redact(
            {
                "error_type": type(exc).__name__,
                "message": str(exc),
                "traceback": trace,
            },
            active_config,
        )
        record = {
            "schema_version": 1,
            "record_id": str(uuid.uuid4()),
            "recorded_at": utc_now(),
            "plugin": {"name": "codex-tweaks", "version": __version__},
            "runtime": {
                "pid": runtime.pid,
                "duration_ms": round((time.monotonic() - started) * 1000, 3),
            },
            "event": {
                "name": event.event_name if event is not None else None,
                "session_id_sha256": session_hash,
            },
            "error": safe.value,
            "stdin_truncated": stdin_truncated,
        }
        data = _fit_record(record, active_config.max_event_bytes)
        _append_with_spool(
            runtime,
            "errors",
            day_path / "errors.jsonl",
            day_path / ".errors.lock",
            data,
        )
    except Exception:
        # Diagnostics must never leak to stdout/stderr or disturb Codex.
        return
