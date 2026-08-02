"""Event collector pipeline stage."""

from __future__ import annotations

from codex_tweaks.contracts import HookEvent
from codex_tweaks.directives import Directive, PASS_DIRECTIVE
from codex_tweaks.runtime import RuntimeContext


class CollectorProcessor:
    """Reserve the first deterministic stage for collection concerns."""

    name = "collector"

    def process(self, event: HookEvent, runtime: RuntimeContext) -> list[Directive]:
        """Return PASS; structured append occurs after output resolution."""

        del event, runtime
        return [PASS_DIRECTIVE]
