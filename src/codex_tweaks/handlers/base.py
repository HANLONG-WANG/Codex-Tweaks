"""Shared handler results and bounded summary helpers."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Mapping


@dataclass(frozen=True)
class HandlerResult:
    """Non-protocol event metadata collected by a lifecycle handler."""

    summary: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    warnings: tuple[str, ...] = ()


def text_summary(value: Any, preview_chars: int = 256) -> Mapping[str, Any]:
    """Return size, hash, and bounded preview metadata for optional text."""

    if value is None:
        return MappingProxyType({"present": False})
    if not isinstance(value, str):
        return MappingProxyType({"present": True, "type": type(value).__name__})
    return MappingProxyType(
        {
            "present": True,
            "length": len(value),
            "sha256": hashlib.sha256(value.encode("utf-8", errors="replace")).hexdigest(),
            "preview": value[:preview_chars],
            "preview_truncated": len(value) > preview_chars,
        }
    )


def json_summary(value: Any) -> Mapping[str, Any]:
    """Return schema-neutral type and encoded-size metadata for a JSON value."""

    try:
        encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str).encode(
            "utf-8"
        )
        size = len(encoded)
    except (TypeError, ValueError, OverflowError):
        size = None
    keys = sorted(str(key) for key in value)[:32] if isinstance(value, Mapping) else None
    result: dict[str, Any] = {"type": type(value).__name__, "bytes": size}
    if keys is not None:
        result["keys"] = keys
    return MappingProxyType(result)
