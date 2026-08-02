"""Explicit event routing and deterministic processor execution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol

from codex_tweaks.config import PluginConfig
from codex_tweaks.contracts import HookEvent
from codex_tweaks.directives import Directive
from codex_tweaks.handlers import (
    handle_permission_request,
    handle_post_compact,
    handle_post_tool_use,
    handle_pre_compact,
    handle_pre_tool_use,
    handle_session_end,
    handle_session_start,
    handle_stop,
    handle_subagent_start,
    handle_subagent_stop,
    handle_user_prompt_submit,
)
from codex_tweaks.handlers.base import HandlerResult
from codex_tweaks.processors import (
    ApprovalProcessor,
    CollectorProcessor,
    ContextProviderProcessor,
    ContinuationProcessor,
    PolicyProcessor,
    ToolRewriterProcessor,
)
from codex_tweaks.runtime import RuntimeContext


class Processor(Protocol):
    """Uniform internal processor interface."""

    name: str

    def process(self, event: HookEvent, runtime: RuntimeContext) -> list[Directive]:
        """Return zero or more protocol-independent directives."""


Handler = Callable[[HookEvent, RuntimeContext], HandlerResult]


HANDLERS: dict[str, Handler] = {
    "SessionStart": handle_session_start,
    "SessionEnd": handle_session_end,
    "UserPromptSubmit": handle_user_prompt_submit,
    "PreToolUse": handle_pre_tool_use,
    "PermissionRequest": handle_permission_request,
    "PostToolUse": handle_post_tool_use,
    "PreCompact": handle_pre_compact,
    "PostCompact": handle_post_compact,
    "SubagentStart": handle_subagent_start,
    "SubagentStop": handle_subagent_stop,
    "Stop": handle_stop,
}

PROCESSORS: tuple[Processor, ...] = (
    CollectorProcessor(),
    PolicyProcessor(),
    ContextProviderProcessor(),
    ToolRewriterProcessor(),
    ApprovalProcessor(),
    ContinuationProcessor(),
)


@dataclass(frozen=True)
class DispatchResult:
    """Handler metadata and ordered directives from one dispatch."""

    directives: tuple[Directive, ...]
    processor_order: tuple[str, ...]
    handler_result: HandlerResult
    unknown_event: bool


def dispatch(event: HookEvent, runtime: RuntimeContext, config: PluginConfig) -> DispatchResult:
    """Route an event through its handler and the fixed observe-only pipeline."""

    del config  # Feature flags are forcibly disabled by the v0.1 config loader.
    handler = HANDLERS.get(event.event_name)
    unknown_event = handler is None
    handler_result = handler(event, runtime) if handler is not None else HandlerResult()

    directives: list[Directive] = []
    processor_order: list[str] = []
    for processor in PROCESSORS:
        processor_order.append(processor.name)
        directives.extend(processor.process(event, runtime))

    return DispatchResult(
        directives=tuple(directives),
        processor_order=tuple(processor_order),
        handler_result=handler_result,
        unknown_event=unknown_event,
    )
