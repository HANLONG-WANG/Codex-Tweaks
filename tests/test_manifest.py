from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from codex_tweaks import __version__
from codex_tweaks.contracts import EVENT_FIELDS


ROOT = Path(__file__).resolve().parents[1]


class ManifestTests(unittest.TestCase):
    def test_every_json_file_parses(self) -> None:
        for path in ROOT.rglob("*.json"):
            if ".git" in path.parts:
                continue
            with self.subTest(path=path.relative_to(ROOT)):
                json.loads(path.read_text(encoding="utf-8"))

    def test_manifest_identity_and_version(self) -> None:
        manifest = json.loads(
            (ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["name"], "codex-tweaks")
        self.assertEqual(manifest["version"], __version__)
        self.assertEqual(manifest["hooks"], "./hooks/hooks.json")

    def test_all_hooks_use_one_dispatcher_with_safe_matchers(self) -> None:
        config = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        hooks = config["hooks"]
        self.assertEqual(set(hooks), set(EVENT_FIELDS))
        commands = set()
        for event_name, groups in hooks.items():
            self.assertEqual(len(groups), 1)
            self.assertEqual(len(groups[0]["hooks"]), 1)
            command = groups[0]["hooks"][0]
            self.assertEqual(command["type"], "command")
            self.assertNotIn("statusMessage", command)
            commands.add(command["command"])
            if event_name == "SessionEnd":
                self.assertLessEqual(command["timeout"], 3)
        self.assertEqual(commands, {'"${PLUGIN_ROOT}/bin/codex-tweaks"'})
        self.assertNotIn("matcher", hooks["UserPromptSubmit"][0])
        self.assertNotIn("matcher", hooks["Stop"][0])

    def test_version_validation_script(self) -> None:
        completed = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validate-version.py")],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
