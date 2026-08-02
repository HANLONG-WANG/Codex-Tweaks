"""Disabled tool rewriter placeholder."""

from __future__ import annotations

from codex_tweaks.contracts import HookEvent
from codex_tweaks.directives import Directive, PASS_DIRECTIVE
from codex_tweaks.runtime import RuntimeContext


class ToolRewriterProcessor:
    """Future argument rewrite stage; v0.1 always passes."""

    name = "tool_rewriter"

    def process(self, event: HookEvent, runtime: RuntimeContext) -> list[Directive]:
        """Return the v0.1 PASS directive."""

        del event, runtime
        return [PASS_DIRECTIVE]
