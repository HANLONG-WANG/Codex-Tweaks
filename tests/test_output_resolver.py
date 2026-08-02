from __future__ import annotations

import unittest
from types import MappingProxyType

from codex_tweaks.config import PluginConfig
from codex_tweaks.contracts import normalize_event
from codex_tweaks.directives import Directive, DirectiveKind, PASS_DIRECTIVE
from codex_tweaks.output_resolver import fail_open_output, resolve_output


CONFIG = PluginConfig(values=MappingProxyType({"mode": "observe"}))


def event(name: str):
    return normalize_event({"hook_event_name": name})


class OutputResolverTests(unittest.TestCase):
    def test_noop_output_table(self) -> None:
        names = [
            "SessionStart",
            "SessionEnd",
            "UserPromptSubmit",
            "PreToolUse",
            "PermissionRequest",
            "PostToolUse",
            "PreCompact",
            "PostCompact",
            "SubagentStart",
            "SubagentStop",
            "Stop",
            "FutureEvent",
        ]
        for name in names:
            with self.subTest(name=name):
                data = resolve_output(event(name), [PASS_DIRECTIVE], CONFIG).to_bytes()
                self.assertEqual(data, b"{}\n" if name in {"Stop", "SubagentStop"} else b"")

    def test_context_concatenates_in_processor_order(self) -> None:
        directives = [
            Directive(DirectiveKind.ADD_CONTEXT, context="first"),
            Directive(DirectiveKind.ADD_CONTEXT, context="second"),
        ]
        payload = resolve_output(event("SessionStart"), directives, CONFIG).payload
        self.assertEqual(payload["hookSpecificOutput"]["additionalContext"], "first\nsecond")

    def test_pre_tool_deny_beats_rewrite_and_context(self) -> None:
        directives = [
            Directive(DirectiveKind.REWRITE_TOOL, updated_input={"command": "safe"}),
            Directive(DirectiveKind.DENY_TOOL, reason="denied"),
            Directive(DirectiveKind.ADD_CONTEXT, context="note"),
        ]
        payload = resolve_output(event("PreToolUse"), directives, CONFIG).payload
        specific = payload["hookSpecificOutput"]
        self.assertEqual(specific["permissionDecision"], "deny")
        self.assertNotIn("updatedInput", specific)

    def test_pre_tool_rewrite_is_always_allow(self) -> None:
        directive = Directive(DirectiveKind.REWRITE_TOOL, updated_input={"command": "echo safe"})
        payload = resolve_output(event("PreToolUse"), [directive], CONFIG).payload
        specific = payload["hookSpecificOutput"]
        self.assertEqual(specific["permissionDecision"], "allow")
        self.assertEqual(specific["updatedInput"], {"command": "echo safe"})

    def test_multiple_rewrites_fail_open_and_are_ignored(self) -> None:
        directives = [
            Directive(DirectiveKind.REWRITE_TOOL, updated_input={"command": "one"}),
            Directive(DirectiveKind.REWRITE_TOOL, updated_input={"command": "two"}),
        ]
        output = resolve_output(event("PreToolUse"), directives, CONFIG)
        self.assertIsNone(output.payload)
        self.assertIn("multiple PreToolUse rewrites ignored in fail-open mode", output.warnings)

    def test_permission_request_uses_only_current_supported_shape(self) -> None:
        directive = Directive(
            DirectiveKind.APPROVAL_DENY,
            reason="no",
            updated_input={"command": "must-not-appear"},
            metadata={"updatedPermissions": {}},
        )
        payload = resolve_output(event("PermissionRequest"), [directive], CONFIG).payload
        rendered = str(payload)
        self.assertIn("'behavior': 'deny'", rendered)
        self.assertNotIn("updatedInput", rendered)
        self.assertNotIn("updatedPermissions", rendered)
        self.assertNotIn("interrupt", rendered)

    def test_post_tool_feedback_does_not_claim_side_effect_reversal(self) -> None:
        directive = Directive(DirectiveKind.POST_TOOL_FEEDBACK, reason="review output")
        payload = resolve_output(event("PostToolUse"), [directive], CONFIG).payload
        self.assertEqual(payload, {"decision": "block", "reason": "review output"})
        self.assertNotIn("undo", str(payload).lower())
        self.assertNotIn("revert", str(payload).lower())

    def test_stop_priority_and_fail_open(self) -> None:
        directives = [
            Directive(DirectiveKind.CONTINUE_AGENT, reason="continue"),
            Directive(DirectiveKind.STOP_AGENT, reason="stop"),
        ]
        self.assertEqual(
            resolve_output(event("Stop"), directives, CONFIG).payload,
            {"continue": False, "stopReason": "stop"},
        )
        self.assertEqual(fail_open_output(event("Stop")).to_bytes(), b"{}\n")
        self.assertEqual(fail_open_output(event("PreToolUse")).to_bytes(), b"")


if __name__ == "__main__":
    unittest.main()
