#!/usr/bin/env python3
"""E14 §3 / E22 §2: run a list of experiments through ``sandbox/run.py``.

    python sandbox/batch.py --runs runs.csv [--parallel N] [--shuffle-seed S] [--dry-run]

``runs.csv`` holds ``task_id,condition,rep`` (the generator is
``sandbox/make_runs.py``). Runs already archived (``COMPLETE``) are skipped, an
``APLAN`` run always goes before the ``A-x`` runs of the same task, and
``coordbench-runs/batch.log`` records what happened. A run whose live directory
survived a crash is moved aside and started again, so the batch resumes.

Design v2 conditions ``G<k>-M<m>`` run as ``run.py --mode pipeline`` without a
token file or an Opus command (E20 §2). ``G1``…``G5`` of a task wait for that
task's ``APLAN-FINE``; ``G0`` does not. ``--parallel N`` allows up to N pipeline
runs at once while Opus runs stay strictly serial; ``--shuffle-seed S`` picks
the next ready row with ``random.Random(S)``.

No model, bwrap or docker is used here: every row is one ``run.py`` process.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import random
import re
import subprocess
import sys
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Callable, Iterable, Sequence

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from runlib import layout as layout_lib  # noqa: E402

ROOT = HERE.parent
RUN_SCRIPT = HERE / "run.py"
DEFAULT_RUNS_ROOT = ROOT.parent / "coordbench-runs"
DEFAULT_TASKS_ROOT = ROOT / "tasks_out"
DEFAULT_TIMEOUT_S = 7200.0
DEFAULT_EXECUTOR_TIMEOUT_S = 1800.0
HEADER = ("task_id", "condition", "rep")
FINE_PLAN = "APLAN-FINE"
PLAN_CONDITIONS = ("APLAN", FINE_PLAN)
FINE_PLAN_ATTEMPTS = 2
LOG_NAME = "batch.log"
CRASH_SUFFIX = ".crashed"

# E22 §1: one row per level × review mode of the v2 grid; E25 adds `-T`.
PIPELINE_RE = re.compile(r"^G([0-5])-M([12])(?:-T)?$")
PIPELINE_LEVELS = tuple(f"G{index}" for index in range(6))
# E17 §1: condition strings accepted by the renderer, plus their levels.
CONDITION_BASES = frozenset(
    {
        "S0", "S2", "APLAN", "APLAN-FINE",
        "A-D", "A-G", "A-C", "A-GC",
        "B-D", "B-G", "B-C", "B-GC",
    }
)
GRANULARITY_BASES = ("A-D", "A-GC")
GRANULARITY_LEVELS = ("s1", "s2", "s4", "s8", "all")
SOLO_BASES = ("S0", "S2")


def condition_level(condition: str) -> str | None:
    """``A-GC@s4`` -> ``s4``; plain conditions have no level."""
    value = str(condition).strip()
    return value.split("@", 1)[1].strip().lower() if "@" in value else None


def pipeline_match(condition: str) -> re.Match[str] | None:
    """``G3-M2`` -> the regex match; other conditions -> ``None``."""
    return PIPELINE_RE.fullmatch(str(condition).strip().upper())


def validate_condition(condition: str) -> None:
    """Reject a condition the harness cannot run (E22 §2: before anything starts)."""
    raw = str(condition).strip()
    value = raw.upper()
    if pipeline_match(value):
        return
    if "@" in value:
        base, _, level = raw.partition("@")
        base = base.strip().upper()
        level = level.strip().lower()
        if base not in GRANULARITY_BASES:
            raise BatchError(
                f"condition {condition!r} cannot carry a granularity level; "
                f"only {', '.join(GRANULARITY_BASES)} do"
            )
        if level not in GRANULARITY_LEVELS:
            raise BatchError(
                f"unknown granularity level {level!r} in {condition!r}; "
                f"expected one of {', '.join(GRANULARITY_LEVELS)}"
            )
        return
    if value not in CONDITION_BASES:
        expected = ", ".join(PIPELINE_LEVELS) + "-M1|M2, " + ", ".join(sorted(CONDITION_BASES))
        raise BatchError(f"unknown condition {condition!r}; expected one of {expected}")


def plan_status(runs_root: Path, row: "Row") -> str | None:
    """``plan_status`` of an archived run's manifest, if any."""
    manifest = Path(runs_root) / "archive" / row.run_id / "manifest.json"
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload.get("plan_status") if isinstance(payload, dict) else None


