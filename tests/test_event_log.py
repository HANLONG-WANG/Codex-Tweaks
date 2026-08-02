from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path

from codex_tweaks.config import load_config
from codex_tweaks.contracts import normalize_event
from codex_tweaks.dispatcher import dispatch
from codex_tweaks.event_log import append_event_log
from codex_tweaks.output_resolver import resolve_output
from codex_tweaks.runtime import RuntimeContext


ROOT = Path(__file__).resolve().parents[1]


class EventLogTests(unittest.TestCase):
    def run_log(self, data: Path, payload: dict):
        runtime = RuntimeContext(plugin_root=ROOT, plugin_data=data, pid=123, environment={})
        config = load_config(runtime)
        event = normalize_event(payload)
        result = dispatch(event, runtime, config)
        output = resolve_output(event, result.directives, config)
        append_event_log(event, result, output, time.monotonic(), runtime, config)
        day = event.received_at[:10]
        return json.loads((data / "logs" / day / "events.jsonl").read_text(encoding="utf-8"))

    def test_redacted_envelope_is_valid_and_raw_is_absent_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            record = self.run_log(
                data,
                {
                    "hook_event_name": "PreToolUse",
                    "session_id": "s",
                    "tool_name": "Bash",
                    "tool_use_id": "t",
                    "tool_input": {
                        "command": "Authorization: Bearer should-not-appear",
                        "password": "also-secret",
                    },
                },
            )
            day_path = data / "logs" / record["recorded_at"][:10]
            self.assertFalse((day_path / "raw-events.jsonl").exists())
        rendered = json.dumps(record)
        self.assertNotIn("should-not-appear", rendered)
        self.assertNotIn("also-secret", rendered)
        self.assertTrue(record["input"]["raw_captured"] is False)
        self.assertEqual(record["processing"]["directives"], ["PASS"])

    def test_raw_capture_requires_explicit_config_and_is_separate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "config.json").write_text(
                json.dumps({"logging": {"capture_raw": True}}), encoding="utf-8"
            )
            record = self.run_log(
                data,
                {
                    "hook_event_name": "UserPromptSubmit",
                    "session_id": "s",
                    "prompt": "raw prompt text",
                },
            )
            raw_path = data / "logs" / record["recorded_at"][:10] / "raw-events.jsonl"
            raw_record = json.loads(raw_path.read_text(encoding="utf-8"))
        self.assertTrue(record["input"]["raw_captured"])
        self.assertIn("raw prompt text", json.dumps(raw_record))

    def test_record_size_limit_reduces_large_payload(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "config.json").write_text(
                json.dumps({"logging": {"max_event_bytes": 4096, "max_string_chars": 100000}}),
                encoding="utf-8",
            )
            record = self.run_log(
                data,
                {
                    "hook_event_name": "PostToolUse",
                    "tool_name": "Bash",
                    "tool_use_id": "t",
                    "tool_input": {"command": "x"},
                    "tool_response": {"output": "z" * 100000},
                },
            )
            event_path = data / "logs" / record["recorded_at"][:10] / "events.jsonl"
            self.assertLessEqual(len(event_path.read_bytes().rstrip(b"\n")), 4096)
        self.assertTrue(record["input"]["truncated"])


if __name__ == "__main__":
    unittest.main()
