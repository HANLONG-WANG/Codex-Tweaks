"""Disabled policy engine placeholder."""

from __future__ import annotations

from codex_tweaks.contracts import HookEvent
from codex_tweaks.directives import Directive, PASS_DIRECTIVE
from codex_tweaks.runtime import RuntimeContext


class PolicyProcessor:
    """Future prompt and tool policy stage; v0.1 always passes."""

    name = "policy"

    def process(self, event: HookEvent, runtime: RuntimeContext) -> list[Directive]:
        """Return the v0.1 PASS directive."""

        del event, runtime
        return [PASS_DIRECTIVE]
