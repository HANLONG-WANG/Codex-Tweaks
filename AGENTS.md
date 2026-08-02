# Codex Tweaks repository constraints

- This repository is a Hook-only, observe-only plugin for v0.1.
- Never write diagnostics, tracebacks, configuration, or log content to `stdout`; it is reserved exclusively for Codex Hook protocol output.
- Do not enable prompt blocking, tool denial or rewriting, automatic approval, post-tool interruption, or agent continuation in v0.1. Every processor must return `PASS` by default.
- Fail open on every internal error. `Stop` and `SubagentStop` must still emit exactly `{}` as compact JSON followed by one newline once the event is known; other no-op events emit no stdout bytes.
- Do not execute or import commands, code, templates, or Python modules from Hook input or the session `cwd`.
- Do not read transcript contents in v0.1. Treat `transcript_path` only as an observed field.
- Keep all writable plugin state beneath `PLUGIN_DATA`; do not add network access, external services, databases, or child processes.
- When adding a lifecycle event, update `contracts.py`, the explicit `HANDLERS` registry, output protocol validation, one fixture, unit tests, integration tests, README, and Hook registration as applicable.
- Preserve unknown input fields and keep output event-specific and strict.
- Runtime code uses only Python 3.10+ standard library modules. Tests use `unittest`.
- Keep `src/codex_tweaks/__init__.py` as the canonical runtime version source; run `scripts/validate-version.py` to detect required metadata drift.
- Run `python3 -m unittest discover -v`, JSON parsing checks, the smoke test, and executable-bit checks before handoff.
