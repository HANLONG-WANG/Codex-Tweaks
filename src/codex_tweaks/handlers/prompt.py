"""Prompt submission handler."""

from __future__ import annotations

from codex_tweaks.contracts import HookEvent
from codex_tweaks.handlers.base import HandlerResult, text_summary
from codex_tweaks.runtime import RuntimeContext


def handle_user_prompt_submit(event: HookEvent, runtime: RuntimeContext) -> HandlerResult:
    """Collect bounded prompt metadata without blocking or adding context."""

    del runtime
    return HandlerResult(summary=text_summary(event.get("prompt")))
