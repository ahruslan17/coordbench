#!/usr/bin/env python3
"""E14 §4: audit one archived run and write ``audit.json`` next to ``grade.json``.

    python sandbox/audit.py --archive <runs-root>/archive/<run_id>

The audit reports four things:

- ``lead_wrote_code`` — a commit in ``work`` not authored by ``executor`` that
  changes files outside ``plan/`` and ``spec*.md`` (the initial ``task`` commit
  and the history before it are excluded);
- the final ``STATUS`` line from ``logs/opus/stream.jsonl``;
- the number of executor tasks, verdicts and applies;
- which ``--attach`` files each task used, and whether the condition allows
  them (D: nothing, G: graph only, C: contracts only, GC: both).

Bus messages are read from ``<archive>/bus`` when present; otherwise the audit
parses the lead's ``cb`` calls out of the stream log, because the archive keeps
the work tarball and logs but not the live bus directory. Nothing is called and
nothing is written outside the archive.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator, Sequence

AUDIT_NAME = "audit.json"
WORK_TARBALL = "work.tar.gz"
MANIFEST = "manifest.json"
COMPLETE = "COMPLETE"
STREAM = Path("logs") / "opus" / "stream.jsonl"
STATUS_RE = re.compile(r"STATUS:\s*(DONE|GAVE_UP)")
SHELL_SPLIT_RE = re.compile(r"&&|\|\||;|\n|\|")

HERE = Path(__file__).resolve().parent
if str(HERE / "conditions") not in sys.path:
    sys.path.insert(0, str(HERE / "conditions"))

import plan_tools  # noqa: E402

ATTACH_ALLOWED = {
    "": frozenset(),
    "D": frozenset(),
    "G": frozenset({"graph"}),
    "C": frozenset({"contracts"}),
    "GC": frozenset({"graph", "contracts"}),
}
REQUEST_KINDS = ("task", "verdict", "question")
TASK_COMMIT_SUBJECT = "task"
TASK_COMMIT_AUTHOR = "CoordBench"


class AuditError(RuntimeError):
    """The archive cannot be audited."""


# ----------------------------------------------------------------------- utils


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temp.replace(path)


def final_status(text: str) -> str | None:
    """Last ``STATUS: DONE|GAVE_UP`` in the stream log."""
    matches = STATUS_RE.findall(text)
    return matches[-1] if matches else None


def condition_suffix(condition: str) -> str:
    """``A-GC@s4`` -> ``GC``; baselines have no attachment suffix."""
    value = str(condition or "").strip().upper()
    if "-" not in value:
        return ""
    suffix = value.rsplit("-", 1)[-1].split("@", 1)[0]
    return suffix if suffix in ATTACH_ALLOWED else ""


def attach_kind(path: str) -> str:
    value = str(path).strip().replace("\\", "/")
    while value.startswith("./"):
        value = value[2:]
    if value.startswith("plan/"):
        value = value[len("plan/"):]
    if value == "graph.json" or value.startswith("graph/"):
        return "graph"
    if value.startswith("contracts/"):
        return "contracts"
    return "other"


def condition_level(condition: str) -> str | None:
    """``A-GC@s4`` -> ``s4``; plain conditions have no granularity level."""
    value = str(condition or "").strip()
    return value.split("@", 1)[1].strip().lower() if "@" in value else None


def plan_relative(path: str) -> str:
    """An attach path relative to ``plan/`` (``plan/graph/s1.json`` -> ``graph/s1.json``)."""
    value = str(path).strip().replace("\\", "/")
    while value.startswith("./"):
        value = value[2:]
    if value.startswith("plan/"):
        value = value[len("plan/"):]
    return value


def level_plan_dir(
    archive: Path,
    manifest: dict[str, Any],
    plans_root: Path | None = None,
) -> Path | None:
    """The plan directory of a level run, if it can be found next to the archive."""
    level = condition_level(str(manifest.get("condition") or ""))
    if level is None:
        return None
    task_id = str(manifest.get("task_id") or Path(archive).name.split("__")[0])
    root = (
        Path(plans_root)
        if plans_root is not None
        else Path(archive).resolve().parent.parent / "plans"
    )
    candidate = root / task_id / level
    return candidate if (candidate / plan_tools.SUBTASKS).is_file() else None


# ------------------------------------------------------------------- git audit


def git(work: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(work), capture_output=True, text=True, check=False
    )
    if proc.returncode != 0:
        raise AuditError(f"git {args[0]} failed: {(proc.stderr or proc.stdout).strip()[:500]}")
    return proc.stdout


@dataclass(frozen=True)
class Commit:
    sha: str
    author: str
    subject: str
    files: tuple[str, ...]


def git_commits(work: Path) -> list[Commit]:
    raw = git(work, "log", "--reverse", "--format=%H%x1f%an%x1f%s")
    commits: list[Commit] = []
    for line in raw.splitlines():
        parts = line.split("\x1f")
        if len(parts) != 3:
            continue
        sha, author, subject = parts
        files = tuple(
            item
            for item in git(work, "diff-tree", "--no-commit-id", "--name-only", "-r", sha).splitlines()
            if item.strip()
        )
        commits.append(Commit(sha=sha, author=author, subject=subject, files=files))
    return commits


def is_task_commit(commit: Commit) -> bool:
    return commit.subject == TASK_COMMIT_SUBJECT and commit.author == TASK_COMMIT_AUTHOR


def allowed_path(path: str) -> bool:
    return path.startswith("plan/") or fnmatch.fnmatch(path, "spec*.md")


def lead_wrote_code(commits: Sequence[Commit]) -> dict[str, Any]:
    start = 0
    for index, commit in enumerate(commits):
        if is_task_commit(commit):
            start = index + 1
            break
    offending = []
    for commit in commits[start:]:
        if commit.author == "executor":
            continue
        changed = [path for path in commit.files if not allowed_path(path)]
        if changed:
            offending.append(
                {
                    "sha": commit.sha,
                    "author": commit.author,
                    "subject": commit.subject,
                    "files": sorted(changed),
                }
            )
    return {"flag": bool(offending), "commits": offending}


# ------------------------------------------------------------------ attachments


def _walk_commands(value: Any) -> Iterator[str]:
    """Every ``tool_use.input.command`` string anywhere in a stream event."""
    if isinstance(value, dict):
        if value.get("type") == "tool_use" and isinstance(value.get("input"), dict):
            command = value["input"].get("command")
            if isinstance(command, str):
                yield command
        for item in value.values():
            yield from _walk_commands(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_commands(item)


def stream_commands(stream: Path) -> list[str]:
    commands: list[str] = []
    try:
        lines = Path(stream).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return commands
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        commands.extend(_walk_commands(event))
    return commands


def _cb_calls(command: str) -> list[dict[str, Any]]:
    """The ``cb send`` / ``cb reply`` calls hidden in one shell command."""
    calls: list[dict[str, Any]] = []
    for segment in SHELL_SPLIT_RE.split(command):
        try:
            tokens = shlex.split(segment, comments=False)
        except ValueError:
            continue
        index = next(
            (
                position
                for position, token in enumerate(tokens)
                if token == "cb" or token.endswith("/cb")
            ),
            None,
        )
        if index is None or index + 1 >= len(tokens):
            continue
        verb = tokens[index + 1]
        if verb not in ("send", "reply"):
            continue
        attach: list[str] = []
        kind = ""
        position = index + 2
        while position < len(tokens):
            token = tokens[position]
            if token == "--attach" and position + 1 < len(tokens):
                attach.append(tokens[position + 1])
                position += 2
                continue
            if token.startswith("--attach="):
                attach.append(token.split("=", 1)[1])
            elif token == "--kind" and position + 1 < len(tokens):
                kind = tokens[position + 1]
                position += 2
                continue
            elif token.startswith("--kind="):
                kind = token.split("=", 1)[1]
            position += 1
        calls.append(
            {
                "id": None,
                "kind": "task" if verb == "send" else (kind or "verdict"),
                "attach": attach,
            }
        )
    return calls


def load_messages(archive: Path) -> tuple[list[dict[str, Any]], str]:
    """Requests from ``archive/bus`` if archived, otherwise from the stream log."""
    bus = Path(archive) / "bus"
    messages: list[dict[str, Any]] = []
    if bus.is_dir():
        seen: set[str] = set()
        paths = []
        for folder in ("outbox", "sent", "failed"):
            paths.extend(sorted((bus / folder).glob("*.json")))
        paths.extend(sorted((bus / "inbox").glob("*/message.json")))
        for path in paths:
            message = read_json(path)
            message_id = str(message.get("id") or "")
            if not message_id or message_id in seen:
                continue
            seen.add(message_id)
            if message.get("kind") in REQUEST_KINDS:
                messages.append(
                    {
                        "id": message_id,
                        "kind": message.get("kind"),
                        "attach": list((message.get("meta") or {}).get("attach") or []),
                    }
                )
        if messages:
            return messages, "bus"
    stream = Path(archive) / STREAM
    return _cb_calls_from_stream(stream), "stream"


def _cb_calls_from_stream(stream: Path) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    for command in stream_commands(stream):
        messages.extend(_cb_calls(command))
    return messages


def check_attach(
    messages: Sequence[dict[str, Any]],
    condition: str,
    plan_dir: Path | None = None,
) -> dict[str, Any]:
    allowed = ATTACH_ALLOWED.get(condition_suffix(condition), frozenset())
    subtasks: list[str] | None = None
    if plan_dir is not None:
        try:
            subtasks = [item["id"] for item in plan_tools.load_subtasks(plan_dir)]
        except plan_tools.PlanError:
            subtasks = None

    tasks: list[dict[str, Any]] = []
    violations: list[dict[str, Any]] = []
    position = 0
    for message in messages:
        if message.get("kind") != "task":
            continue
        attached = [str(item) for item in message.get("attach") or []]
        label = str(message.get("id") or f"task_{len(tasks) + 1}")
        exact: set[str] | None = None
        subtask = None
        if subtasks is not None and position < len(subtasks):
            subtask = subtasks[position]
            exact = {f"{plan_tools.GRAPH_DIR}/{subtask}.json"}
            try:
                exact.update(plan_tools.contract_files(plan_dir, subtask))
            except plan_tools.PlanError:
                exact = None
        position += 1

        if exact is not None:
            bad = [item for item in attached if plan_relative(item) not in exact]
        else:
            bad = [item for item in attached if attach_kind(item) not in allowed]
        entry = {"task_id": label, "attach": attached}
        if subtask is not None:
            entry["subtask"] = subtask
        tasks.append(entry)
        if bad:
            violations.append(
                {
                    "task_id": label,
                    "subtask": subtask,
                    "attached": attached,
                    "allowed": sorted(exact) if exact is not None else sorted(allowed),
                    "reason": (
                        "attachment not allowed for this subtask: " + ", ".join(bad)
                        if exact is not None
                        else "attachment kind not allowed for this condition: "
                        + ", ".join(bad)
                    ),
                }
            )
    return {
        "source": None,
        "tasks": tasks,
        "violations": violations,
        "allowed": sorted(allowed),
        "plan": str(plan_dir) if plan_dir is not None else None,
    }


# ------------------------------------------------------------------ extraction


def unpack_work(archive: Path, target: Path) -> Path:
    tarball = Path(archive) / WORK_TARBALL
    if not tarball.is_file():
        raise AuditError(f"no {WORK_TARBALL} in {archive}")
    target.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tarball, "r:gz") as handle:
        try:
            handle.extractall(target, filter="data")
        except TypeError:  # Python without extraction filters
            handle.extractall(target)
    work = target / "work"
    if not work.is_dir():
        raise AuditError(f"{tarball} has no work/ member")
    return work


# ------------------------------------------------------------------------ audit


def audit_archive(
    archive: Path,
    *,
    work_dir: Path | None = None,
    plans_root: Path | None = None,
) -> dict[str, Any]:
    """Audit one archive and write ``audit.json``; return the document."""
    archive = Path(archive)
    if not (archive / COMPLETE).is_file():
        raise AuditError(f"archive is not COMPLETE: {archive}")
    manifest = read_json(archive / MANIFEST)
    condition = str(manifest.get("condition") or "")
    stream = archive / STREAM
    status = final_status(stream.read_text(encoding="utf-8", errors="replace")) \
        if stream.is_file() else None
    messages, source = load_messages(archive)
    plan_dir = level_plan_dir(archive, manifest, plans_root)

    temporary = None
    if work_dir is None:
        temporary = tempfile.TemporaryDirectory(prefix=f"cb-audit-{archive.name}-")
        work = unpack_work(archive, Path(temporary.name))
    else:
        work = Path(work_dir)

    try:
        commits = git_commits(work)
    finally:
        if temporary is not None:
            temporary.cleanup()

    applies = sum(
        1 for commit in commits if commit.author == "executor" and commit.subject.startswith("apply ")
    )
    attach = check_attach(messages, condition, plan_dir)
    attach["source"] = source

    document = {
        "run_id": archive.name,
        "condition": condition,
        "checked_at": now_iso(),
        "status": status,
        "message_source": source,
        "lead_wrote_code": lead_wrote_code(commits),
        "counts": {
            "executor_tasks": sum(1 for item in messages if item.get("kind") == "task"),
            "verdicts": sum(1 for item in messages if item.get("kind") == "verdict"),
            "applies": applies,
        },
        "attach": attach,
    }
    write_json_atomic(archive / AUDIT_NAME, document)
    return document


# -------------------------------------------------------------------------- CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="audit.py", description="Audit one COMPLETE run archive (E14 §4)."
    )
    parser.add_argument("--archive", required=True, help="archive/<run_id>")
    parser.add_argument(
        "--plans-root",
        default=None,
        help="frozen plans directory (default: <runs-root>/plans next to the archive)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    try:
        document = audit_archive(
            Path(args.archive),
            plans_root=Path(args.plans_root) if args.plans_root else None,
        )
    except AuditError as exc:
        print(f"audit: {exc}", file=sys.stderr)
        return 2
    counts = document["counts"]
    flags = []
    if document["lead_wrote_code"]["flag"]:
        flags.append("lead_wrote_code")
    if document["attach"]["violations"]:
        flags.append("attach_violation")
    print(
        f"audit: {document['run_id']} status={document['status']} "
        f"tasks={counts['executor_tasks']} verdicts={counts['verdicts']} "
        f"applies={counts['applies']} flags={','.join(flags) or 'none'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
