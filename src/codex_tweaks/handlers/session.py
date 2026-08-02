"""Session lifecycle handlers."""

from __future__ import annotations

from types import MappingProxyType

from codex_tweaks.contracts import HookEvent
from codex_tweaks.handlers.base import HandlerResult
from codex_tweaks.runtime import RuntimeContext


def handle_session_start(event: HookEvent, runtime: RuntimeContext) -> HandlerResult:
    """Collect the session start source without loading external context."""

    del runtime
    return HandlerResult(summary=MappingProxyType({"source": event.string("source")}))


def handle_session_end(event: HookEvent, runtime: RuntimeContext) -> HandlerResult:
    """Collect the end reason without reading or summarizing the transcript."""

    del runtime
    return HandlerResult(summary=MappingProxyType({"reason": event.string("reason")}))
