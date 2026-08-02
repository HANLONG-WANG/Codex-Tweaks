"""Disabled context provider placeholder."""

from __future__ import annotations

from codex_tweaks.contracts import HookEvent
from codex_tweaks.directives import Directive, PASS_DIRECTIVE
from codex_tweaks.runtime import RuntimeContext


class ContextProviderProcessor:
    """Future context injection stage; v0.1 always passes."""

    name = "context_provider"

    def process(self, event: HookEvent, runtime: RuntimeContext) -> list[Directive]:
        """Return the v0.1 PASS directive."""

        del event, runtime
        return [PASS_DIRECTIVE]
