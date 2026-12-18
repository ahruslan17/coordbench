"""Token accounting for one archived run (E15 §1).

Two independent records exist for each role:

- Opus writes Claude Code ``--output-format stream-json`` events to
  ``logs/opus/stream.jsonl`` and also keeps the session transcript under
  ``logs/opus/projects/**.jsonl``. Assistant events carry per-turn usage, the
  final ``result`` event carries the aggregate.
- DeepSeek usage is recorded by hostd per executor message in
  ``logs/usage.jsonl`` and, independently, in OpenCode's session data copied to
  ``logs/deepseek/``.

The primary source is summed and the other one is kept as a cross-check. A
disagreement of more than 1 % is flagged; both documents remain in the output.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from . import archive as archive_lib

FIELDS = ("input", "output", "cache_read", "cache_write", "reasoning")
OPUS_STREAM = Path("logs") / "opus" / "stream.jsonl"
OPUS_PROJECTS = Path("logs") / "opus" / "projects"
DEEPSEEK_USAGE = Path("logs") / "usage.jsonl"
DEEPSEEK_LOGS = Path("logs") / "deepseek"
CROSS_CHECK_LIMIT = 0.01


@dataclass
class Usage:
    """Token counters plus the number of calls/turns they came from."""

    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_write: int = 0
    reasoning: int = 0
    calls: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    def add(self, other: "Usage") -> None:
        for name in FIELDS:
            setattr(self, name, getattr(self, name) + getattr(other, name))
        self.calls += other.calls

    def add_values(self, values: dict[str, Any]) -> None:
        for name in FIELDS:
            value = values.get(name)
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                setattr(self, name, getattr(self, name) + int(value))

    def total(self) -> int:
        return sum(int(getattr(self, name)) for name in FIELDS)

    def as_dict(self) -> dict[str, Any]:
        return {name: int(getattr(self, name)) for name in FIELDS} | {"calls": int(self.calls)}


def _number(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    return 0


def usage_from_raw(raw: Any) -> dict[str, int]:
    """Normalise Claude/OpenCode token records to the five E15 counters."""
    if not isinstance(raw, dict):
        return {}
    cache = raw.get("cache") if isinstance(raw.get("cache"), dict) else {}
    input_tokens = raw.get("input_tokens", raw.get("input"))
    output_tokens = raw.get("output_tokens", raw.get("output"))
    cache_read = raw.get(
        "cache_read_input_tokens", raw.get("cache_read", cache.get("read"))
    )
    cache_write = raw.get(
        "cache_creation_input_tokens", raw.get("cache_write", cache.get("write"))
    )
    reasoning = raw.get("reasoning")
    if not any(
        value is not None
        for value in (input_tokens, output_tokens, cache_read, cache_write, reasoning)
    ):
        return {}
    return {
        "input": _number(input_tokens),
        "output": _number(output_tokens),
        "cache_read": _number(cache_read),
        "cache_write": _number(cache_write),
        "reasoning": _number(reasoning),
    }


def _events(path: Path) -> Iterable[dict[str, Any]]:
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    events: list[dict[str, Any]] = []
    for line in lines:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def _event_usage(event: dict[str, Any]) -> dict[str, int]:
    """Usage of one Claude Code event, if it carries any."""
    message = event.get("message")
    if isinstance(message, dict):
        values = usage_from_raw(message.get("usage"))
        if values:
            return values
    return usage_from_raw(event.get("usage"))


def _is_assistant(event: dict[str, Any]) -> bool:
    if event.get("type") == "assistant":
        return True
    message = event.get("message")
    return isinstance(message, dict) and message.get("role") == "assistant"


def _is_result(event: dict[str, Any]) -> bool:
    return event.get("type") == "result"


def parse_opus_events(path: Path) -> Usage:
    """Sum assistant usage; fall back to the final result event."""
    usage = Usage()
    result_usage = Usage()
    turns = 0
    for event in _events(path):
        values = _event_usage(event)
        if not values:
            continue
        if _is_assistant(event):
            usage.add_values(values)
            usage.calls += 1
            turns += 1
        elif _is_result(event):
            result_usage.add_values(values)
            result_usage.calls = max(result_usage.calls, _number(event.get("num_turns")))
    if usage.calls == 0 and turns == 0:
        usage = result_usage
    else:
        usage.calls = turns
        usage.extra["result"] = result_usage.as_dict()
    return usage


def parse_opus_projects(root: Path) -> Usage:
    """Cross-check transcript: sum assistant usage in every project jsonl file."""
    root = Path(root)
    if not root.is_dir():
        return Usage()
    usage = Usage()
    for path in sorted(root.rglob("*.jsonl")):
        part = parse_opus_events(path)
        usage.add(part)
    return usage


def parse_deepseek_usage(path: Path) -> Usage:
    """hostd's per-message records from ``logs/usage.jsonl``."""
    usage = Usage()
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return usage
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(record, dict):
            continue
        usage.add_values(usage_from_raw(record.get("tokens")))
        usage.calls += 1
    return usage


