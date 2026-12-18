#!/usr/bin/env python3
"""E20: deterministic pipeline orchestrator (design v2, mode M1).

Design v2 has no Opus lead. A Python orchestrator plays the lead's part on the
run's bus: it sends the frozen plan's subtasks to the DeepSeek executor one by
one, each as a **new thread** (hostd runs one OpenCode session per bus thread),
applies every returned patch to ``work/`` and finally asks for one integration
turn. No model is called here; the executor side is the host daemon's business.

    G0 -> no plan, one solo turn
    G1 -> ``all``, G2 -> ``s8``, G3 -> ``s4``, G4 -> ``s2``, G5 -> ``s1``

The module holds the deterministic pieces (condition and plan resolution,
prompt rendering, attachment lists) and a :class:`Pipeline` driver. The
message channel is ``sandbox/bus/cb.py`` itself: sending and applying reuse its
command functions so the pipeline behaves exactly like ``cb send`` / ``cb apply``.

Python 3.11+, standard library only.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import sys
from contextlib import contextmanager, redirect_stdout
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Iterator, Sequence

HERE = Path(__file__).resolve().parent
for _path in (HERE, HERE / "conditions", HERE / "bus"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import cb  # noqa: E402
import plan_tools  # noqa: E402
import render as render_lib  # noqa: E402

TEMPLATES = HERE / "conditions" / "templates"
SUBTASK_TEMPLATE = "pipeline_subtask.md"
INTEGRATION_TEMPLATE = "pipeline_integration.md"
SOLO_TEMPLATE = "solo.md"
REVIEW_TEMPLATE = "pipeline_review.md"
FIX_TEMPLATE = "pipeline_fix.md"
SUBTASK_TICKET_TEMPLATE = "pipeline_subtask_ticket.md"
REVIEW_TICKET_TEMPLATE = "pipeline_review_ticket.md"
INTEGRATION_TICKET_TEMPLATE = "pipeline_integration_ticket.md"
SHA256SUMS = "SHA256SUMS"
COARSEN = "coarsen.json"
PIPELINE_JSON = "pipeline.json"
ATTACH_ROOT = "plan"
REVIEW_DIR = "review"
SPEC_DIR = "spec"
REVIEW_ROUNDS = 2
REVIEW_VERDICTS = ("approve", "changes")
REVIEW_REASK = (
    "Your answer did not end with the JSON block in the required form. "
    "Reply with only that JSON block."
)

GENERATIONS = ("G0", "G1", "G2", "G3", "G4", "G5")
LEVEL_FOR_GENERATION: dict[str, str | None] = {
    "G0": None,
    "G1": "all",
    "G2": "s8",
    "G3": "s4",
    "G4": "s2",
    "G5": "s1",
}
REVIEW_MODES = ("M1", "M2")
# E25: T = one spec slice per subtask; F is the current full-specification mode.
REQUIREMENTS_HEADING = "## Requirements"
REQUIREMENT_HEADING_RE = re.compile(r"^### Requirement (\d+):")
SECTION_BREAK_RE = re.compile(r"^(?:### Requirement |## )")
# Coarser first: a level can only duplicate a coarser one.
COARSE_TO_FINE = ("all", "s8", "s4", "s2", "s1")
SCALE_BY_LEVEL = {"s1": 1, "s2": 2, "s4": 4, "s8": 8}
# hostd enforces the per-turn limit; this only keeps the orchestrator from
# waiting forever when the daemon itself is wedged.
WAIT_GRACE_S = 60.0
FENCED_JSON_RE = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)
ATTACHMENT_TEXT = (
    "\nFiles attached for this part (under plan/): {paths}. They describe how "
    "your part connects to the other parts. Contract tests among them "
    "(plan/contracts/test_*.py) must pass for every boundary whose both sides "
    "are already implemented."
)


class PipelineError(ValueError):
    """A pipeline condition, plan or bus step is invalid."""


# ------------------------------------------------------------------ conditions


@dataclass(frozen=True)
class PipelineCondition:
    """``G3-M1`` split into the plan level, the review mode and the context."""

    generation: str
    review_mode: str
    context: str = "F"

    @property
    def condition(self) -> str:
        suffix = f"-{self.context}" if self.context != "F" else ""
        return f"{self.generation}-{self.review_mode}{suffix}"


def parse_condition(condition: str) -> PipelineCondition:
    """Validate ``<G>-<M>[-T]``.

    ``M1`` has no review, ``M2`` an independent reviewer; the optional ``-T``
    suffix asks for the ticket context (one spec slice per subtask, E25).
    """
    value = str(condition).strip().upper()
    context = "F"
    if value.endswith("-T"):
        context = "T"
        value = value[:-2]
    generation, separator, review = value.partition("-")
    if not separator or generation not in GENERATIONS:
        raise PipelineError(
            f"unknown pipeline condition {condition!r}; expected <G>-<M> with "
            f"G in {', '.join(GENERATIONS)}"
        )
    if review not in REVIEW_MODES:
        raise PipelineError(
            f"unknown review mode {review!r}; expected one of {', '.join(REVIEW_MODES)}"
        )
    if context == "T" and generation in ("G0", "G1"):
        raise PipelineError(
            f"condition {condition!r} cannot use the ticket context: "
            f"{generation} needs the whole specification; -T is defined for G2…G5 only"
        )
    return PipelineCondition(generation=generation, review_mode=review, context=context)


# ------------------------------------------------------------------- plan level


@dataclass(frozen=True)
class PlanLevel:
    """The frozen plan of one generation, already resolved on disk."""

    generation: str
    level: str | None
    plan_dir: Path | None
    k: int | None
    scale: int | None
    fallback: bool | None
    duplicate_of: str | None
    sha256: str | None


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def plan_digest(plan_dir: Path) -> str:
    """Digest of the plan the executor sees (level metadata excluded)."""
    plan_dir = Path(plan_dir)
    digest = hashlib.sha256()
    names = sorted(
        path.relative_to(plan_dir).as_posix()
        for path in plan_dir.rglob("*")
        if path.is_file() and path.name not in (SHA256SUMS, COARSEN)
    )
    for name in names:
        digest.update(name.encode("utf-8") + b"\0")
        digest.update(_sha256_file(plan_dir / name).encode("ascii") + b"\0")
    return digest.hexdigest()


def _duplicate_of(level: str, plan_dir: Path, root: Path) -> str | None:
    """The nearest coarser frozen level with the same plan content, if any."""
    if level not in COARSE_TO_FINE:
        return None
    digest = plan_digest(plan_dir)
    for coarser in COARSE_TO_FINE:
        if coarser == level:
            break
        other = Path(root) / coarser
        if not (other / plan_tools.SUBTASKS).is_file():
            continue
        if plan_digest(other) == digest:
            return coarser
    return None


def _collapsed_level(root: Path, level: str) -> Path | None:
    """``all`` when the requested level would collapse to its single group.

    ``plan coarsen`` never writes an ``sN`` level that merges into one group
    (it stops before that), so a missing ``s8`` of an L = 8 plan is exactly the
    ``all`` plan (design v2 §2). E20 §2 says such a level must still run.
    """
    wanted = SCALE_BY_LEVEL.get(level)
    if wanted is None:
        return None
    all_dir = Path(root) / "all"
    if not (all_dir / plan_tools.SUBTASKS).is_file() or not (all_dir / SHA256SUMS).is_file():
        return None
    if _read_json(all_dir / COARSEN).get("s") != wanted:
        return None
    return all_dir


def resolve_plan(task_id: str, plans_root: Path, generation: str) -> PlanLevel:
    """Resolve ``plans/<task_id>/<level>`` exactly as E17 does for ``A-x@<level>``."""
    if generation not in LEVEL_FOR_GENERATION:
        raise PipelineError(
            f"unknown generation {generation!r}; expected one of {', '.join(GENERATIONS)}"
        )
    level = LEVEL_FOR_GENERATION[generation]
    if level is None:
        return PlanLevel(generation, None, None, None, None, None, None, None)

    root = Path(plans_root) / task_id
    plan_dir = root / level
    duplicate_of: str | None = None
    if not (plan_dir / plan_tools.SUBTASKS).is_file() or not (plan_dir / SHA256SUMS).is_file():
        collapsed = _collapsed_level(root, level)
        if collapsed is None:
            raise PipelineError(
                f"refusing {generation}: task {task_id} has no frozen plan at {plan_dir} "
                "(run APLAN-FINE first or pass --plans-root)"
            )
        plan_dir = collapsed
        duplicate_of = "all"
    try:
        subtasks = plan_tools.load_subtasks(plan_dir)
    except plan_tools.PlanError as exc:
        raise PipelineError(str(exc)) from exc

    coarsen = _read_json(plan_dir / COARSEN)
    if level == "all":
        scale = coarsen.get("s")
        if not isinstance(scale, int):
            scale = len(subtasks)
    else:
        scale = SCALE_BY_LEVEL[level]
    if duplicate_of is None:
        duplicate_of = _duplicate_of(level, plan_dir, root)
    return PlanLevel(
        generation=generation,
        level=level,
        plan_dir=plan_dir,
        k=len(subtasks),
        scale=scale,
        fallback=bool(coarsen.get("fallback", False)),
        duplicate_of=duplicate_of,
        sha256=_sha256_file(plan_dir / SHA256SUMS),
    )


def plan_files(plan_dir: Path) -> dict[str, bytes]:
    """Frozen-plan files placed under ``work/plan/`` (as mode A does)."""
    try:
        return render_lib.collect_plan_files(plan_dir, frozenset({"graph", "contracts"}))
    except (render_lib.RenderError, plan_tools.PlanError) as exc:
        raise PipelineError(str(exc)) from exc


# ------------------------------------------------------------------ spec slice


def spec_slice(spec_text: str, requirements: Sequence[int]) -> str:
    """The general sections plus the sections of ``requirements`` (E25 §2).

    General part: every line before ``## Requirements``. Then that heading, a
    blank line and, in ascending requirement order, the ``### Requirement N:``
    section up to the next requirement or ``## `` heading (or the end).
    """
    lines = str(spec_text).splitlines()
    try:
        heading = next(
            index
            for index, line in enumerate(lines)
            if line.rstrip() == REQUIREMENTS_HEADING
        )
    except StopIteration:
        raise PipelineError(
            f"the specification has no {REQUIREMENTS_HEADING!r} heading"
        ) from None

    boundaries = [
        index for index, line in enumerate(lines) if SECTION_BREAK_RE.match(line)
    ]
    sections: dict[int, list[str]] = {}
    for position, index in enumerate(boundaries):
        match = REQUIREMENT_HEADING_RE.match(lines[index])
        if match is None:
            continue
        end = boundaries[position + 1] if position + 1 < len(boundaries) else len(lines)
        sections[int(match.group(1))] = lines[index:end]

    selected: list[str] = []
    for number in sorted({int(value) for value in requirements}):
        if number not in sections:
            raise PipelineError(
                f"requirement {number} has no section in the specification"
            )
        selected.extend(sections[number])
    body = lines[:heading] + [REQUIREMENTS_HEADING, ""] + selected
    return "\n".join(body) + "\n"


# ------------------------------------------------------------------- rendering


def template_text(name: str, template_dir: Path = TEMPLATES) -> str:
    try:
        return (Path(template_dir) / name).read_text(encoding="utf-8").rstrip("\n")
    except OSError as exc:
        raise PipelineError(f"cannot read template {name}: {exc}") from exc


def attachment_block(paths: Sequence[str]) -> str:
    """The ``{attachments}`` paragraph; empty when nothing is attached."""
    if not paths:
        return ""
    return ATTACHMENT_TEXT.format(paths=", ".join(paths))


def render_subtask_body(
    text: str, attached: Sequence[str], template_dir: Path = TEMPLATES
) -> str:
    """``pipeline_subtask.md`` with the subtask text and its attachment list."""
    return (
        template_text(SUBTASK_TEMPLATE, template_dir)
        .replace("{text}", text)
        .replace("{attachments}", attachment_block(attached))
    )


def render_subtask_ticket_body(
    text: str,
    attached: Sequence[str],
    subtask_id: str,
    template_dir: Path = TEMPLATES,
) -> str:
    """``pipeline_subtask_ticket.md``: same attachments, plus the named slice."""
    return (
        template_text(SUBTASK_TICKET_TEMPLATE, template_dir)
        .replace("{id}", subtask_id)
        .replace("{text}", text)
        .replace("{attachments}", attachment_block(attached))
    )


def render_integration_body(template_dir: Path = TEMPLATES) -> str:
    return template_text(INTEGRATION_TEMPLATE, template_dir)


def render_integration_ticket_body(template_dir: Path = TEMPLATES) -> str:
    return template_text(INTEGRATION_TICKET_TEMPLATE, template_dir)


def render_solo_body(template_dir: Path = TEMPLATES) -> str:
    return template_text(SOLO_TEMPLATE, template_dir)


def subtask_attachments(plan_dir: Path, subtask_id: str) -> list[str]:
    """Fragment plus every contract with the subtask on either side (plan-relative)."""
    paths = [f"{plan_tools.GRAPH_DIR}/{subtask_id}.json"]
    paths.extend(plan_tools.contract_files(Path(plan_dir), subtask_id))
    return paths


def defect_line(number: int, defect: dict[str, Any]) -> str:
    """One numbered reviewer remark: ``{n}. [Requirement {r}] {file}: {problem}``."""
    requirement = defect.get("requirement")
    file = str(defect.get("file") or "")
    problem = str(defect.get("problem") or "")
    if requirement is None:
        return f"{number}. {file}: {problem}"
    return f"{number}. [Requirement {requirement}] {file}: {problem}"


def numbered_defects(defects: Sequence[dict[str, Any]]) -> str:
    return "\n".join(
        defect_line(number, defect) for number, defect in enumerate(defects, start=1)
    )


def render_review_body(
    part_text: str | None,
    attached: Sequence[str],
    diff_name: str,
    previous: Sequence[dict[str, Any]] = (),
    *,
    whole_specification: bool = False,
    template_dir: Path = TEMPLATES,
) -> str:
    """``pipeline_review.md`` for one round; ``part_text`` is None for G0."""
    return _render_review_template(
        template_text(REVIEW_TEMPLATE, template_dir),
        part_text,
        attached,
        diff_name,
        previous,
        whole_specification,
    )


def render_review_ticket_body(
    part_text: str,
    attached: Sequence[str],
    diff_name: str,
    subtask_id: str,
    previous: Sequence[dict[str, Any]] = (),
    *,
    template_dir: Path = TEMPLATES,
) -> str:
    """``pipeline_review_ticket.md``: same ``{previous}`` and defect list rules."""
    template = template_text(REVIEW_TICKET_TEMPLATE, template_dir).replace(
        "{id}", subtask_id
    )
    return _render_review_template(
        template, part_text, attached, diff_name, previous, False
    )


def _render_review_template(
    template: str,
    part_text: str | None,
    attached: Sequence[str],
    diff_name: str,
    previous: Sequence[dict[str, Any]],
    whole_specification: bool,
) -> str:
    if whole_specification or part_text is None:
        body = template.replace(
            "The part:\n{part}", "The part: the whole specification in spec.md."
        )
    else:
        body = template.replace("{part}", part_text)
    previous_text = ""
    if previous:
        previous_text = (
            "\nIn an earlier review of this part you reported these problems, "
            "and the developer has changed the code since:\n"
            + numbered_defects(previous)
        )
    return (
        body.replace("{diff}", diff_name)
        .replace("{attachments}", attachment_block(attached))
        .replace("{previous}", previous_text)
    )


def render_fix_body(
    defects: Sequence[dict[str, Any]], template_dir: Path = TEMPLATES
) -> str:
    return template_text(FIX_TEMPLATE, template_dir).replace(
        "{numbered defect list}", numbered_defects(defects)
    )


def parse_review_verdict(body: str) -> dict[str, Any] | None:
    """The last fenced ``json`` block of a reviewer answer, or ``None`` if malformed."""
    matches = FENCED_JSON_RE.findall(str(body or ""))
    if not matches:
        return None
    try:
        payload = json.loads(matches[-1])
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    verdict = str(payload.get("verdict") or "")
    defects = payload.get("defects")
    if verdict not in REVIEW_VERDICTS or not isinstance(defects, list):
        return None
    if not all(isinstance(defect, dict) for defect in defects):
        return None
    if verdict == "changes" and not defects:
        verdict = "approve"
    return {"verdict": verdict, "defects": list(defects)}


# ------------------------------------------------------------------- bus


class RunBus:
    """One run's bus channel, driven through ``cb.py`` itself."""

    def __init__(
        self,
        bus: Path,
        work: Path,
        *,
        clock: Callable[[], float],
        sleep: Callable[[float], None],
        poll_interval: float = 0.5,
    ) -> None:
        self.bus = Path(bus)
        self.work = Path(work)
        self.clock = clock
        self.sleep = sleep
        self.poll_interval = float(poll_interval)

    @contextmanager
    def _env(self) -> Iterator[None]:
        saved = {name: os.environ.get(name) for name in ("CB_DIR", "CB_WORK")}
        os.environ["CB_DIR"] = str(self.bus)
        os.environ["CB_WORK"] = str(self.work)
        try:
            yield
        finally:
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

    def _write_message(self, message: dict[str, Any]) -> None:
        cb.ensure_bus(self.bus)
        cb.write_json_atomic(self.bus / cb.OUTBOX / f"{message['id']}.json", message)

    def _send(
        self,
        body: str,
        attach: Sequence[str],
        *,
        parent_id: str | None,
        kind: str,
        role: str | None,
    ) -> tuple[str, str]:
        if not str(body).strip():
            raise PipelineError("send needs a non-empty body")
        values = [cb.attach_path(value, self.work) for value in attach]
        message_id = cb.new_id("m")
        if parent_id is None:
            thread_id = cb.new_id("t")
        else:
            parent = cb.find_message(self.bus, parent_id)
            thread_id = str(parent.get("thread_id") or "")
            if not thread_id:
                raise PipelineError(f"message {parent_id} has no thread")
        meta: dict[str, Any] = {
            "acceptance": [],
            "scope_files": [],
            "checks": False,
            "attach": values,
        }
        if role:
            meta["role"] = role
        self._write_message(
            {
                "id": message_id,
                "thread_id": thread_id,
                "parent_id": parent_id,
                "kind": kind,
                "body": body,
                "meta": meta,
                "created_at": cb.now_iso(),
            }
        )
        return message_id, thread_id

    def send(
        self, body: str, attach: Sequence[str] = (), role: str | None = None
    ) -> tuple[str, str]:
        """``cb send``: one new thread; returns ``(message_id, thread_id)``."""
        return self._send(body, attach, parent_id=None, kind="task", role=role)

    def reply(
        self,
        message_id: str,
        body: str,
        *,
        kind: str = "verdict",
        role: str | None = None,
        attach: Sequence[str] = (),
    ) -> tuple[str, str]:
        """``cb reply``: continue an existing thread (fix turn, re-asked verdict)."""
        return self._send(
            body, attach, parent_id=message_id, kind=kind, role=role
        )

    def _read_reply(self, message_id: str) -> dict[str, Any] | None:
        directory = cb.reply_dir(self.bus, message_id)
        if directory is None:
            return None
        message = cb.read_json(directory / "message.json")
        return message or None

    def wait(self, message_id: str, deadline: float) -> dict[str, Any] | None:
        """Poll for the reply; ``None`` when ``deadline`` passed first."""
        while True:
            message = self._read_reply(message_id)
            if message is not None:
                return message
            if self.clock() >= deadline:
                return None
            self.sleep(self.poll_interval)

    def patch_text(self, message_id: str) -> str:
        directory = cb.reply_dir(self.bus, message_id)
        if directory is None:
            return ""
        patch = directory / "patch.diff"
        if not patch.is_file():
            return ""
        return patch.read_text(encoding="utf-8", errors="replace")

    def apply(self, message_id: str) -> str | None:
        """``cb apply``; returns the error text, or ``None`` when it applied."""
        args = SimpleNamespace(message_id=message_id)
        try:
            with self._env(), redirect_stdout(io.StringIO()):
                cb.cmd_apply(args)
        except cb.CbError as exc:
            return str(exc)
        return None

    def head(self) -> str:
        """The current ``work/`` commit, used as the base of a subtask's diff."""
        result = cb.git("rev-parse", "HEAD", cwd=self.work)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()[:800]
            raise PipelineError(f"cannot read work/ HEAD: {detail}")
        return result.stdout.strip()

    def cumulative_diff(self, base: str) -> str:
        """Unified diff from ``base`` to HEAD, with ``plan/`` excluded."""
        result = cb.git(
            "diff", "--no-color", base, "HEAD", "--", ".", ":(exclude)plan",
            cwd=self.work,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()[:800]
            raise PipelineError(f"cannot build the review diff: {detail}")
        return result.stdout

    def reset_hard(self, base: str) -> str | None:
        """Put ``work/`` back to the commit before a subtask's first apply."""
        result = cb.git("reset", "--hard", "--quiet", base, cwd=self.work)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()[:800]
            return f"cannot reset work/ to {base[:12]}: {detail}"
        return None

    def apply_fix(self, base: str, message_id: str) -> str | None:
        """Bring ``work/`` to the developer's new tree for this subtask.

        The fix patch is cumulative (thread base -> new HEAD), so ``work/`` is
        reset to the base first; that drops only this subtask's earlier attempt.
        """
        reset_error = self.reset_hard(base)
        if reset_error is not None:
            return reset_error
        return self.apply(message_id)


# ------------------------------------------------------------------- records


@dataclass
class Step:
    """One dispatched thread, recorded in ``pipeline.json``."""

    index: int
    kind: str
    subtask_id: str | None = None
    requirements: list[int] = field(default_factory=list)
    thread_id: str | None = None
    message_id: str | None = None
    reply_id: str | None = None
    reply_kind: str | None = None
    applied: bool = False
    apply_error: str | None = None
    empty_patch: bool = False
    files_changed: list[str] = field(default_factory=list)
    duration_s: float = 0.0
    executor_timeout: float = 0.0
    tokens: dict[str, Any] = field(default_factory=dict)
    # E21: review and fix records; subtask records carry the verdict summary.
    round: int | None = None
    verdict: str | None = None
    defects: list[dict[str, Any]] = field(default_factory=list)
    approved: bool | None = None
    review_rounds: int = 0
    # E25: the spec slice attached to a T subtask's turns (plan-relative).
    spec_slice: str | None = None
    spec_slice_bytes: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "kind": self.kind,
            "subtask_id": self.subtask_id,
            "requirements": list(self.requirements),
            "thread_id": self.thread_id,
            "message_id": self.message_id,
            "reply_id": self.reply_id,
            "reply_kind": self.reply_kind,
            "applied": bool(self.applied),
            "apply_error": self.apply_error,
            "empty_patch": bool(self.empty_patch),
            "files_changed": list(self.files_changed),
            "duration_s": round(float(self.duration_s), 3),
            "executor_timeout": float(self.executor_timeout),
            "tokens": dict(self.tokens),
            "round": self.round,
            "verdict": self.verdict,
            "defects": [dict(defect) for defect in self.defects],
            "approved": self.approved,
            "review_rounds": int(self.review_rounds),
            "spec_slice": self.spec_slice,
            "spec_slice_bytes": self.spec_slice_bytes,
        }


