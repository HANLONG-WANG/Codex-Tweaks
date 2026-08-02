"""Wide Hook input contract and normalization helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any, Mapping

from codex_tweaks.errors import InvalidHookInput


EVENT_FIELDS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "SessionStart": ("source",),
        "SessionEnd": ("reason",),
        "UserPromptSubmit": ("prompt",),
        "PreToolUse": ("tool_name", "tool_use_id", "tool_input"),
        "PermissionRequest": ("tool_name", "tool_input"),
        "PostToolUse": ("tool_name", "tool_use_id", "tool_input", "tool_response"),
        "PreCompact": ("trigger",),
        "PostCompact": ("trigger",),
        "SubagentStart": ("agent_id", "agent_type"),
        "SubagentStop": (
            "agent_id",
            "agent_type",
            "agent_transcript_path",
            "stop_hook_active",
            "last_assistant_message",
        ),
        "Stop": ("stop_hook_active", "last_assistant_message"),
    }
)


def utc_now() -> str:
    """Return an RFC3339 UTC timestamp with millisecond precision."""

    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _freeze_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    return value


@dataclass(frozen=True)
class HookEvent:
    """Immutable normalized view over a forward-compatible raw event."""

    event_name: str
    session_id: str | None
    turn_id: str | None
    cwd: str | None
    transcript_path: str | None
    model: str | None
    permission_mode: str | None
    received_at: str
    raw: Mapping[str, Any]
    validation_warnings: tuple[str, ...] = ()

    def get(self, name: str, default: Any = None) -> Any:
        """Read an event-specific raw field without assuming its schema."""

        return self.raw.get(name, default)

    def string(self, name: str) -> str | None:
        """Return a raw string field or ``None`` when absent/ill-typed."""

        value = self.raw.get(name)
        return value if isinstance(value, str) else None

    def boolean(self, name: str) -> bool | None:
        """Return a raw boolean field or ``None`` when absent/ill-typed."""

        value = self.raw.get(name)
        return value if isinstance(value, bool) else None


def parse_json_object(raw_stdin: bytes) -> dict[str, Any]:
    """Parse UTF-8 bytes as exactly one JSON object."""

    try:
        value = json.loads(raw_stdin.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidHookInput(f"stdin is not valid UTF-8 JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise InvalidHookInput("stdin JSON top level must be an object")
    return value


def _optional_string(payload: Mapping[str, Any], key: str, warnings: list[str]) -> str | None:
    value = payload.get(key)
    if value is None:
        return None
    if isinstance(value, str):
        return value
    warnings.append(f"field {key} should be a string")
    return None


def normalize_event(payload: Mapping[str, Any]) -> HookEvent:
    """Normalize common fields while retaining all unknown input fields."""

    warnings: list[str] = []
    event_name_value = payload.get("hook_event_name")
    if isinstance(event_name_value, str):
        event_name = event_name_value
    else:
        event_name = ""
        warnings.append("field hook_event_name is missing or not a string")

    for field_name in EVENT_FIELDS.get(event_name, ()):
        if field_name not in payload:
            warnings.append(f"missing event field: {field_name}")

    return HookEvent(
        event_name=event_name,
        session_id=_optional_string(payload, "session_id", warnings),
        turn_id=_optional_string(payload, "turn_id", warnings),
        cwd=_optional_string(payload, "cwd", warnings),
        transcript_path=_optional_string(payload, "transcript_path", warnings),
        model=_optional_string(payload, "model", warnings),
        permission_mode=_optional_string(payload, "permission_mode", warnings),
        received_at=utc_now(),
        raw=_freeze_json(payload),
        validation_warnings=tuple(warnings),
    )
