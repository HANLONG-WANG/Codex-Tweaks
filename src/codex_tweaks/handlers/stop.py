"""Root-agent stop handler."""

from __future__ import annotations

from types import MappingProxyType

from codex_tweaks.contracts import HookEvent
from codex_tweaks.handlers.base import HandlerResult, text_summary
from codex_tweaks.runtime import RuntimeContext


def handle_stop(event: HookEvent, runtime: RuntimeContext) -> HandlerResult:
    """Collect bounded stop metadata without requesting continuation."""

    del runtime
    return HandlerResult(
        summary=MappingProxyType(
            {
                "stop_hook_active": event.boolean("stop_hook_active"),
                "last_assistant_message": text_summary(event.get("last_assistant_message")),
            }
        )
    )