# ------------------------------------------------------------------- pipeline


class Pipeline:
    """Dispatch the frozen plan one thread per subtask, then one integration turn."""

    def __init__(
        self,
        *,
        condition: PipelineCondition,
        plan: PlanLevel,
        run_dir: Path,
        bus: Path,
        work: Path,
        timeout_s: float,
        executor_timeout_s: float,
        clock: Callable[[], float],
        sleep: Callable[[float], None],
        poll_interval: float = 0.5,
        template_dir: Path = TEMPLATES,
        spec_text: str | None = None,
        plan_source: Path | None = None,
        log: Callable[[str], None] | None = None,
    ) -> None:
        self.condition = condition
        self.plan = plan
        self.run_dir = Path(run_dir)
        self.clock = clock
        self.sleep = sleep
        self.timeout_s = float(timeout_s)
        self.executor_timeout_s = float(executor_timeout_s)
        self.template_dir = Path(template_dir)
        self.spec_text = spec_text
        self.plan_source = Path(plan_source) if plan_source is not None else None
        self.ticket = condition.context == "T"
        if self.ticket and spec_text is None:
            raise PipelineError("the ticket context needs the text of spec.md")
        if self.ticket and self.plan_source is None:
            raise PipelineError("the ticket context needs the full plan outside work/")
        self._ticket_slice: tuple[str, str] | None = None
        self.log = log or (lambda text: None)
        self.bus = RunBus(
            bus,
            work,
            clock=clock,
            sleep=sleep,
            poll_interval=poll_interval,
        )
        self.subtasks: list[dict[str, Any]] = []
        if plan.plan_dir is not None:
            try:
                self.subtasks = plan_tools.load_subtasks(plan.plan_dir)
            except plan_tools.PlanError as exc:
                raise PipelineError(str(exc)) from exc
        self.steps: list[Step] = []
        self.timeout = False
        self._deadline = 0.0

    # ------------------------------------------------------------------ run

    def run(self) -> dict[str, Any]:
        self._deadline = self.clock() + self.timeout_s
        try:
            if self.plan.level is None:
                base = self.bus.head()
                step = self._dispatch(
                    "subtask",
                    render_solo_body(self.template_dir),
                    [],
                )
                self._review(step, base, part_text=None, attached=[], whole_specification=True)
            else:
                for item in self.subtasks:
                    if self._expired():
                        self.timeout = True
                        break
                    base = self.bus.head()
                    attached = subtask_attachments(self.plan.plan_dir, item["id"])
                    slice_name = self._write_spec_slice(item) if self.ticket else None
                    if slice_name is not None:
                        body = render_subtask_ticket_body(
                            item["text"], attached, item["id"], self.template_dir
                        )
                        send_attach = [
                            f"{ATTACH_ROOT}/{path}" for path in attached
                        ] + [f"{ATTACH_ROOT}/{slice_name}"]
                    else:
                        body = render_subtask_body(
                            item["text"], attached, self.template_dir
                        )
                        send_attach = [f"{ATTACH_ROOT}/{path}" for path in attached]
                    step = self._dispatch(
                        "subtask",
                        body,
                        send_attach,
                        subtask_id=item["id"],
                        requirements=item["requirements"],
                        spec_slice=slice_name,
                    )
                    self._review(
                        step,
                        base,
                        part_text=item["text"],
                        attached=attached,
                        whole_specification=False,
                        spec_slice=slice_name,
                    )
            if not self._expired():
                self._dispatch(
                    "integration",
                    (
                        render_integration_ticket_body(self.template_dir)
                        if self.ticket
                        else render_integration_body(self.template_dir)
                    ),
                    [],
                )
            else:
                self.timeout = True
        finally:
            if self.ticket:
                self._restore_full_plan()
            payload = self.payload()
            self._write(payload)
        return payload

    def _expired(self) -> bool:
        return self.clock() >= self._deadline

    def _dispatch(
        self,
        kind: str,
        body: str,
        attach: Sequence[str],
        *,
        subtask_id: str | None = None,
        requirements: Sequence[int] = (),
        spec_slice: str | None = None,
    ) -> Step:
        step = Step(
            index=len(self.steps) + 1,
            kind=kind,
            subtask_id=subtask_id,
            requirements=list(requirements),
            executor_timeout=self.executor_timeout_s,
            spec_slice=spec_slice,
            spec_slice_bytes=self._spec_slice_bytes(spec_slice),
        )
        self.steps.append(step)
        if self._expired():
            self.timeout = True
            step.reply_kind = "timeout"
            step.apply_error = "emergency wall clock exceeded before dispatch"
            return step

        reply = self._send_wait(step, body, attach)
        if reply is None:
            self.log(f"step {step.index} ({kind}): no reply")
            return step

        message_id = str(step.message_id)

        if step.reply_kind == "failed":
            summary = str(reply.get("body") or "").strip().splitlines()
            step.apply_error = "reply failed" + (f": {summary[0][:300]}" if summary else "")
            self.log(f"step {step.index} ({kind}): reply failed")
            return step

        if not self.bus.patch_text(message_id).strip():
            step.empty_patch = True
            self.log(f"step {step.index} ({kind}): empty patch")
            return step

        step.apply_error = self.bus.apply(message_id)
        step.applied = step.apply_error is None
        self.log(
            f"step {step.index} ({kind}): "
            + ("applied" if step.applied else f"not applied ({step.apply_error})")
        )
        return step

    def _send_wait(
        self,
        step: Step,
        body: str,
        attach: Sequence[str],
        *,
        role: str | None = None,
        parent_id: str | None = None,
        kind: str = "task",
    ) -> dict[str, Any] | None:
        started = self.clock()
        if self.ticket:
            self._stage_turn(attach)
        if parent_id is None:
            message_id, thread_id = self.bus.send(body, attach, role=role)
        else:
            message_id, thread_id = self.bus.reply(
                parent_id, body, kind=kind, role=role, attach=attach
            )
        step.message_id, step.thread_id = message_id, thread_id
        deadline = min(self._deadline, self.clock() + self.executor_timeout_s + WAIT_GRACE_S)
        reply = self.bus.wait(message_id, deadline)
        step.duration_s = max(0.0, self.clock() - started)
        if reply is None:
            step.reply_kind = "timeout"
            if self._expired():
                self.timeout = True
                step.apply_error = "emergency wall clock exceeded while waiting for the reply"
            else:
                step.apply_error = f"no reply within {self.executor_timeout_s:g}s"
            return None
        step.reply_id = str(reply.get("id") or "") or None
        step.reply_kind = str(reply.get("kind") or "") or None
        meta = reply.get("meta") or {}
        step.tokens = dict(meta.get("usage") or {})
        step.files_changed = [str(item) for item in meta.get("files_changed") or []]
        return reply

    # --------------------------------------------------------------- spec slice

    def _spec_slice_bytes(self, name: str | None) -> int | None:
        if name is None:
            return None
        if self.ticket:
            if self._ticket_slice is None or self._ticket_slice[0] != name:
                return None
            return len(self._ticket_slice[1].encode("utf-8"))
        try:
            return (self.bus.work / ATTACH_ROOT / name).stat().st_size
        except OSError:
            return None

    def _write_spec_slice(self, item: dict[str, Any]) -> str:
        """Keep this subtask's slice in memory and return its plan-relative path."""
        text = spec_slice(self.spec_text or "", item["requirements"])
        name = f"{SPEC_DIR}/{item['id']}.md"
        self._ticket_slice = (name, text)
        return name

    def _stage_turn(self, attach: Sequence[str]) -> None:
        """E25: put only this turn's attachments under ``work/plan/``.

        The files come from the full plan kept outside ``work/`` (under the
        run's control directory) and from the current subtask's slice; anything
        left by the previous turn is removed first. ``attach`` uses the exact
        ``plan/...`` paths of the bus message, so an empty list leaves
        ``work/plan/`` empty (integration turn).
        """
        directory = self.bus.work / ATTACH_ROOT
        if directory.is_symlink() or directory.exists():
            if directory.is_dir() and not directory.is_symlink():
                shutil.rmtree(directory)
            else:
                directory.unlink()
        directory.mkdir(parents=True, exist_ok=True)
        prefix = f"{ATTACH_ROOT}/"
        for value in attach:
            if not value.startswith(prefix):
                raise PipelineError(f"attachment outside {ATTACH_ROOT}/: {value}")
            inside = value[len(prefix):]
            target = directory / inside
            target.parent.mkdir(parents=True, exist_ok=True)
            if inside.startswith(f"{SPEC_DIR}/"):
                if self._ticket_slice is None or self._ticket_slice[0] != inside:
                    raise PipelineError(f"no slice prepared for {value}")
                target.write_text(self._ticket_slice[1], encoding="utf-8")
            else:
                source = self.plan_source / inside
                shutil.copy2(source, target)

    def _restore_full_plan(self) -> None:
        """E25: after the integration turn put the whole plan back into work/."""
        directory = self.bus.work / ATTACH_ROOT
        if directory.is_symlink() or directory.exists():
            if directory.is_dir() and not directory.is_symlink():
                shutil.rmtree(directory)
            else:
                directory.unlink()
        shutil.copytree(self.plan_source, directory)

    # --------------------------------------------------------------- review M2

    def _write_review_diff(self, review_id: str, base: str, round_no: int) -> str:
        name = f"{review_id}_r{round_no}.diff"
        if self.ticket:
            # Kept with the full plan outside work/ and staged per turn.
            directory = self.plan_source / REVIEW_DIR
        else:
            directory = self.bus.work / ATTACH_ROOT / REVIEW_DIR
        directory.mkdir(parents=True, exist_ok=True)
        (directory / name).write_text(self.bus.cumulative_diff(base), encoding="utf-8")
        return name

    def _review(
        self,
        subtask_step: Step,
        base: str,
        *,
        part_text: str | None,
        attached: Sequence[str],
        whole_specification: bool,
        spec_slice: str | None = None,
    ) -> None:
        """E21 §1: up to two review rounds and two fix turns per subtask."""
        if self.condition.review_mode != "M2":
            return
        if not subtask_step.applied:
            subtask_step.approved = False
            return
        review_id = subtask_step.subtask_id or "solo"
        previous: list[dict[str, Any]] = []
        approved = False
        rounds = 0
        for round_no in range(1, REVIEW_ROUNDS + 1):
            if self._expired():
                self.timeout = True
                break
            verdict, defects = self._review_round(
                subtask_step.subtask_id,
                base,
                round_no,
                review_id,
                part_text,
                attached,
                previous,
                whole_specification,
                spec_slice,
            )
            rounds = round_no
            if verdict in ("approve", "error", "parse_error"):
                approved = True
                break
            self._fix_turn(subtask_step, base, round_no, defects, spec_slice)
            if round_no >= REVIEW_ROUNDS:
                approved = False
                break
            previous = defects
        subtask_step.review_rounds = rounds
        subtask_step.approved = approved

    def _review_round(
        self,
        subtask_id: str | None,
        base: str,
        round_no: int,
        review_id: str,
        part_text: str | None,
        attached: Sequence[str],
        previous: Sequence[dict[str, Any]],
        whole_specification: bool,
        spec_slice: str | None = None,
    ) -> tuple[str, list[dict[str, Any]]]:
        step = Step(
            index=len(self.steps) + 1,
            kind="review",
            subtask_id=subtask_id,
            round=round_no,
            executor_timeout=self.executor_timeout_s,
            spec_slice=spec_slice,
            spec_slice_bytes=self._spec_slice_bytes(spec_slice),
        )
        self.steps.append(step)
        if self._expired():
            self.timeout = True
            step.verdict = "error"
            step.apply_error = "emergency wall clock exceeded before dispatch"
            return "error", []

        diff_name = self._write_review_diff(review_id, base, round_no)
        review_attached = [*attached, f"{REVIEW_DIR}/{diff_name}"]
        send_attach = [f"{ATTACH_ROOT}/{path}" for path in review_attached]
        if spec_slice is not None:
            send_attach.append(f"{ATTACH_ROOT}/{spec_slice}")
            body = render_review_ticket_body(
                part_text or "",
                review_attached,
                diff_name,
                str(subtask_id or ""),
                previous,
                template_dir=self.template_dir,
            )
        else:
            body = render_review_body(
                part_text,
                review_attached,
                diff_name,
                previous,
                whole_specification=whole_specification,
                template_dir=self.template_dir,
            )
        started = self.clock()
        reply = self._send_wait(
            step,
            body,
            send_attach,
            role="reviewer",
        )
        if reply is None or step.reply_kind == "failed":
            step.verdict = "error"
            if reply is not None:
                summary = str(reply.get("body") or "").strip().splitlines()
                step.apply_error = "reply failed" + (
                    f": {summary[0][:300]}" if summary else ""
                )
            step.duration_s = max(0.0, self.clock() - started)
            self.log(f"step {step.index} (review {round_no} of {review_id}): error")
            return "error", []

        parsed = parse_review_verdict(str(reply.get("body") or ""))
        if parsed is None:
            if self.ticket:
                self._stage_turn([])
            reask_id, _ = self.bus.reply(
                str(step.message_id), REVIEW_REASK, kind="verdict", role="reviewer"
            )
            deadline = min(
                self._deadline, self.clock() + self.executor_timeout_s + WAIT_GRACE_S
            )
            reask_reply = self.bus.wait(reask_id, deadline)
            step.duration_s = max(0.0, self.clock() - started)
            if reask_reply is None or reask_reply.get("kind") == "failed":
                step.verdict = "error"
                if reask_reply is None:
                    if self._expired():
                        self.timeout = True
                        step.apply_error = (
                            "emergency wall clock exceeded while waiting for the reply"
                        )
                    else:
                        step.apply_error = f"no reply within {self.executor_timeout_s:g}s"
                else:
                    summary = str(reask_reply.get("body") or "").strip().splitlines()
                    step.apply_error = "reply failed" + (
                        f": {summary[0][:300]}" if summary else ""
                    )
                self.log(f"step {step.index} (review {round_no} of {review_id}): error")
                return "error", []
            step.reply_id = str(reask_reply.get("id") or "") or None
            meta = reask_reply.get("meta") or {}
            step.tokens = dict(meta.get("usage") or {})
            parsed = parse_review_verdict(str(reask_reply.get("body") or ""))
            if parsed is None:
                step.verdict = "parse_error"
                self.log(
                    f"step {step.index} (review {round_no} of {review_id}): parse_error"
                )
                return "parse_error", []

        step.verdict = str(parsed["verdict"])
        step.defects = [dict(defect) for defect in parsed["defects"]]
        self.log(f"step {step.index} (review {round_no} of {review_id}): {step.verdict}")
        return step.verdict, step.defects

    def _fix_turn(
        self,
        developer_step: Step,
        base: str,
        round_no: int,
        defects: Sequence[dict[str, Any]],
        spec_slice: str | None = None,
    ) -> Step:
        step = Step(
            index=len(self.steps) + 1,
            kind="fix",
            subtask_id=developer_step.subtask_id,
            round=round_no,
            executor_timeout=self.executor_timeout_s,
            spec_slice=spec_slice,
            spec_slice_bytes=self._spec_slice_bytes(spec_slice),
        )
        self.steps.append(step)
        if self._expired():
            self.timeout = True
            step.apply_error = "emergency wall clock exceeded before dispatch"
            return step

        body = render_fix_body(defects, self.template_dir)
        reply = self._send_wait(
            step,
            body,
            [f"{ATTACH_ROOT}/{spec_slice}"] if spec_slice is not None else [],
            parent_id=str(developer_step.message_id),
            kind="verdict",
        )
        if reply is None:
            self.log(f"step {step.index} (fix {round_no}): no reply")
            return step
        if step.reply_kind == "failed":
            summary = str(reply.get("body") or "").strip().splitlines()
            step.apply_error = "reply failed" + (
                f": {summary[0][:300]}" if summary else ""
            )
            self.log(f"step {step.index} (fix {round_no}): reply failed")
            return step

        if not self.bus.patch_text(str(step.message_id)).strip():
            step.empty_patch = True
            self.log(f"step {step.index} (fix {round_no}): empty patch")
            return step

        step.apply_error = self.bus.apply_fix(base, str(step.message_id))
        step.applied = step.apply_error is None
        self.log(
            f"step {step.index} (fix {round_no}): "
            + ("applied" if step.applied else f"not applied ({step.apply_error})")
        )
        return step

    # -------------------------------------------------------------- records

    def payload(self) -> dict[str, Any]:
        return {
            "condition": self.condition.condition,
            "level": self.condition.generation,
            "review_mode": self.condition.review_mode,
            "context": self.condition.context,
            "plan_level": self.plan.level,
            "plan_sha256": self.plan.sha256,
            "plan_duplicate_of": self.plan.duplicate_of,
            "timeout": bool(self.timeout),
            "n_reviews": sum(1 for step in self.steps if step.kind == "review"),
            "n_fixes": sum(1 for step in self.steps if step.kind == "fix"),
            "steps": [step.as_dict() for step in self.steps],
        }

    def _write(self, payload: dict[str, Any]) -> Path:
        path = self.run_dir / PIPELINE_JSON
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(temp, path)
        return path
