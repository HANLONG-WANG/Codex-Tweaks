"""Layered, fail-safe plugin configuration."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

from codex_tweaks.runtime import RuntimeContext


_FALLBACK_DEFAULTS: dict[str, Any] = {
    "schema_version": 1,
    "mode": "observe",
    "logging": {
        "enabled": True,
        "capture_raw": False,
        "capture_transcript": False,
        "include_cwd": True,
        "max_string_chars": 8192,
        "max_event_bytes": 65536,
        "daily_rotation": True,
        "retention_days": 14,
    },
    "redaction": {
        "enabled": True,
        "replacement": "[REDACTED]",
        "redact_key_names": [
            "authorization",
            "api_key",
            "apikey",
            "access_token",
            "refresh_token",
            "password",
            "passwd",
            "secret",
            "client_secret",
            "cookie",
            "set-cookie",
        ],
    },
    "safety": {
        "fail_open": True,
        "allow_project_config": False,
        "allow_network": False,
        "allow_subprocess": False,
    },
    "features": {
        "policy_engine": False,
        "context_provider": False,
        "tool_rewriter": False,
        "approval_handler": False,
        "continuation_validator": False,
    },
}


@dataclass(frozen=True)
class PluginConfig:
    """Validated configuration plus non-fatal configuration warnings."""

    values: Mapping[str, Any]
    warnings: tuple[str, ...] = ()

    def section(self, name: str) -> Mapping[str, Any]:
        """Return a mapping-valued configuration section."""

        value = self.values.get(name, {})
        return value if isinstance(value, Mapping) else {}

    @property
    def mode(self) -> str:
        """Return the only behavior mode supported by v0.1."""

        return "observe"

    @property
    def logging_enabled(self) -> bool:
        """Return whether structured logging is enabled."""

        return bool(self.section("logging").get("enabled", True))

    @property
    def capture_raw(self) -> bool:
        """Return whether explicitly requested raw capture is enabled."""

        return bool(self.section("logging").get("capture_raw", False))

    @property
    def max_string_chars(self) -> int:
        """Return the bounded per-string log limit."""

        value = self.section("logging").get("max_string_chars", 8192)
        return max(64, min(int(value), 1_048_576))

    @property
    def max_event_bytes(self) -> int:
        """Return the bounded per-record byte limit."""

        value = self.section("logging").get("max_event_bytes", 65536)
        return max(2048, min(int(value), 4 * 1024 * 1024))

    @property
    def retention_days(self) -> int:
        """Return the number of UTC log directories to retain."""

        value = self.section("logging").get("retention_days", 14)
        return max(0, min(int(value), 3650))


def _read_json_object(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    try:
        with path.open("r", encoding="utf-8") as handle:
            value = json.load(handle)
    except FileNotFoundError:
        return None, None
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"invalid config {path.name}: {type(exc).__name__}: {exc}"
    if not isinstance(value, dict):
        return None, f"invalid config {path.name}: top level must be an object"
    return value, None


def _same_json_type(expected: Any, incoming: Any) -> bool:
    if isinstance(expected, bool):
        return isinstance(incoming, bool)
    if isinstance(expected, int):
        return isinstance(incoming, int) and not isinstance(incoming, bool)
    return isinstance(incoming, type(expected))


def _merge_validated(
    base: dict[str, Any], incoming: Mapping[str, Any], warnings: list[str], prefix: str = ""
) -> None:
    for key, value in incoming.items():
        dotted = f"{prefix}.{key}" if prefix else str(key)
        if key not in base:
            base[key] = copy.deepcopy(value)
            warnings.append(f"unknown config field preserved: {dotted}")
            continue
        expected = base[key]
        if isinstance(expected, dict):
            if not isinstance(value, Mapping):
                warnings.append(f"ignored invalid config type: {dotted}")
                continue
            _merge_validated(expected, value, warnings, dotted)
            continue
        if not _same_json_type(expected, value):
            warnings.append(f"ignored invalid config type: {dotted}")
            continue
        base[key] = copy.deepcopy(value)


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def load_config(runtime: RuntimeContext) -> PluginConfig:
    """Load defaults then a plugin-data override, preserving safe valid fields."""

    warnings: list[str] = []
    defaults_path = runtime.plugin_root / "config" / "defaults.json"
    defaults, defaults_error = _read_json_object(defaults_path)
    if defaults_error:
        warnings.append(defaults_error)
    merged = copy.deepcopy(defaults if defaults is not None else _FALLBACK_DEFAULTS)

    user_path = runtime.plugin_data / "config.json"
    user, user_error = _read_json_object(user_path)
    if user_error:
        warnings.append(user_error)
    if user is not None:
        _merge_validated(merged, user, warnings)

    if merged.get("mode") != "observe":
        warnings.append("unsupported mode forced to observe")
        merged["mode"] = "observe"

    # v0.1 safety boundaries are invariant even if a future-shaped config is supplied.
    safety = merged.setdefault("safety", {})
    for key, required in (
        ("fail_open", True),
        ("allow_project_config", False),
        ("allow_network", False),
        ("allow_subprocess", False),
    ):
        if safety.get(key) != required:
            warnings.append(f"v0.1 safety setting forced: safety.{key}={str(required).lower()}")
            safety[key] = required

    features = merged.setdefault("features", {})
    for key in tuple(features):
        if key in _FALLBACK_DEFAULTS["features"] and features[key] is not False:
            warnings.append(f"v0.1 feature forced off: features.{key}")
            features[key] = False

    logging = merged.setdefault("logging", {})
    if logging.get("capture_transcript") is not False:
        warnings.append("v0.1 setting forced off: logging.capture_transcript")
        logging["capture_transcript"] = False

    return PluginConfig(values=_freeze(merged), warnings=tuple(warnings))
