"""Deterministic mapping from internal directives to Codex Hook JSON."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from codex_tweaks.config import PluginConfig
from codex_tweaks.contracts import HookEvent
from codex_tweaks.directives import Directive, DirectiveKind


@dataclass(frozen=True)
class ProtocolOutput:
    """The one optional protocol object emitted on stdout."""

    payload: Mapping[str, Any] | None
    warnings: tuple[str, ...] = ()

    @property
    def kind(self) -> str:
        """Return ``empty`` or ``json`` for structured logging."""

        return "empty" if self.payload is None else "json"

    def to_bytes(self) -> bytes:
        """Serialize the protocol result as UTF-8 with exactly one trailing newline."""

        if self.payload is None:
            return b""
        text = json.dumps(self.payload, ensure_ascii=False, separators=(",", ":"))
        return (text + "\n").encode("utf-8")


def _first(directives: Iterable[Directive], kind: DirectiveKind) -> Directive | None:
    return next((directive for directive in directives if directive.kind is kind), None)


def _contexts(directives: Iterable[Directive]) -> str | None:
    values = [directive.context for directive in directives if directive.context]
    return "\n".join(values) if values else None


def _system_message(directives: Iterable[Directive]) -> str | None:
    values: list[str] = []
    for directive in directives:
        if directive.system_message:
            values.append(directive.system_message)
        elif directive.kind is DirectiveKind.SYSTEM_MESSAGE and directive.reason:
            values.append(directive.reason)
    return "\n".join(values) if values else None


def _with_system(payload: dict[str, Any], directives: tuple[Directive, ...]) -> dict[str, Any]:
    system_message = _system_message(directives)
    if system_message:
        payload["systemMessage"] = system_message
    return payload


def _hook_context(event_name: str, context: str) -> dict[str, Any]:
    return {
        "hookSpecificOutput": {
            "hookEventName": event_name,
            "additionalContext": context,
        }
    }


def _resolve_pre_tool(
    directives: tuple[Directive, ...], warnings: list[str]
) -> dict[str, Any] | None:
    denied = _first(directives, DirectiveKind.DENY_TOOL)
    if denied:
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": denied.reason or "Denied by hook.",
            }
        }
    rewrites = [directive for directive in directives if directive.kind is DirectiveKind.REWRITE_TOOL]
    if len(rewrites) > 1:
        warnings.append("multiple PreToolUse rewrites ignored in fail-open mode")
    elif len(rewrites) == 1:
        rewrite = rewrites[0]
        if rewrite.updated_input is None:
            warnings.append("PreToolUse rewrite without updated_input ignored")
        else:
            return {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "allow",
                    "updatedInput": dict(rewrite.updated_input),
                }
            }
    context = _contexts(directives)
    return _hook_context("PreToolUse", context) if context else None


def _resolve_permission(directives: tuple[Directive, ...]) -> dict[str, Any] | None:
    denied = _first(directives, DirectiveKind.APPROVAL_DENY)
    if denied:
        return {
            "hookSpecificOutput": {
                "hookEventName": "PermissionRequest",
                "decision": {"behavior": "deny", "message": denied.reason or "Denied by hook."},
            }
        }
    allowed = _first(directives, DirectiveKind.APPROVAL_ALLOW)
    if allowed:
        return {
            "hookSpecificOutput": {
                "hookEventName": "PermissionRequest",
                "decision": {"behavior": "allow"},
            }
        }
    return None


def _resolve_post_tool(directives: tuple[Directive, ...]) -> dict[str, Any] | None:
    stopped = _first(directives, DirectiveKind.STOP_PROCESSING)
    if stopped:
        return {"continue": False, "stopReason": stopped.reason or "Stopped by hook."}
    feedback = _first(directives, DirectiveKind.POST_TOOL_FEEDBACK)
    if feedback:
        return {"decision": "block", "reason": feedback.reason or "Tool output needs review."}
    context = _contexts(directives)
    return _hook_context("PostToolUse", context) if context else None


def _resolve_stop_event(directives: tuple[Directive, ...]) -> dict[str, Any]:
    stopped = _first(directives, DirectiveKind.STOP_AGENT)
    if stopped:
        return {"continue": False, "stopReason": stopped.reason or "Stop requested by hook."}
    continued = _first(directives, DirectiveKind.CONTINUE_AGENT)
    if continued:
        return {"decision": "block", "reason": continued.reason or "Continue the agent."}
    return {}


def resolve_output(
    event: HookEvent, directives: Iterable[Directive], config: PluginConfig
) -> ProtocolOutput:
    """Merge directives by event-specific precedence and emit only allowed fields."""

    del config  # v0.1 processors are PASS-only; the resolver remains unit-testable for future paths.
    ordered = tuple(directives)
    warnings: list[str] = []
    payload: dict[str, Any] | None = None

    if event.event_name in {"Stop", "SubagentStop"}:
        payload = _resolve_stop_event(ordered)
    elif event.event_name in {"SessionStart", "SubagentStart"}:
        context = _contexts(ordered)
        payload = _hook_context(event.event_name, context) if context else None
    elif event.event_name == "UserPromptSubmit":
        blocked = _first(ordered, DirectiveKind.BLOCK_PROMPT)
        if blocked:
            payload = {"decision": "block", "reason": blocked.reason or "Prompt blocked by hook."}
        else:
            context = _contexts(ordered)
            payload = _hook_context(event.event_name, context) if context else None
    elif event.event_name == "PreToolUse":
        payload = _resolve_pre_tool(ordered, warnings)
    elif event.event_name == "PermissionRequest":
        payload = _resolve_permission(ordered)
    elif event.event_name == "PostToolUse":
        payload = _resolve_post_tool(ordered)
    elif event.event_name in {"PreCompact", "PostCompact"}:
        stopped = _first(ordered, DirectiveKind.STOP_PROCESSING)
        if stopped:
            payload = {"continue": False, "stopReason": stopped.reason or "Stopped by hook."}

    if payload is not None:
        payload = _with_system(payload, ordered)
    elif _system_message(ordered) and event.event_name in {
        "SessionStart",
        "PreCompact",
        "PostCompact",
        "UserPromptSubmit",
        "SubagentStart",
        "SubagentStop",
        "Stop",
        "PreToolUse",
        "PermissionRequest",
        "PostToolUse",
    }:
        payload = {"systemMessage": _system_message(ordered)}

    return ProtocolOutput(payload=payload, warnings=tuple(warnings))


def fail_open_output(event: HookEvent | None) -> ProtocolOutput:
    """Return the event-safe v0.1 output after an internal failure."""

    if event is not None and event.event_name in {"Stop", "SubagentStop"}:
        return ProtocolOutput(payload={})
    return ProtocolOutput(payload=None)


def write_protocol_output(output: ProtocolOutput) -> None:
    """Write protocol bytes to stdout without diagnostics."""

    import sys

    data = output.to_bytes()
    if data:
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()
