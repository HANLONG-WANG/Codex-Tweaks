"""Schema-neutral tool lifecycle handlers."""

from __future__ import annotations

from types import MappingProxyType
from typing import Any, Mapping

from codex_tweaks.contracts import HookEvent
from codex_tweaks.handlers.base import HandlerResult, json_summary
from codex_tweaks.runtime import RuntimeContext


def _tool_common(event: HookEvent) -> dict[str, Any]:
    return {
        "tool_name": event.string("tool_name"),
        "tool_use_id": event.string("tool_use_id"),
        "tool_input": json_summary(event.get("tool_input")),
    }


def handle_pre_tool_use(event: HookEvent, runtime: RuntimeContext) -> HandlerResult:
    """Collect canonical tool and input metadata without changing the call."""

    del runtime
    return HandlerResult(summary=MappingProxyType(_tool_common(event)))


def handle_permission_request(event: HookEvent, runtime: RuntimeContext) -> HandlerResult:
    """Collect approval-request metadata without allowing or denying it."""

    del runtime
    tool_input = event.get("tool_input")
    description_present = isinstance(tool_input, Mapping) and isinstance(
        tool_input.get("description"), str
    )
    return HandlerResult(
        summary=MappingProxyType(
            {
                "tool_name": event.string("tool_name"),
                "tool_input": json_summary(tool_input),
                "description_present": description_present,
            }
        )
    )


def handle_post_tool_use(event: HookEvent, runtime: RuntimeContext) -> HandlerResult:
    """Collect response type and size without claiming to undo tool effects."""

    del runtime
    summary = _tool_common(event)
    summary["tool_response"] = json_summary(event.get("tool_response"))
    summary["side_effects_reversible"] = False
    return HandlerResult(summary=MappingProxyType(summary))
