"""Recursive secret redaction and bounded string normalization."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Mapping, Sequence


_BEARER_RE = re.compile(r"(?i)(\bauthorization\s*[:=]\s*bearer\s+|\bbearer\s+)([^\s,;]+)")
_URL_SECRET_RE = re.compile(r"(?i)([?&](?:token|key|secret|signature)=)([^&#\s]+)")
_ENV_SECRET_RE = re.compile(r"(?i)(\b[A-Z][A-Z0-9_]*(?:_TOKEN|_SECRET|_PASSWORD)\s*=\s*)([^\s]+)")
_PREFIX_TOKEN_RE = re.compile(
    r"(?i)\b(?:sk-[a-z0-9_-]{16,}|gh[pousr]_[a-z0-9]{20,}|xox[baprs]-[a-z0-9-]{16,}|AKIA[0-9A-Z]{16})\b"
)
_LONG_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9_-])([A-Za-z0-9_-]{32,})(?![A-Za-z0-9_-])")
_ENV_KEY_RE = re.compile(r"(?i).*(?:_TOKEN|_SECRET|_PASSWORD)$")


@dataclass(frozen=True)
class RedactionResult:
    """A JSON-compatible value and whether any truncation occurred."""

    value: Any
    truncated: bool


def _entropy(text: str) -> float:
    counts = Counter(text)
    size = len(text)
    return -sum((count / size) * math.log2(count / size) for count in counts.values())


def _redact_high_entropy(match: re.Match[str], replacement: str) -> str:
    token = match.group(1)
    character_classes = sum(
        bool(re.search(pattern, token)) for pattern in (r"[a-z]", r"[A-Z]", r"[0-9]", r"[_-]")
    )
    if character_classes >= 3 and _entropy(token) >= 3.5:
        return replacement
    return token


def redact_string(value: str, replacement: str) -> str:
    """Redact common inline credential forms from a string."""

    value = _BEARER_RE.sub(lambda match: match.group(1) + replacement, value)
    value = _URL_SECRET_RE.sub(lambda match: match.group(1) + replacement, value)
    value = _ENV_SECRET_RE.sub(lambda match: match.group(1) + replacement, value)
    value = _PREFIX_TOKEN_RE.sub(replacement, value)
    return _LONG_TOKEN_RE.sub(lambda match: _redact_high_entropy(match, replacement), value)


def _truncate(value: str, limit: int) -> tuple[str, bool]:
    if len(value) <= limit:
        return value, False
    marker = f"…[TRUNCATED {len(value) - limit} CHARS]…"
    available = max(0, limit - len(marker))
    head = (available + 1) // 2
    tail = available // 2
    result = value[:head] + marker + (value[-tail:] if tail else "")
    return result, True


def sanitize_and_redact(
    value: Any,
    *,
    sensitive_keys: Sequence[str],
    replacement: str = "[REDACTED]",
    enabled: bool = True,
    max_string_chars: int = 8192,
    max_depth: int = 20,
) -> RedactionResult:
    """Return a bounded JSON-compatible clone with recursive secret redaction."""

    normalized_keys = {str(key).casefold().replace("-", "_") for key in sensitive_keys}
    truncated = False

    def _visit(item: Any, depth: int, parent_key: str | None = None) -> Any:
        nonlocal truncated
        if depth > max_depth:
            truncated = True
            return "[MAX_DEPTH]"
        if enabled and parent_key is not None:
            normalized = parent_key.casefold().replace("-", "_")
            if normalized in normalized_keys or _ENV_KEY_RE.fullmatch(parent_key):
                return replacement
        if item is None or isinstance(item, (bool, int)):
            return item
        if isinstance(item, float):
            return item if math.isfinite(item) else str(item)
        if isinstance(item, str):
            redacted = redact_string(item, replacement) if enabled else item
            redacted, was_truncated = _truncate(redacted, max_string_chars)
            truncated = truncated or was_truncated
            return redacted
        if isinstance(item, Mapping):
            return {str(key): _visit(child, depth + 1, str(key)) for key, child in item.items()}
        if isinstance(item, (list, tuple)):
            return [_visit(child, depth + 1) for child in item]
        if isinstance(item, (bytes, bytearray, memoryview)):
            text = f"<{type(item).__name__}:{len(item)} bytes>"
        else:
            try:
                text = str(item)
            except Exception:
                text = f"<{type(item).__name__}:unprintable>"
        text, was_truncated = _truncate(text, max_string_chars)
        truncated = truncated or was_truncated
        return text

    return RedactionResult(value=_visit(value, 0), truncated=truncated)
