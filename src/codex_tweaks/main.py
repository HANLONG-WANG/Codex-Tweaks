"""Hook command entry point with strict protocol/diagnostic separation."""

from __future__ import annotations

import sys
import time
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from codex_tweaks.config import PluginConfig, load_config
from codex_tweaks.contracts import HookEvent, normalize_event, parse_json_object
from codex_tweaks.dispatcher import dispatch
from codex_tweaks.event_log import append_error_log, append_event_log
from codex_tweaks.output_resolver import (
    fail_open_output,
    resolve_output,
    write_protocol_output,
)
from codex_tweaks.runtime import RuntimeContext


MAX_STDIN_BYTES = 4 * 1024 * 1024


def read_stdin_limited(limit: int = MAX_STDIN_BYTES) -> tuple[bytes, bool]:
    """Read at most ``limit`` stdin bytes and report whether more data existed."""

    data = sys.stdin.buffer.read(limit + 1)
    return data[:limit], len(data) > limit


def main() -> int:
    """Run one fail-open lifecycle invocation."""

    started = time.monotonic()
    runtime = RuntimeContext.from_environment()
    event: HookEvent | None = None
    config: PluginConfig | None = None
    stdin_truncated = False
    try:
        raw_stdin, stdin_truncated = read_stdin_limited()
        payload = parse_json_object(raw_stdin)
        event = normalize_event(payload)
        config = load_config(runtime)
        dispatch_result = dispatch(event, runtime, config)
        output = resolve_output(event, dispatch_result.directives, config)
        append_event_log(
            event,
            dispatch_result,
            output,
            started,
            runtime,
            config,
            stdin_truncated=stdin_truncated,
        )
        try:
            write_protocol_output(output)
        except OSError:
            pass
        return 0
    except Exception as exc:
        append_error_log(
            exc,
            event,
            started,
            runtime,
            config,
            stdin_truncated=stdin_truncated,
        )
        try:
            write_protocol_output(fail_open_output(event))
        except OSError:
            pass
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
