"""Internal, protocol-independent processor directives."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any, Mapping


class DirectiveKind(str, Enum):
    """Actions processors may request from the output resolver."""

    PASS = "PASS"
    ADD_CONTEXT = "ADD_CONTEXT"
    BLOCK_PROMPT = "BLOCK_PROMPT"
    DENY_TOOL = "DENY_TOOL"
    REWRITE_TOOL = "REWRITE_TOOL"
    APPROVAL_ALLOW = "APPROVAL_ALLOW"
    APPROVAL_DENY = "APPROVAL_DENY"
    POST_TOOL_FEEDBACK = "POST_TOOL_FEEDBACK"
    STOP_PROCESSING = "STOP_PROCESSING"
    CONTINUE_AGENT = "CONTINUE_AGENT"
    STOP_AGENT = "STOP_AGENT"
    SYSTEM_MESSAGE = "SYSTEM_MESSAGE"


@dataclass(frozen=True)
class Directive:
    """A processor request that has not yet been mapped to Codex JSON."""

    kind: DirectiveKind
    reason: str | None = None
    context: str | None = None
    system_message: str | None = None
    updated_input: Mapping[str, Any] | None = None
    metadata: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))


PASS_DIRECTIVE = Directive(DirectiveKind.PASS)