class BatchError(RuntimeError):
    """The run list cannot be loaded or scheduled."""


@dataclass(frozen=True)
class Row:
    """One ``task_id,condition,rep`` line."""

    task_id: str
    condition: str
    rep: int

    @property
    def run_id(self) -> str:
        return layout_lib.run_id_for(self.task_id, self.condition, self.rep)

    @property
    def is_plan(self) -> bool:
        return self.condition.strip().upper() in PLAN_CONDITIONS

    @property
    def is_fine_plan(self) -> bool:
        return self.condition.strip().upper() == FINE_PLAN

    @property
    def is_mode_a(self) -> bool:
        return self.condition.strip().upper().startswith("A-")

    @property
    def is_pipeline(self) -> bool:
        return pipeline_match(self.condition) is not None

    @property
    def pipeline_level(self) -> str | None:
        match = pipeline_match(self.condition)
        return f"G{match.group(1)}" if match else None

    @property
    def needs_fine_plan(self) -> bool:
        """``G1``…``G5`` and ``A-x@<level>`` wait for the task's fine plan."""
        if self.is_pipeline:
            return self.pipeline_level != "G0"
        return self.is_mode_a and condition_level(self.condition) is not None

    @property
    def is_solo(self) -> bool:
        return self.condition.strip().upper().partition("@")[0] in SOLO_BASES

    @property
    def is_opus(self) -> bool:
        """APLAN and every pair-mode (non-solo, non-pipeline) run is Opus."""
        return not self.is_pipeline and not self.is_solo


