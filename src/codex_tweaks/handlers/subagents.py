"""Subagent lifecycle handlers."""

from __future__ import annotations

from types import MappingProxyType

from codex_tweaks.contracts import HookEvent
from codex_tweaks.handlers.base import HandlerResult, text_summary
from codex_tweaks.runtime import RuntimeContext


def handle_subagent_start(event: HookEvent, runtime: RuntimeContext) -> HandlerResult:
    """Record subagent identity without injecting context."""

    del runtime
    return HandlerResult(
        summary=MappingProxyType(
            {"agent_id": event.string("agent_id"), "agent_type": event.string("agent_type")}
        )
    )


def handle_subagent_stop(event: HookEvent, runtime: RuntimeContext) -> HandlerResult:
    """Record bounded stop metadata without reading the subagent transcript."""

    del runtime
    return HandlerResult(
        summary=MappingProxyType(
            {
                "agent_id": event.string("agent_id"),
                "agent_type": event.string("agent_type"),
                "agent_transcript_present": event.get("agent_transcript_path") is not None,
                "stop_hook_active": event.boolean("stop_hook_active"),
                "last_assistant_message": text_summary(event.get("last_assistant_message")),
            }
        )
    )
