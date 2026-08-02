"""Disabled continuation validator placeholder."""

from __future__ import annotations

from codex_tweaks.contracts import HookEvent
from codex_tweaks.directives import Directive, PASS_DIRECTIVE
from codex_tweaks.runtime import RuntimeContext


class ContinuationProcessor:
    """Future Stop gate stage; v0.1 always passes."""

    name = "continuation"

    def process(self, event: HookEvent, runtime: RuntimeContext) -> list[Directive]:
        """Return PASS without consulting any guessed continuation state."""

        del event, runtime
        return [PASS_DIRECTIVE]