def parse_runs(text: str) -> list[Row]:
    """Parse ``task_id,condition,rep`` rows; the header and ``#`` lines are ignored."""
    rows: list[Row] = []
    seen: set[str] = set()
    for number, line in enumerate(io.StringIO(text).read().splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        fields = next(csv.reader([stripped]))
        if tuple(field.strip() for field in fields) == HEADER:
            continue
        if len(fields) != 3:
            raise BatchError(f"line {number}: expected task_id,condition,rep, got {line!r}")
        task_id, condition, raw_rep = (field.strip() for field in fields)
        if not task_id or not condition:
            raise BatchError(f"line {number}: task_id and condition must not be empty")
        try:
            rep = int(raw_rep)
        except ValueError as exc:
            raise BatchError(f"line {number}: rep is not an integer: {raw_rep!r}") from exc
        if rep < 1:
            raise BatchError(f"line {number}: rep must be positive, got {rep}")
        row = Row(task_id=task_id, condition=condition, rep=rep)
        if row.run_id in seen:
            raise BatchError(f"line {number}: duplicate run {row.run_id}")
        seen.add(row.run_id)
        rows.append(row)
    if not rows:
        raise BatchError("the run list is empty")
    return rows


def load_runs(path: Path) -> list[Row]:
    try:
        return parse_runs(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise BatchError(f"cannot read {path}: {exc}") from exc


def dependency_map(rows: Iterable[Row]) -> dict[str, set[str]]:
    """Direct prerequisites of every row.

    ``A-x`` waits for the task's ``APLAN``; ``G1``…``G5`` and ``A-x@<level>``
    wait for the task's first ``APLAN-FINE``; ``G0`` never waits.
    """
    ordered = list(rows)
    prerequisites: dict[str, set[str]] = {row.run_id: set() for row in ordered}
    first_plan: dict[str, str] = {}
    first_fine: dict[str, str] = {}
    for row in ordered:
        if row.is_plan:
            first_plan.setdefault(row.task_id, row.run_id)
        if row.is_fine_plan:
            first_fine.setdefault(row.task_id, row.run_id)
    for row in ordered:
        fine_id = first_fine.get(row.task_id)
        if fine_id and row.needs_fine_plan and fine_id != row.run_id:
            prerequisites[row.run_id].add(fine_id)
        if (
            row.is_mode_a
            and condition_level(row.condition) is None
            and row.task_id in first_plan
        ):
            plan_id = first_plan[row.task_id]
            if plan_id != row.run_id:
                prerequisites[row.run_id].add(plan_id)
    return prerequisites


def order_rows(rows: Iterable[Row]) -> list[Row]:
    """Stable topological order: plans first, then the file order (E14 §3)."""
    ordered = list(rows)
    prerequisites = dependency_map(ordered)

    result: list[Row] = []
    done: set[str] = set()
    pending = ordered
    while pending:
        ready = [row for row in pending if prerequisites[row.run_id] <= done]
        if not ready:
            names = ", ".join(row.run_id for row in pending)
            raise BatchError(f"dependency cycle among runs: {names}")
        # Plans first, then the file order; one row per step keeps the order
        # deterministic while still honouring the prerequisites.
        chosen = min(ready, key=lambda row: (0 if row.is_plan else 1, ordered.index(row)))
        result.append(chosen)
        done.add(chosen.run_id)
        pending = [item for item in pending if item is not chosen]
    return result


def shuffled_order(rows: Iterable[Row], seed: int, archived: Iterable[str]) -> list[Row]:
    """Deterministic order: pick a random ready row with ``random.Random(seed)``."""
    ordered = list(rows)
    prerequisites = dependency_map(ordered)
    done = set(archived)
    rng = random.Random(seed)
    pending = list(ordered)
    result: list[Row] = []
    while pending:
        ready = [row for row in pending if prerequisites[row.run_id] <= done]
        if not ready:
            names = ", ".join(row.run_id for row in pending)
            raise BatchError(f"dependency cycle among runs: {names}")
        chosen = rng.choice(ready)
        result.append(chosen)
        pending.remove(chosen)
        done.add(chosen.run_id)
    return result


def is_archived(runs_root: Path, row: Row) -> bool:
    return (Path(runs_root) / "archive" / row.run_id / "COMPLETE").is_file()


def live_dir(runs_root: Path, row: Row) -> Path:
    return Path(runs_root) / "live" / row.run_id


def runner_command(
    row: Row,
    *,
    runs_root: Path,
    tasks_root: Path,
    plans_root: Path | None,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    executor_timeout_s: float = DEFAULT_EXECUTOR_TIMEOUT_S,
    token_file: Path | None = None,
    image: str | None = None,
    claude_dir: str | None = None,
) -> list[str]:
    """The exact ``run.py`` argv of one row (E20 §2 for ``G<k>-M<m>``)."""
    argv = [sys.executable, str(RUN_SCRIPT)]
    if row.is_pipeline:
        argv += ["--mode", "pipeline"]
    argv += [
        "--task", str(Path(tasks_root) / row.task_id),
        "--condition", row.condition,
        "--rep", str(row.rep),
        "--timeout", f"{float(timeout_s):g}",
        "--executor-timeout", f"{float(executor_timeout_s):g}",
        "--runs-root", str(runs_root),
        "--plans-root", str(plans_root if plans_root else Path(runs_root) / "plans"),
    ]
    if row.is_pipeline:
        # No token file and no Opus command in pipeline mode; the DeepSeek
        # sandbox image is still the host's choice.
        if image:
            argv += ["--image", image]
        return argv
    if token_file is not None:
        argv += ["--token-file", str(token_file)]
    if image:
        argv += ["--image", image]
    if claude_dir:
        argv += ["--claude-dir", claude_dir]
    return argv


def default_runner(argv: Sequence[str]) -> int:
    proc = subprocess.run(list(argv), check=False)
    return int(proc.returncode)


@dataclass
class FinePlanState:
    """The ``APLAN-FINE`` attempts of one task (E17 §3: at most two)."""

    task_id: str
    rows: list[Row]
    attempts: int = 0
    next_rep: int = 1
    used: set[str] = field(default_factory=set)
    failed_attempts: list[str] = field(default_factory=list)
    state: str = "pending"  # pending | running | ok | failed


class Batch:
    """Order, skip, schedule and log one run list."""

    def __init__(
        self,
        runs_root: Path,
        *,
        runner: Callable[[Sequence[str], Row], int] | None = None,
        command_for: Callable[[Row], Sequence[str]] | None = None,
        parallel: int = 1,
        shuffle_seed: int | None = None,
        log_path: Path | None = None,
        clock: Callable[[], str] | None = None,
    ) -> None:
        self.runs_root = Path(runs_root)
        self.runner = runner or (lambda argv, row: default_runner(argv))
        self.command_for = command_for or (lambda row: runner_command(row, runs_root=self.runs_root,
                                                                      tasks_root=DEFAULT_TASKS_ROOT,
                                                                      plans_root=None))
        self.parallel = int(parallel)
        if self.parallel < 1:
            raise BatchError("--parallel must be at least 1")
        self.shuffle_seed = None if shuffle_seed is None else int(shuffle_seed)
        self.log_path = Path(log_path) if log_path else self.runs_root / LOG_NAME
        self.clock = clock or (lambda: datetime.now(UTC).replace(microsecond=0).isoformat())

    # ------------------------------------------------------------------ logging

    def log(self, message: str, row: Row | None = None) -> None:
        prefix = f"{self.clock()} "
        if row is not None:
            prefix += f"{row.run_id} "
        line = prefix + message + "\n"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as sink:
            sink.write(line)
        print(line.rstrip())

    # ----------------------------------------------------------------- ordering

    def validate(self, rows: Iterable[Row]) -> None:
        for row in rows:
            validate_condition(row.condition)

    def plan(self, rows: Iterable[Row]) -> list[Row]:
        ordered = list(rows)
        if self.shuffle_seed is None:
            return order_rows(ordered)
        archived = {row.run_id for row in ordered if is_archived(self.runs_root, row)}
        return shuffled_order(ordered, self.shuffle_seed, archived)

    def dry_run(self, rows: Iterable[Row]) -> list[str]:
        """Return the execution order as text lines, archived rows marked."""
        lines: list[str] = []
        for row in self.plan(rows):
            suffix = "  (archived: skip)" if is_archived(self.runs_root, row) else ""
            lines.append(f"{row.run_id}{suffix}")
        return lines

    # -------------------------------------------------------------------- run

    def _archived(self, row: Row) -> bool:
        return is_archived(self.runs_root, row)

    def _move_crashed_live(self, row: Row) -> None:
        live = live_dir(self.runs_root, row)
        if not live.is_dir():
            return
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        target = live.with_name(f"{live.name}{CRASH_SUFFIX}-{stamp}")
        index = 1
        while target.exists():
            target = live.with_name(f"{live.name}{CRASH_SUFFIX}-{stamp}-{index}")
            index += 1
        live.rename(target)
        self.log(f"moved the interrupted live directory to {target.name}", row)

    def run(self, rows: Iterable[Row], *, dry_run: bool = False) -> dict[str, object]:
        ordered = list(rows)
        self.validate(ordered)
        if dry_run:
            lines = self.dry_run(ordered)
            for line in lines:
                print(line)
            print(
                f"batch: start the host side with hostd --max-runs at least {self.parallel} "
                f"for --parallel {self.parallel}",
                file=sys.stderr,
            )
            return {
                "ok": True,
                "dry_run": True,
                "order": lines,
                "hostd_max_runs": self.parallel,
            }

        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        if self.shuffle_seed is None:
            ordered = order_rows(ordered)
        self.log(f"batch start: {len(ordered)} row(s), parallel={self.parallel}")
        self.log(
            f"hostd --max-runs must be at least {self.parallel} for --parallel {self.parallel} "
            "(the host side is started by the user)"
        )
        skipped: list[str] = []
        failed: list[str] = []
        failed_set: set[str] = set()

        done: set[str] = set()
        for row in ordered:
            if self._archived(row):
                skipped.append(row.run_id)
                done.add(row.run_id)
                self.log("skip: already archived", row)

        fine_states = self._fine_states(ordered)
        for state in fine_states.values():
            if state.state == "failed":
                for run_id in state.failed_attempts:
                    if run_id not in failed_set:
                        failed.append(run_id)
                        failed_set.add(run_id)
        pending = [
            row for row in ordered if not row.is_fine_plan and row.run_id not in done
        ]
        prerequisites = dependency_map(pending)
        rng = random.Random(self.shuffle_seed) if self.shuffle_seed is not None else None
        running: dict[Future[int], tuple[str, FinePlanState | None, Row]] = {}
        slots = 0
        serial = 0

        def fine_pending() -> bool:
            return any(state.state in ("pending", "running") for state in fine_states.values())

        with ThreadPoolExecutor(max_workers=self.parallel + 1) as pool:
            while pending or running or fine_pending():
                # Skip rows whose prerequisite failed or whose fine plan never froze.
                still: list[Row] = []
                for row in pending:
                    if row.needs_fine_plan:
                        state = fine_states.get(row.task_id)
                        if state is not None and state.state == "failed":
                            skipped.append(row.run_id)
                            done.add(row.run_id)
                            self.log(
                                f"skip: fine plan invalid after {state.attempts} attempt(s)",
                                row,
                            )
                            continue
                    blockers = prerequisites[row.run_id] & failed_set
                    if blockers:
                        skipped.append(row.run_id)
                        done.add(row.run_id)
                        self.log(
                            "skip: prerequisite failed: " + ", ".join(sorted(blockers)), row
                        )
                        continue
                    still.append(row)
                pending = still

                # Start as many rows as the two capacity pools allow. Pipeline
                # rows share ``--parallel`` slots; every other run (Opus, solo,
                # plan) is strictly serial and may overlap with the pipeline.
                while True:
                    fine_candidates = [
                        state for state in fine_states.values() if state.state == "pending"
                    ]
                    row_candidates = [
                        row
                        for row in pending
                        if self._row_ready(row, prerequisites, done, fine_states)
                    ]
                    choices: list[tuple[str, FinePlanState | Row]] = []
                    if serial < 1:
                        choices += [("fine", state) for state in fine_candidates]
                    for row in row_candidates:
                        if row.is_pipeline:
                            if slots < self.parallel:
                                choices.append(("row", row))
                        elif serial < 1:
                            choices.append(("row", row))
                    if not choices:
                        break
                    kind, item = rng.choice(choices) if rng else choices[0]
                    if kind == "fine":
                        state = item
                        assert isinstance(state, FinePlanState)
                        row = self._next_fine_row(state, done)
                        state.used.add(row.run_id)
                        state.attempts += 1
                        state.state = "running"
                        running[pool.submit(self._execute, row)] = ("fine", state, row)
                        serial += 1
                    else:
                        assert isinstance(item, Row)
                        pending.remove(item)
                        running[pool.submit(self._execute, item)] = ("row", None, item)
                        if item.is_pipeline:
                            slots += 1
                        else:
                            serial += 1

                if not running:
                    if pending or fine_pending():
                        names = ", ".join(row.run_id for row in pending) or ", ".join(
                            state.task_id for state in fine_states.values()
                        )
                        raise BatchError(f"dependency cycle among runs: {names}")
                    break

                finished, _ = wait(running, return_when=FIRST_COMPLETED)
                for future in finished:
                    kind, state, row = running.pop(future)
                    code = int(future.result())
                    if kind == "fine":
                        assert state is not None
                        serial -= 1
                        self._finish_fine(state, row, code, failed, failed_set)
                    elif row.is_pipeline:
                        slots -= 1
                        self._finish_row(row, code, done, failed, failed_set)
                    else:
                        serial -= 1
                        self._finish_row(row, code, done, failed, failed_set)

        result = {
            "ok": not failed,
            "rows": len(ordered),
            "skipped": skipped,
            "failed": failed,
            "parallel": self.parallel,
            "hostd_max_runs": self.parallel,
            "log": str(self.log_path),
        }
        self.log(
            f"batch finish: {len(ordered) - len(skipped) - len(failed)} ok, "
            f"{len(skipped)} skipped, {len(failed)} failed"
        )
        return result

    # ----------------------------------------------------------------- steps

    def _execute(self, row: Row) -> int:
        self._move_crashed_live(row)
        argv = list(self.command_for(row))
        self.log("start: " + " ".join(argv), row)
        try:
            return int(self.runner(argv, row))
        except Exception as exc:  # noqa: BLE001 - one row must not stop the batch
            self.log(f"runner raised {type(exc).__name__}: {exc}", row)
            return 1

    def _finish_row(
        self,
        row: Row,
        code: int,
        done: set[str],
        failed: list[str],
        failed_set: set[str],
    ) -> None:
        done.add(row.run_id)
        if code == 0 and self._archived(row):
            self.log("done", row)
            return
        failed.append(row.run_id)
        failed_set.add(row.run_id)
        self.log(f"failed: exit {code}", row)

    def _fine_states(self, ordered: Sequence[Row]) -> dict[str, FinePlanState]:
        by_task: dict[str, list[Row]] = {}
        for row in ordered:
            if row.is_fine_plan:
                by_task.setdefault(row.task_id, []).append(row)

        states: dict[str, FinePlanState] = {}
        for task_id, rows in by_task.items():
            rows = sorted(rows, key=lambda item: item.rep)
            state = FinePlanState(
                task_id=task_id,
                rows=rows,
                next_rep=max([row.rep for row in rows] + [0]) + 1,
            )
            if any(
                self._archived(row) and plan_status(self.runs_root, row) == "frozen"
                for row in rows
            ):
                state.state = "ok"
                state.attempts = sum(1 for row in rows if self._archived(row))
                self.log("skip: fine plan already frozen", rows[0])
            else:
                state.attempts = sum(1 for row in rows if self._archived(row))
                if state.attempts >= FINE_PLAN_ATTEMPTS:
                    state.state = "failed"
                    state.failed_attempts = [
                        row.run_id for row in rows if self._archived(row)
                    ]
                    self.log(
                        f"skip: fine plan invalid after {state.attempts} attempt(s)", rows[0]
                    )
            states[task_id] = state
        return states

    def _next_fine_row(self, state: FinePlanState, done: set[str]) -> Row:
        for row in state.rows:
            if row.run_id in state.used or row.run_id in done or self._archived(row):
                continue
            return row
        row = Row(task_id=state.task_id, condition=FINE_PLAN, rep=state.next_rep)
        state.next_rep += 1
        state.rows.append(row)
        return row

    def _finish_fine(
        self,
        state: FinePlanState,
        row: Row,
        code: int,
        failed: list[str],
        failed_set: set[str],
    ) -> None:
        if self._archived(row) and plan_status(self.runs_root, row) == "frozen":
            state.state = "ok"
            self.log("done", row)
            return
        if self._archived(row):
            status = plan_status(self.runs_root, row)
            self.log(f"fine plan not frozen: {status or 'missing status'}", row)
        else:
            self.log(f"failed: exit {code}", row)
        state.failed_attempts.append(row.run_id)
        if state.attempts >= FINE_PLAN_ATTEMPTS:
            state.state = "failed"
            for run_id in state.failed_attempts:
                if run_id not in failed_set:
                    failed.append(run_id)
                    failed_set.add(run_id)
            self.log(
                f"skip: fine plan invalid after {state.attempts} attempt(s)", state.rows[0]
            )
        else:
            state.state = "pending"

    def _row_ready(
        self,
        row: Row,
        prerequisites: dict[str, set[str]],
        done: set[str],
        fine_states: dict[str, FinePlanState],
    ) -> bool:
        if not prerequisites[row.run_id] <= done:
            return False
        if row.needs_fine_plan:
            state = fine_states.get(row.task_id)
            if state is not None and state.state != "ok":
                return False
        return True


# -------------------------------------------------------------------------- CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="batch.py", description="Run a list of CoordBench runs (E14 §3, E22 §2)."
    )
    parser.add_argument("--runs", required=True, help="runs.csv: task_id,condition,rep")
    parser.add_argument(
        "--runs-root", default=str(DEFAULT_RUNS_ROOT), help="host directory of live/, archive/, plans/"
    )
    parser.add_argument("--tasks-root", default=str(DEFAULT_TASKS_ROOT))
    parser.add_argument("--plans-root", default=None)
    parser.add_argument("--parallel", type=int, default=1, help="pipeline runs at once (N ≥ 1)")
    parser.add_argument(
        "--shuffle-seed",
        type=int,
        default=None,
        help="pick the next ready row with random.Random(S)",
    )
    parser.add_argument("--dry-run", action="store_true", help="print the order and exit")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S)
    parser.add_argument("--executor-timeout", type=float, default=DEFAULT_EXECUTOR_TIMEOUT_S)
    parser.add_argument("--token-file", default=None)
    parser.add_argument("--image", default=None)
    parser.add_argument("--claude-dir", default=None)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    try:
        rows = load_runs(Path(args.runs))
        runs_root = Path(args.runs_root)
        plans_root = Path(args.plans_root) if args.plans_root else runs_root / "plans"

        def command_for(row: Row) -> Sequence[str]:
            return runner_command(
                row,
                runs_root=runs_root,
                tasks_root=Path(args.tasks_root),
                plans_root=plans_root,
                timeout_s=args.timeout,
                executor_timeout_s=args.executor_timeout,
                token_file=Path(args.token_file) if args.token_file else None,
                image=args.image,
                claude_dir=args.claude_dir,
            )

        batch = Batch(
            runs_root,
            command_for=command_for,
            parallel=args.parallel,
            shuffle_seed=args.shuffle_seed,
        )
        result = batch.run(rows, dry_run=args.dry_run)
    except BatchError as exc:
        print(f"batch: {exc}", file=sys.stderr)
        return 2
    if args.dry_run:
        return 0
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
