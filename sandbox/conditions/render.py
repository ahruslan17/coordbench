#!/usr/bin/env python3
"""Render one track Б condition for a task (E14 §1).

    from conditions.render import render
    spec = render(task_dir, "A-GC", rep=1, plan_dir=frozen_plan_dir)

The result is a :class:`RunSpec` with the mode, the prompt text, the Opus argv
and — for mode A — the frozen plan files to place under ``work/plan/``. No model
is called and nothing is written: the caller places the files and starts the run.

Prompt texts come from ``templates/`` and are copied from ``docs/conditions.md``;
S0/S2 use ``templates/solo.md``, APLAN uses ``templates/aplan.md``, every
multi-agent condition uses ``templates/lead.md`` plus ``templates/bus_howto.md``.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import plan_tools  # noqa: E402

TEMPLATES = HERE / "templates"
CONDITIONS = (
    "S0",
    "S2",
    "APLAN",
    "APLAN-FINE",
    "A-D",
    "A-G",
    "A-C",
    "A-GC",
    "B-D",
    "B-G",
    "B-C",
    "B-GC",
)
SOLO_CONDITIONS = ("S0", "S2")
APLAN_CONDITION = "APLAN"
APLAN_FINE_CONDITION = "APLAN-FINE"
# granularity sub-experiment (docs/conditions.md §3a, E17)
LEVELS = ("s1", "s2", "s4", "s8", "all")
LEVEL_CONDITIONS = ("A-D", "A-GC")
OPUS_BIN = "/opt/claude-code/bin/claude.exe"
OPUS_MODEL = "claude-opus-5-5"
OPUS_FLAGS = (
    "--model",
    OPUS_MODEL,
    "--output-format",
    "stream-json",
    "--verbose",
    "--permission-mode",
    "bypassPermissions",
    "--disallowedTools",
    "Edit",
    "Write",
    "NotebookEdit",
    "Task",
    "Agent",
    "WebFetch",
    "WebSearch",
)
# what each D/G/C/GC condition may attach, after docs/conditions.md §2
ATTACH = {
    "D": frozenset(),
    "G": frozenset({"graph"}),
    "C": frozenset({"contracts"}),
    "GC": frozenset({"graph", "contracts"}),
}
SECTION_RE = re.compile(r"^<!-- section: ([a-z0-9_]+) -->$", re.MULTILINE)


class RenderError(ValueError):
    """A condition cannot be rendered from the given task or plan."""


def split_condition(condition: str) -> tuple[str, str | None]:
    """``A-GC@s4`` -> ``("A-GC", "s4")``; plain conditions have no level."""
    value = str(condition).strip()
    if "@" not in value:
        return value.upper(), None
    raw_base, _, raw_level = value.partition("@")
    base = raw_base.strip().upper()
    level = raw_level.strip().lower()
    if base not in LEVEL_CONDITIONS:
        raise RenderError(
            f"condition {value!r} cannot carry a granularity level; "
            f"only {', '.join(LEVEL_CONDITIONS)} do"
        )
    if level not in LEVELS:
        raise RenderError(
            f"unknown granularity level {level!r}; expected one of {', '.join(LEVELS)}"
        )
    return base, level


def condition_level(condition: str) -> str | None:
    return split_condition(condition)[1]


def condition_base(condition: str) -> str:
    return split_condition(condition)[0]


@dataclass(frozen=True)
class RunSpec:
    """Everything one rendered run needs (E14 §1)."""

    task_dir: Path
    condition: str
    rep: int
    mode: str
    prompt: str
    opus_argv: tuple[str, ...] = ()
    plan_files: Mapping[str, bytes] = field(default_factory=dict)
    plan_dir: Path | None = None

    @property
    def task_id(self) -> str:
        return Path(self.task_dir).name


# ------------------------------------------------------------------- templates


def template_text(name: str) -> str:
    try:
        return (TEMPLATES / name).read_text(encoding="utf-8").rstrip("\n")
    except OSError as exc:
        raise RenderError(f"cannot read template {name}: {exc}") from exc


def template_sections(name: str) -> dict[str, str]:
    """Split a template on ``<!-- section: name -->`` markers."""
    raw = (TEMPLATES / name).read_text(encoding="utf-8")
    parts = SECTION_RE.split(raw)
    sections = {
        key: body.strip("\n") for key, body in zip(parts[1::2], parts[2::2])
    }
    if not sections:
        raise RenderError(f"template {name} has no named sections")
    return sections


# ------------------------------------------------------------------ plan files


def _fragment_bytes(plan_dir: Path, subtask_id: str) -> bytes:
    payload = plan_tools.fragment_payload(plan_dir, subtask_id)
    return (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")


def collect_plan_files(plan_dir: Path, attach: frozenset[str]) -> dict[str, bytes]:
    """Frozen-plan files for a condition, keyed by path relative to ``plan/``."""
    plan_dir = Path(plan_dir)
    subtasks = plan_tools.load_subtasks(plan_dir)
    subtask_ids = [item["id"] for item in subtasks]
    files: dict[str, bytes] = {
        plan_tools.SUBTASKS: (plan_dir / plan_tools.SUBTASKS).read_bytes()
    }

    if "graph" in attach:
        graph_path = plan_dir / plan_tools.GRAPH
        if not graph_path.is_file():
            raise RenderError(f"{graph_path} is required by this condition")
        plan_tools.load_graph(plan_dir, subtask_ids)
        files[plan_tools.GRAPH] = graph_path.read_bytes()
        for subtask_id in subtask_ids:
            path = plan_tools.fragment_file(plan_dir, subtask_id)
            files[f"{plan_tools.GRAPH_DIR}/{subtask_id}.json"] = (
                path.read_bytes() if path.is_file() else _fragment_bytes(plan_dir, subtask_id)
            )

    if "contracts" in attach:
        contracts = plan_tools.load_contracts(plan_dir, subtask_ids)
        if contracts is None:
            raise RenderError(
                f"{plan_dir / plan_tools.CONTRACTS / plan_tools.CONTRACTS_INDEX} "
                "is required by this condition"
            )
        directory = plan_dir / plan_tools.CONTRACTS
        for path in sorted(directory.rglob("*")):
            if path.is_file():
                files[path.relative_to(plan_dir).as_posix()] = path.read_bytes()

    return files


def attach_paths(plan_dir: Path, attach: frozenset[str]) -> dict[str, list[str]]:
    """Per-subtask attachment paths, relative to the plan directory."""
    plan_dir = Path(plan_dir)
    subtasks = plan_tools.load_subtasks(plan_dir)
    result: dict[str, list[str]] = {}
    for item in subtasks:
        subtask_id = item["id"]
        paths: list[str] = []
        if "graph" in attach:
            paths.append(f"{plan_tools.GRAPH_DIR}/{subtask_id}.json")
        if "contracts" in attach:
            paths.extend(plan_tools.contract_files(plan_dir, subtask_id))
        result[subtask_id] = paths
    return result


# ---------------------------------------------------------------------- prompts


TEST_RULE = "Run the tests before accepting a patch."
TEST_RULE_C = (
    "Run the tests before accepting a patch, and also the contract tests "
    "of the task's boundaries."
)


def _format_paragraphs(attach: frozenset[str]) -> str:
    """Plan-artefact format paragraphs (shared with ``aplan.md``)."""
    sections = template_sections("plan_formats.md")
    parts = [sections["subtasks"]]
    if "graph" in attach:
        parts.append(sections["graph"])
    if "contracts" in attach:
        parts.append(sections["contracts"])
    return "\n".join(parts)


def _bus_howto(attach: frozenset[str]) -> str:
    sections = template_sections("bus_howto.md")
    parts = [sections["common"]]
    if "graph" in attach:
        parts.append(sections["fragment"])
    if "contracts" in attach:
        parts.append(sections["contracts"])
    return "\n".join(parts)


def _aplan_prompt() -> str:
    sections = template_sections("plan_formats.md")
    all_artefacts = frozenset({"graph", "contracts"})
    prompt = template_text("aplan.md")
    prompt = prompt.replace("{{formats}}", _format_paragraphs(all_artefacts))
    prompt = prompt.replace("{{requirements}}", sections["requirements"])
    prompt = prompt.replace("{{check}}", sections["check"])
    return prompt


def _aplan_fine_prompt() -> str:
    """The A-plan prompt plus the granularity block (conditions.md §3a)."""
    return _aplan_prompt() + "\n\n" + template_text("aplan_fine.md")


def _lead_prompt(task_dir: Path, condition: str, plan_dir: Path | None) -> str:
    sections = template_sections("lead.md")
    family, suffix = condition.split("-", 1)
    attach = ATTACH[suffix]

    if family == "A":
        if plan_dir is None:
            raise RenderError(f"{condition} needs the frozen plan directory (plan_dir)")
        mode_block = sections[f"mode_a_{suffix.lower()}"]
        paths = attach_paths(Path(plan_dir), attach)
        lines = [
            "Files to attach with each task (use `cb send --attach <path>`; "
            "attach exactly these and nothing else):"
        ]
        for subtask_id, relative in paths.items():
            values = ", ".join(f"plan/{item}" for item in relative) or "nothing"
            lines.append(f"- {subtask_id}: {values}")
        plan_block = "\n\n".join(
            (mode_block, sections["mode_a_rules"], "\n".join(lines))
        )
    else:
        formats = template_sections("plan_formats.md")
        parts = [
            sections[f"mode_b_{suffix.lower()}"],
            _format_paragraphs(attach),
            formats["requirements"],
            formats["check"] + " before sending the first task.",
            sections["mode_b_change_split"],
        ]
        if "graph" in attach:
            parts.append(sections["attach_graph"])
        if "contracts" in attach:
            parts.append(sections["attach_contracts"])
        plan_block = "\n\n".join(parts)

    test_rule = TEST_RULE_C if "contracts" in attach else TEST_RULE
    type2 = sections.get("type2", "") if (Path(task_dir) / "spec_previous.md").is_file() else ""
    type2 = (type2 + " ") if type2 else ""

    base = sections["base"]
    base = base.replace("{{type2}}", type2)
    base = base.replace("{{plan}}", plan_block)
    base = base.replace("{{bus_howto}}", _bus_howto(attach))
    base = base.replace("{{test_rule}}", test_rule)
    return base


def opus_argv(prompt: str) -> tuple[str, ...]:
    return (OPUS_BIN, "-p", prompt, *OPUS_FLAGS)


# ----------------------------------------------------------------------- render


def render(
    task_dir: Path,
    condition: str,
    rep: int,
    plan_dir: Path | None = None,
) -> RunSpec:
    """Render one condition; ``plan_dir`` is required for A-D/A-G/A-C/A-GC."""
    task_dir = Path(task_dir)
    condition = str(condition).strip()
    base, level = split_condition(condition)
    condition = base if level is None else f"{base}@{level}"
    if base not in CONDITIONS:
        raise RenderError(
            f"unknown condition {condition!r}; expected one of {', '.join(CONDITIONS)}"
        )
    if not task_dir.is_dir():
        raise RenderError(f"no task directory: {task_dir}")
    if int(rep) < 1:
        raise RenderError(f"rep must be positive, got {rep}")

    if base in SOLO_CONDITIONS:
        return RunSpec(
            task_dir=task_dir,
            condition=condition,
            rep=int(rep),
            mode="solo",
            prompt=template_text("solo.md"),
        )

    if base == APLAN_CONDITION:
        prompt = _aplan_prompt()
        return RunSpec(
            task_dir=task_dir,
            condition=condition,
            rep=int(rep),
            mode="aplan",
            prompt=prompt,
            opus_argv=opus_argv(prompt),
        )

    if base == APLAN_FINE_CONDITION:
        prompt = _aplan_fine_prompt()
        return RunSpec(
            task_dir=task_dir,
            condition=condition,
            rep=int(rep),
            mode="aplan",
            prompt=prompt,
            opus_argv=opus_argv(prompt),
        )

    if base.startswith("A-"):
        if plan_dir is None:
            raise RenderError(f"{condition} needs the frozen plan directory (plan_dir)")
        plan_dir = Path(plan_dir)
        attach = ATTACH[base.split("-", 1)[1]]
        plan_files = collect_plan_files(plan_dir, attach)
        prompt = _lead_prompt(task_dir, base, plan_dir)
        return RunSpec(
            task_dir=task_dir,
            condition=condition,
            rep=int(rep),
            mode="pair",
            prompt=prompt,
            opus_argv=opus_argv(prompt),
            plan_files=plan_files,
            plan_dir=plan_dir,
        )

    prompt = _lead_prompt(task_dir, base, None)
    return RunSpec(
        task_dir=task_dir,
        condition=condition,
        rep=int(rep),
        mode="pair",
        prompt=prompt,
        opus_argv=opus_argv(prompt),
    )


# -------------------------------------------------------------------------- CLI


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="render.py", description="Print the rendered prompt of one condition."
    )
    parser.add_argument("task_dir")
    parser.add_argument("condition")
    parser.add_argument("rep", type=int)
    parser.add_argument("--plan", default=None, help="frozen plan directory (A-x only)")
    parser.add_argument(
        "--plan-files", action="store_true", help="print the plan file paths instead"
    )
    parser.add_argument("--json", action="store_true", help="print a JSON summary")
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    try:
        spec = render(
            Path(args.task_dir),
            args.condition,
            args.rep,
            Path(args.plan) if args.plan else None,
        )
    except (RenderError, plan_tools.PlanError) as exc:
        print(f"render: {exc}", file=sys.stderr)
        return 2

    if args.plan_files:
        for path in sorted(spec.plan_files):
            print(path)
        return 0
    if args.json:
        summary: dict[str, Any] = {
            "task_id": spec.task_id,
            "condition": spec.condition,
            "rep": spec.rep,
            "mode": spec.mode,
            "opus_argv": list(spec.opus_argv),
            "plan_files": sorted(spec.plan_files),
        }
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 0
    print(spec.prompt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