def _walk_token_dicts(value: Any) -> Iterable[dict[str, Any]]:
    if isinstance(value, dict):
        tokens = value.get("tokens")
        if isinstance(tokens, dict):
            yield tokens
            return
        for item in value.values():
            yield from _walk_token_dicts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_token_dicts(item)


def parse_opencode_sessions(root: Path) -> Usage:
    """OpenCode's own message records copied into ``logs/deepseek/``."""
    root = Path(root)
    usage = Usage()
    if not root.is_dir():
        return usage
    for path in sorted(root.rglob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for tokens in _walk_token_dicts(payload):
            values = usage_from_raw(tokens)
            if not values:
                continue
            usage.add_values(values)
            usage.calls += 1
    return usage


def _relative_difference(left: Usage, right: Usage) -> float:
    if left.total() == 0 and right.total() == 0:
        return 0.0
    return abs(left.total() - right.total()) / max(left.total(), right.total(), 1)


def cross_check(primary: Usage, secondary: Usage) -> dict[str, Any]:
    difference = _relative_difference(primary, secondary)
    present = primary.calls > 0 or secondary.calls > 0
    return {
        "primary": primary.as_dict(),
        "secondary": secondary.as_dict(),
        "relative_difference": round(difference, 6),
        "flag": bool(present and primary.calls > 0 and secondary.calls > 0
                     and difference > CROSS_CHECK_LIMIT),
    }


def _opus_usage(archive: Path) -> tuple[Usage, dict[str, Any]]:
    stream = parse_opus_events(Path(archive) / OPUS_STREAM)
    projects = parse_opus_projects(Path(archive) / OPUS_PROJECTS)
    return stream, cross_check(stream, projects)


def _deepseek_usage(archive: Path) -> tuple[Usage, dict[str, Any]]:
    primary = parse_deepseek_usage(Path(archive) / DEEPSEEK_USAGE)
    secondary = parse_opencode_sessions(Path(archive) / DEEPSEEK_LOGS)
    return primary, cross_check(primary, secondary)


def _planner_usage(archive: Path) -> Usage:
    usage, _ = _opus_usage(Path(archive))
    return usage


def _planner_paths(
    planner_archive: Path | Iterable[Path] | None,
    planner_archives: Iterable[Path] | None,
) -> list[Path]:
    values: list[Path] = []
    for source in (planner_archive, planner_archives):
        if source is None:
            continue
        if isinstance(source, (str, Path)):
            values.append(Path(source))
        else:
            values.extend(Path(item) for item in source)
    return sorted(set(values))


def collect_tokens(
    archive: Path,
    *,
    planner_archive: Path | Iterable[Path] | None = None,
    planner_archives: Iterable[Path] | None = None,
) -> dict[str, Any]:
    """Token document of one run.

    ``planner_archives`` are every APLAN(-FINE) attempt of the same task: their
    summed Opus cost is stored under ``planner`` for every mode-A execution run,
    separately from the lead's own cost. ``planner_archive`` is the same
    argument for a single attempt.
    """
    archive = Path(archive)
    manifest = archive_lib.load_manifest(archive)
    condition = str(manifest.get("condition") or "")
    opus, opus_check = _opus_usage(archive)
    executor, executor_check = _deepseek_usage(archive)
    planner_paths = _planner_paths(planner_archive, planner_archives)

    roles = {
        "lead": Usage(),
        "planner": Usage(),
        "executor": executor,
    }
    planner_shared = False
    planner_attempts = 0
    if archive_lib.condition_is_planner(condition):
        roles["planner"] = opus
        planner_attempts = 1
    else:
        roles["lead"] = opus
        if planner_paths and archive_lib.condition_is_a_run(condition):
            for path in planner_paths:
                roles["planner"].add(_planner_usage(path))
            planner_shared = True
            planner_attempts = len(planner_paths)

    flags: list[str] = []
    if opus_check["flag"]:
        flags.append("opus_token_cross_check")
    if executor_check["flag"]:
        flags.append("deepseek_token_cross_check")
    return {
        "roles": {name: usage.as_dict() for name, usage in roles.items()},
        "planner_shared": planner_shared,
        "planner_attempts": planner_attempts,
        "checks": {"opus": opus_check, "deepseek": executor_check},
        "flags": flags,
    }


__all__ = [
    "Usage",
    "collect_tokens",
    "cross_check",
    "parse_deepseek_usage",
    "parse_opencode_sessions",
    "parse_opus_events",
    "parse_opus_projects",
    "usage_from_raw",
]
