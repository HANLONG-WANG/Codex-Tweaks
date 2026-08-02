from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from codex_tweaks.config import load_config
from codex_tweaks.runtime import RuntimeContext


ROOT = Path(__file__).resolve().parents[1]


class ConfigTests(unittest.TestCase):
    def runtime(self, data: Path) -> RuntimeContext:
        return RuntimeContext(plugin_root=ROOT, plugin_data=data, pid=1, environment={})

    def test_missing_config_uses_observe_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = load_config(self.runtime(Path(directory)))
        self.assertEqual(config.mode, "observe")
        self.assertTrue(config.logging_enabled)
        self.assertFalse(config.capture_raw)

    def test_valid_override_and_unknown_fields_are_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "config.json").write_text(
                json.dumps(
                    {
                        "logging": {"retention_days": 3},
                        "future": {"preserved": True},
                    }
                ),
                encoding="utf-8",
            )
            config = load_config(self.runtime(data))
        self.assertEqual(config.retention_days, 3)
        self.assertTrue(config.values["future"]["preserved"])
        self.assertTrue(any("unknown config field preserved" in item for item in config.warnings))

    def test_invalid_json_falls_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "config.json").write_text("{invalid", encoding="utf-8")
            config = load_config(self.runtime(data))
        self.assertEqual(config.retention_days, 14)
        self.assertTrue(any("invalid config" in item for item in config.warnings))

    def test_invalid_types_are_ignored_and_behavior_flags_forced_safe(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            (data / "config.json").write_text(
                json.dumps(
                    {
                        "mode": "enforce",
                        "logging": {
                            "enabled": "yes",
                            "retention_days": 2,
                            "capture_transcript": True,
                        },
                        "safety": {"fail_open": False, "allow_network": True},
                        "features": {"policy_engine": True},
                    }
                ),
                encoding="utf-8",
            )
            config = load_config(self.runtime(data))
        self.assertEqual(config.mode, "observe")
        self.assertTrue(config.logging_enabled)
        self.assertEqual(config.retention_days, 2)
        self.assertTrue(config.section("safety")["fail_open"])
        self.assertFalse(config.section("safety")["allow_network"])
        self.assertFalse(config.section("features")["policy_engine"])
        self.assertFalse(config.section("logging")["capture_transcript"])


if __name__ == "__main__":
    unittest.main()
