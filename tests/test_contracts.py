from __future__ import annotations

import json
import unittest
from pathlib import Path

from codex_tweaks.contracts import EVENT_FIELDS, normalize_event, parse_json_object
from codex_tweaks.errors import InvalidHookInput


FIXTURES = Path(__file__).parent / "fixtures"


class ContractsTests(unittest.TestCase):
    def test_all_eleven_events_parse(self) -> None:
        names = []
        for path in sorted(FIXTURES.glob("*.json")):
            payload = json.loads(path.read_text(encoding="utf-8"))
            if payload["hook_event_name"] not in EVENT_FIELDS:
                continue
            event = normalize_event(payload)
            names.append(event.event_name)
        self.assertEqual(set(names), set(EVENT_FIELDS))
        self.assertEqual(len(names), 11)

    def test_unknown_fields_are_preserved_immutably(self) -> None:
        payload = json.loads((FIXTURES / "session_start.json").read_text(encoding="utf-8"))
        event = normalize_event(payload)
        self.assertTrue(event.raw["future_field"]["kept"])
        with self.assertRaises(TypeError):
            event.raw["new"] = "value"  # type: ignore[index]

    def test_missing_event_fields_warn_but_do_not_fail(self) -> None:
        event = normalize_event({"hook_event_name": "PreToolUse"})
        self.assertEqual(event.event_name, "PreToolUse")
        self.assertIn("missing event field: tool_input", event.validation_warnings)

    def test_optional_common_field_type_errors_are_nonfatal(self) -> None:
        event = normalize_event({"hook_event_name": "Stop", "turn_id": 7})
        self.assertIsNone(event.turn_id)
        self.assertIn("field turn_id should be a string", event.validation_warnings)

    def test_parse_rejects_invalid_json_and_non_objects(self) -> None:
        with self.assertRaises(InvalidHookInput):
            parse_json_object(b"not json")
        with self.assertRaises(InvalidHookInput):
            parse_json_object(b"[]")


if __name__ == "__main__":
    unittest.main()
