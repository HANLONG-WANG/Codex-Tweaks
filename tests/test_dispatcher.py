from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from codex_tweaks.config import load_config
from codex_tweaks.contracts import EVENT_FIELDS, normalize_event
from codex_tweaks.directives import DirectiveKind
from codex_tweaks.dispatcher import HANDLERS, dispatch
from codex_tweaks.runtime import RuntimeContext


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"


class DispatcherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.runtime = RuntimeContext(
            plugin_root=ROOT,
            plugin_data=Path(self.temporary.name),
            pid=1,
            environment={},
        )
        self.config = load_config(self.runtime)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_handler_registry_is_explicit_and_complete(self) -> None:
        self.assertEqual(set(HANDLERS), set(EVENT_FIELDS))

    def test_pipeline_order_and_pass_only_behavior(self) -> None:
        payload = json.loads((FIXTURES / "pre_tool_use.json").read_text(encoding="utf-8"))
        result = dispatch(normalize_event(payload), self.runtime, self.config)
        self.assertEqual(
            result.processor_order,
            ("collector", "policy", "context_provider", "tool_rewriter", "approval", "continuation"),
        )
        self.assertTrue(result.directives)
        self.assertEqual({directive.kind for directive in result.directives}, {DirectiveKind.PASS})
        self.assertFalse(result.unknown_event)

    def test_unknown_event_is_safely_observed(self) -> None:
        payload = json.loads((FIXTURES / "unknown_event.json").read_text(encoding="utf-8"))
        result = dispatch(normalize_event(payload), self.runtime, self.config)
        self.assertTrue(result.unknown_event)
        self.assertEqual({directive.kind for directive in result.directives}, {DirectiveKind.PASS})

    def test_post_compact_maintains_per_session_count(self) -> None:
        payload = json.loads((FIXTURES / "post_compact.json").read_text(encoding="utf-8"))
        first = dispatch(normalize_event(payload), self.runtime, self.config)
        second = dispatch(normalize_event(payload), self.runtime, self.config)
        self.assertEqual(first.handler_result.summary["compact_count"], 1)
        self.assertEqual(second.handler_result.summary["compact_count"], 2)
        state_files = list((self.runtime.plugin_data / "state" / "sessions").glob("*.json"))
        self.assertEqual(len(state_files), 1)


if __name__ == "__main__":
    unittest.main()
