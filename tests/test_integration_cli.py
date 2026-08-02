from __future__ import annotations

import concurrent.futures
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
LAUNCHER = ROOT / "bin" / "codex-tweaks"


def invoke(fixture: Path, plugin_data: Path) -> subprocess.CompletedProcess[bytes]:
    return invoke_bytes(fixture.read_bytes(), plugin_data)


def invoke_bytes(payload: bytes, plugin_data: Path) -> subprocess.CompletedProcess[bytes]:
    environment = os.environ.copy()
    environment.update({"PLUGIN_ROOT": str(ROOT), "PLUGIN_DATA": str(plugin_data)})
    return subprocess.run(
        [str(LAUNCHER)],
        input=payload,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=environment,
        cwd=ROOT,
        timeout=10,
        check=False,
    )


class IntegrationCliTests(unittest.TestCase):
    def test_all_known_fixtures_use_exact_noop_protocol_and_log_once(self) -> None:
        fixture_names = [
            "session_start.json",
            "session_end.json",
            "user_prompt_submit.json",
            "pre_tool_use.json",
            "permission_request.json",
            "post_tool_use.json",
            "pre_compact.json",
            "post_compact.json",
            "subagent_start.json",
            "subagent_stop.json",
            "stop.json",
        ]
        for fixture_name in fixture_names:
            with self.subTest(fixture=fixture_name), tempfile.TemporaryDirectory() as directory:
                data = Path(directory)
                completed = invoke(FIXTURES / fixture_name, data)
                expected = b"{}\n" if fixture_name in {"subagent_stop.json", "stop.json"} else b""
                self.assertEqual(completed.returncode, 0)
                self.assertEqual(completed.stdout, expected)
                self.assertEqual(completed.stderr, b"")
                event_files = list((data / "logs").glob("*/events.jsonl"))
                self.assertEqual(len(event_files), 1)
                lines = event_files[0].read_text(encoding="utf-8").splitlines()
                self.assertEqual(len(lines), 1)
                record = json.loads(lines[0])
                self.assertFalse(record["input"]["raw_captured"])
                self.assertFalse((event_files[0].parent / "raw-events.jsonl").exists())

    def test_unknown_event_is_empty_and_marked_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            completed = invoke(FIXTURES / "unknown_event.json", data)
            self.assertEqual(completed.returncode, 0)
            self.assertEqual(completed.stdout, b"")
            path = next((data / "logs").glob("*/events.jsonl"))
            record = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(record["processing"]["unknown_event"])

    def test_malformed_input_fails_open_without_traceback_or_protocol_noise(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            completed = invoke(FIXTURES / "malformed.txt", data)
            self.assertEqual(completed.returncode, 0)
            self.assertEqual(completed.stdout, b"")
            self.assertEqual(completed.stderr, b"")
            error_path = next((data / "logs").glob("*/errors.jsonl"))
            error = json.loads(error_path.read_text(encoding="utf-8"))
            self.assertEqual(error["error"]["error_type"], "InvalidHookInput")
            self.assertNotIn('"broken"', json.dumps(error))

    def test_internal_logging_failure_still_uses_recognized_stop_protocol(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data_file = Path(directory) / "not-a-directory"
            data_file.write_text("occupied", encoding="utf-8")
            completed = invoke(FIXTURES / "stop.json", data_file)
        self.assertEqual(completed.returncode, 0)
        self.assertEqual(completed.stdout, b"{}\n")
        self.assertEqual(completed.stderr, b"")

    def test_stdin_over_four_mib_is_bounded_and_marked(self) -> None:
        base = (FIXTURES / "stop.json").read_bytes()
        payload = base + (b" " * ((4 * 1024 * 1024 + 1) - len(base)))
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            completed = invoke_bytes(payload, data)
            self.assertEqual(completed.returncode, 0)
            self.assertEqual(completed.stdout, b"{}\n")
            event_path = next((data / "logs").glob("*/events.jsonl"))
            record = json.loads(event_path.read_text(encoding="utf-8"))
        self.assertTrue(record["input"]["truncated"])
        self.assertIn("stdin_truncated=true", record["processing"]["warnings"])

    def test_fifty_concurrent_processes_never_interleave_jsonl(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            fixture = FIXTURES / "stop.json"
            with concurrent.futures.ThreadPoolExecutor(max_workers=16) as executor:
                completed = list(executor.map(lambda _: invoke(fixture, data), range(50)))
            self.assertTrue(all(item.returncode == 0 for item in completed))
            self.assertTrue(all(item.stdout == b"{}\n" for item in completed))

            records = []
            for path in (data / "logs").glob("*/events.jsonl"):
                for line in path.read_text(encoding="utf-8").splitlines():
                    records.append(json.loads(line))
            spooled = []
            for path in (data / "spool").glob("events-*.json"):
                spooled.append(json.loads(path.read_text(encoding="utf-8")))
            self.assertEqual(len(records) + len(spooled), 50)

    def test_launcher_is_executable(self) -> None:
        self.assertTrue(os.access(LAUNCHER, os.X_OK))


if __name__ == "__main__":
    unittest.main()
