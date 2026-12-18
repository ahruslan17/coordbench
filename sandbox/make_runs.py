#!/usr/bin/env python3
"""E14 §3 / E17 §3 / E22 §1: write ``runs.csv`` for tasks × conditions × reps.

    python sandbox/make_runs.py --tasks tasks.txt --conditions S0,APLAN,A-GC \\
        --reps 1-3 --out runs.csv
    python sandbox/make_runs.py --tasks tasks.txt --granularity core --out runs.csv
    python sandbox/make_runs.py --tasks tasks.txt --v2 core --reps 1-2 --out runs.csv

``tasks.txt`` holds one task id per line (blank lines and ``#`` comments are
ignored; commas also work). Conditions are written in the given order, with
``APLAN`` moved to the front so the batch dependency is also visible in the
file. ``--reps`` accepts ``N`` (1..N), ``a-b`` or ``1,2,3``. ``--granularity
core|extension|all`` writes one ``APLAN-FINE`` row per task followed by
``A-D@<level>`` and ``A-GC@<level>`` rows (E17 §3). ``--v2 pilot|core|extension``
writes one ``APLAN-FINE`` row per task followed by ``G0``…``G5`` × ``M1``,
``M2`` rows (E22 §1); the three variants differ only in the tasks and reps the
caller passes, so they share one code path. ``--context F|T|F,T`` (default
``F``) adds the ticket-context rows for ``G2``…``G5`` (E25 §5) and
``--no-plan-rows`` omits the ``APLAN-FINE`` rows.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Iterable, Sequence

HEADER = ("task_id", "condition", "rep")

GRANULARITY_LEVELS = {
    "core": ("s1", "s4", "all"),
    "extension": ("s2", "s8"),
    "all": ("s1", "s2", "s4", "s8", "all"),
}
GRANULARITY_CONDITIONS = ("A-D", "A-GC")
FINE_PLAN_CONDITION = "APLAN-FINE"
PLAN_CONDITIONS = ("APLAN", FINE_PLAN_CONDITION)

# E22 §1: design v2 grid, one row per task × level × mode × rep.
V2_VARIANTS = ("pilot", "core", "extension")
V2_LEVELS = tuple(f"G{index}" for index in range(6))
V2_MODES = ("M1", "M2")
# E25: the references (G0, G1) stay plain; G2…G5 carry the ticket context.
V2_REFERENCE_LEVELS = ("G0", "G1")
V2_TICKET_LEVELS = ("G2", "G3", "G4", "G5")
CONTEXTS = ("F", "T")


class MakeRunsError(ValueError):
    """The task/condition/rep arguments cannot be turned into rows."""


def parse_tasks(value: str) -> list[str]:
    """Task ids from a file (one per line, commas allowed) or a comma list."""
    path = Path(value)
    if path.is_file():
        raw = path.read_text(encoding="utf-8")
    else:
        raw = value
    tasks: list[str] = []
    for line in raw.splitlines():
        line = line.split("#", 1)[0]
        for item in line.replace(",", " ").split():
            if item and item not in tasks:
                tasks.append(item)
    if not tasks:
        raise MakeRunsError(f"no task ids in {value!r}")
    return tasks


def parse_conditions(value: str) -> list[str]:
    conditions = [item.strip() for item in value.split(",") if item.strip()]
    if not conditions:
        raise MakeRunsError("no conditions given")
    # APLAN / APLAN-FINE are prerequisites of every level row: keep them first.
    plans = [item for item in conditions if item.upper() in PLAN_CONDITIONS]
    others = [item for item in conditions if item.upper() not in PLAN_CONDITIONS]
    return plans + others


def parse_contexts(value: str) -> list[str]:
    """``F``, ``T`` or ``F,T`` -> the ordered context list (E25 §5)."""
    contexts: list[str] = []
    for item in str(value).split(","):
        name = item.strip().upper()
        if not name:
            continue
        if name not in CONTEXTS:
            raise MakeRunsError(
                f"unknown context {name!r}; expected one of {', '.join(CONTEXTS)}"
            )
        if name not in contexts:
            contexts.append(name)
    if not contexts:
        raise MakeRunsError("no context given")
    return contexts


def parse_reps(value: str) -> list[int]:
    reps: list[int] = []
    for part in str(value).replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            start, _, end = part.partition("-")
            try:
                first, last = int(start), int(end)
            except ValueError as exc:
                raise MakeRunsError(f"bad rep range: {part!r}") from exc
            if first < 1 or last < first:
                raise MakeRunsError(f"bad rep range: {part!r}")
            reps.extend(range(first, last + 1))
        else:
            try:
                number = int(part)
            except ValueError as exc:
                raise MakeRunsError(f"bad rep: {part!r}") from exc
            if number < 1:
                raise MakeRunsError(f"rep must be positive, got {number}")
            reps.append(number)
    if not reps:
        raise MakeRunsError("no reps given")
    return sorted(set(reps))


def rows(tasks: Iterable[str], conditions: Iterable[str], reps: Iterable[int]) -> list[tuple[str, str, int]]:
    return [
        (task, condition, rep)
        for task in tasks
        for condition in conditions
        for rep in reps
    ]


def granularity_rows(
    tasks: Iterable[str], granularity: str, reps: Iterable[int]
) -> list[tuple[str, str, int]]:
    """``APLAN-FINE`` once per task, then every ``A-x@<level>`` row (E17 §3)."""
    if granularity not in GRANULARITY_LEVELS:
        raise MakeRunsError(
            f"unknown granularity {granularity!r}; expected one of "
            f"{', '.join(GRANULARITY_LEVELS)}"
        )
    levels = GRANULARITY_LEVELS[granularity]
    rep_list = list(reps)
    items: list[tuple[str, str, int]] = []
    for task in tasks:
        items.append((task, FINE_PLAN_CONDITION, 1))
        for level in levels:
            for condition in GRANULARITY_CONDITIONS:
                for rep in rep_list:
                    items.append((task, f"{condition}@{level}", rep))
    return items


def v2_rows(
    tasks: Iterable[str],
    variant: str,
    reps: Iterable[int],
    context: str = "F",
    *,
    plan_rows: bool = True,
) -> list[tuple[str, str, int]]:
    """``APLAN-FINE`` once per task, then every ``G<k>-M<m>`` row (E22 §1, E25 §5).

    ``pilot``, ``core`` and ``extension`` differ only in the tasks and reps the
    caller passes, so all three use this one code path. ``context`` is ``F``,
    ``T`` or ``F,T``; ``-T`` rows exist only for G2…G5.
    """
    if variant not in V2_VARIANTS:
        raise MakeRunsError(
            f"unknown v2 variant {variant!r}; expected one of {', '.join(V2_VARIANTS)}"
        )
    contexts = parse_contexts(context)
    rep_list = list(reps)
    items: list[tuple[str, str, int]] = []
    for task in tasks:
        if plan_rows:
            items.append((task, FINE_PLAN_CONDITION, 1))
        plain_levels = V2_LEVELS if "F" in contexts else V2_REFERENCE_LEVELS
        for level in plain_levels:
            for mode in V2_MODES:
                for rep in rep_list:
                    items.append((task, f"{level}-{mode}", rep))
        if "T" in contexts:
            for level in V2_TICKET_LEVELS:
                for mode in V2_MODES:
                    for rep in rep_list:
                        items.append((task, f"{level}-{mode}-T", rep))
    return items


def render_csv(items: Iterable[tuple[str, str, int]]) -> str:
    lines = [",".join(HEADER)]
    for task, condition, rep in items:
        if "," in task or "," in condition:
            raise MakeRunsError("task ids and conditions must not contain commas")
        lines.append(f"{task},{condition},{rep}")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="make_runs.py", description="Write runs.csv for a batch (E14 §3)."
    )
    parser.add_argument("--tasks", required=True, help="file with task ids (or a comma list)")
    parser.add_argument(
        "--conditions",
        default=None,
        help="comma list of conditions, e.g. S0,APLAN,A-GC",
    )
    parser.add_argument(
        "--granularity",
        choices=tuple(GRANULARITY_LEVELS),
        default=None,
        help="write the granularity sub-experiment rows instead of --conditions",
    )
    parser.add_argument(
        "--v2",
        choices=V2_VARIANTS,
        default=None,
        help="write the design v2 grid (APLAN-FINE + G0…G5 × M1, M2)",
    )
    parser.add_argument(
        "--context",
        default="F",
        metavar="F|T|F,T",
        help="v2 context: F (full spec.md), T (ticket slices) or F,T (default: F)",
    )
    parser.add_argument(
        "--no-plan-rows",
        action="store_true",
        help="omit the APLAN-FINE rows (plans are frozen outside the harness)",
    )
    parser.add_argument("--reps", default="1", help="N, a-b or 1,2,3 (default: 1)")
    parser.add_argument("--out", default="runs.csv", help="output CSV (default: runs.csv)")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    try:
        tasks = parse_tasks(args.tasks)
        reps = parse_reps(args.reps)
        if args.v2 and (args.granularity or args.conditions):
            raise MakeRunsError("use only one of --v2, --granularity or --conditions")
        if not args.v2 and (args.no_plan_rows or args.context.strip().upper() != "F"):
            raise MakeRunsError("--context and --no-plan-rows need --v2")
        if args.v2:
            items = v2_rows(
                tasks,
                args.v2,
                reps,
                args.context,
                plan_rows=not args.no_plan_rows,
            )
        elif args.granularity:
            items = granularity_rows(tasks, args.granularity, reps)
        elif args.conditions:
            conditions = parse_conditions(args.conditions)
            items = rows(tasks, conditions, reps)
        else:
            raise MakeRunsError("one of --v2, --granularity or --conditions is required")
        text = render_csv(items)
    except (MakeRunsError, OSError) as exc:
        print(f"make_runs: {exc}", file=sys.stderr)
        return 2
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
