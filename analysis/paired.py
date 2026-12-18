"""Paired comparisons and the corrected RSR (E32).

Reads a collected results directory (``analysis.collect`` output) and the run
archives, recomputes the requirement-solve rate without failed tests and
requirements excluded on the command line, and reports per-task paired
comparisons for the corrected RSR and for log tokens.

    python -m analysis.paired --results <dir> --archive <dir> --tasks <dir> \\
        [--exclude-tests a,b] [--exclude-reqs domain:R17] --out <dir>

Stdlib only; no model calls.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

REQ_TEST_RE = re.compile(
    r'@pytest\.mark\.reqs\(([^)]*)\)\s*\n(?:@[^\n]*\n)*def (test_\w+)'
)
REQ_VALUE_RE = re.compile(r'"(R\d+)"')
FAILED_TEST_RE = re.compile(r"FAILED \S+::(\w+)")

LEVELS = ("G0", "G1", "G2", "G3", "G4", "G5")
PRIMARY_LEVELS = ("G1", "G2", "G3", "G4", "G5")
MODES = ("M1", "M2")

BOOTSTRAP_RESAMPLES = 4000
BOOTSTRAP_SEED = 1
BOOTSTRAP_LOW_INDEX = 100
BOOTSTRAP_HIGH_INDEX = 3899

RUNS_ADJ_FIELDS = [
    "run_id",
    "task_id",
    "domain",
    "level",
    "review_mode",
    "rsr",
    "rsr_adj",
    "tokens_total",
    "wall_time_s",
]

PAIRED_FIELDS = [
    "comparison",
    "metric",
    "n_tasks",
    "mean_diff",
    "ci_low",
    "ci_high",
    "better",
    "worse",
    "equal",
    "p_value",
]


@dataclass(frozen=True)
class PairedStats:
    mean_diff: float
    ci_low: float
    ci_high: float
    better: int
    worse: int
    equal: int
    p_value: float


@dataclass(frozen=True)
class PairedRow:
    comparison: str
    metric: str
    n_tasks: int
    mean_diff: float
    ci_low: float
    ci_high: float
    better: int
    worse: int
    equal: int
    p_value: float


# --------------------------------------------------------------------- inputs


def read_runs(results_dir: Path) -> list[dict[str, str]]:
    with (Path(results_dir) / "runs.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_requirements(results_dir: Path) -> dict[str, list[str]]:
    requirements: dict[str, list[str]] = {}
    with (Path(results_dir) / "requirements.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        for row in csv.DictReader(handle):
            requirements.setdefault(row["run_id"], []).append(row["requirement"])
    return requirements


def load_task_requirements(
    tasks_dir: Path, task_ids: Iterable[str]
) -> dict[str, dict[str, tuple[str, ...]]]:
    """Map task id -> hidden test name -> requirement labels marked on it."""
    mapping: dict[str, dict[str, tuple[str, ...]]] = {}
    tasks_dir = Path(tasks_dir)
    for task_id in task_ids:
        tests: dict[str, tuple[str, ...]] = {}
        for path in sorted(tasks_dir.glob(f"{task_id}/hidden/tests/*.py")):
            source = path.read_text(encoding="utf-8")
            for match in REQ_TEST_RE.finditer(source):
                reqs = tuple(REQ_VALUE_RE.findall(match.group(1)))
                tests[match.group(2)] = reqs
        mapping[task_id] = tests
    return mapping


def failed_tests(archive_dir: Path, run_id: str) -> set[str]:
    grade_path = Path(archive_dir) / run_id / "grade.json"
    grade = json.loads(grade_path.read_text(encoding="utf-8"))
    stdout = grade["suites"]["hidden"]["command"]["stdout"]
    return set(FAILED_TEST_RE.findall(stdout))


def parse_exclude_tests(values: Sequence[str] | None) -> set[str]:
    excluded: set[str] = set()
    for raw in values or ():
        for part in raw.split(","):
            name = part.strip()
            if name:
                excluded.add(name)
    return excluded


def parse_exclude_reqs(values: Sequence[str] | None) -> dict[str, set[str]]:
    excluded: dict[str, set[str]] = {}
    for raw in values or ():
        entry = raw.strip()
        if not entry:
            continue
        domain, sep, requirement = entry.partition(":")
        domain = domain.strip()
        requirement = requirement.strip()
        if not sep or not domain or not requirement:
            raise ValueError(
                f"--exclude-reqs entry must be domain:requirement, got {raw!r}"
            )
        excluded.setdefault(domain, set()).add(requirement)
    return excluded


# --------------------------------------------------------------- corrected RSR


def compute_corrected_rsr(
    run: Mapping[str, str],
    requirements_by_run: Mapping[str, Sequence[str]],
    test_reqs_by_task: Mapping[str, Mapping[str, Sequence[str]]],
    archive_dir: Path,
    excluded_tests: set[str] | None = None,
    excluded_reqs_by_domain: Mapping[str, set[str]] | None = None,
) -> float:
    excluded_tests = excluded_tests or set()
    excluded_reqs_by_domain = excluded_reqs_by_domain or {}

    failed = failed_tests(archive_dir, run["run_id"])
    test_reqs = test_reqs_by_task.get(run["task_id"], {})
    failed_reqs: set[str] = set()
    for test_name in failed:
        if test_name in excluded_tests:
            continue
        failed_reqs.update(test_reqs.get(test_name, ()))

    drop = excluded_reqs_by_domain.get(run["domain"], set())
    reqs = [req for req in requirements_by_run[run["run_id"]] if req not in drop]
    if not reqs:
        raise ValueError(f"no requirements left for run {run['run_id']}")
    solved = [req not in failed_reqs for req in reqs]
    return sum(solved) / len(solved)


# ------------------------------------------------------------- paired metrics


def bootstrap_ci(diffs: Sequence[float]) -> tuple[float, float]:
    values = list(diffs)
    rng = random.Random(BOOTSTRAP_SEED)
    means = sorted(
        statistics.mean(rng.choices(values, k=len(values)))
        for _ in range(BOOTSTRAP_RESAMPLES)
    )
    return means[BOOTSTRAP_LOW_INDEX], means[BOOTSTRAP_HIGH_INDEX]


def sign_test_p(better: int, worse: int) -> float:
    n = better + worse
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(0, min(better, worse) + 1))
    return min(1.0, 2.0 * tail / (2 ** n))


def paired_stats(diffs: Sequence[float]) -> PairedStats:
    values = list(diffs)
    if not values:
        raise ValueError("paired_stats needs at least one difference")
    ci_low, ci_high = bootstrap_ci(values)
    better = sum(value > 0 for value in values)
    worse = sum(value < 0 for value in values)
    equal = len(values) - better - worse
    return PairedStats(
        mean_diff=statistics.mean(values),
        ci_low=ci_low,
        ci_high=ci_high,
        better=better,
        worse=worse,
        equal=equal,
        p_value=sign_test_p(better, worse),
    )


def paired_differences(
    runs: Sequence[Mapping[str, str]],
    metric: Callable[[Mapping[str, str]], float],
    arm_a: Callable[[Mapping[str, str]], bool],
    arm_b: Callable[[Mapping[str, str]], bool],
) -> list[float]:
    """Per-task differences ``mean(metric in b) - mean(metric in a)``."""
    a_values: dict[str, list[float]] = {}
    b_values: dict[str, list[float]] = {}
    for run in runs:
        task_id = run["task_id"]
        if arm_a(run):
            a_values.setdefault(task_id, []).append(metric(run))
        if arm_b(run):
            b_values.setdefault(task_id, []).append(metric(run))
    diffs: list[float] = []
    for task_id in sorted(set(a_values) & set(b_values)):
        diffs.append(
            statistics.mean(b_values[task_id]) - statistics.mean(a_values[task_id])
        )
    return diffs


def _level_is(level: str) -> Callable[[Mapping[str, str]], bool]:
    return lambda run: run["level"] == level


def _mode_is(mode: str) -> Callable[[Mapping[str, str]], bool]:
    return lambda run: run["review_mode"] == mode


def _domain_level_is(domain: str, level: str) -> Callable[[Mapping[str, str]], bool]:
    return lambda run: run["domain"] == domain and run["level"] == level


def build_paired_rows(
    runs: Sequence[Mapping[str, str]], rsr_by_run: Mapping[str, float]
) -> list[PairedRow]:
    def rsr_metric(run: Mapping[str, str]) -> float:
        return rsr_by_run[run["run_id"]]

    def token_metric(run: Mapping[str, str]) -> float:
        tokens = float(run["tokens_total"])
        if tokens <= 0:
            raise ValueError(f"tokens_total must be positive: {run['run_id']}")
        return math.log(tokens)

    comparisons: list[
        tuple[
            str,
            Callable[[Mapping[str, str]], bool],
            Callable[[Mapping[str, str]], bool],
        ]
    ] = []
    for level in PRIMARY_LEVELS:
        comparisons.append((f"{level} vs G0", _level_is("G0"), _level_is(level)))
    comparisons.append(("M2 vs M1", _mode_is("M1"), _mode_is("M2")))
    for domain in sorted({run["domain"] for run in runs}):
        comparisons.append(
            (
                f"G5 vs G0 ({domain})",
                _domain_level_is(domain, "G0"),
                _domain_level_is(domain, "G5"),
            )
        )

    rows: list[PairedRow] = []
    for name, arm_a, arm_b in comparisons:
        rsr_diffs = paired_differences(runs, rsr_metric, arm_a, arm_b)
        token_diffs = paired_differences(runs, token_metric, arm_a, arm_b)
        if not rsr_diffs:
            continue
        rsr_stats = paired_stats(rsr_diffs)
        rows.append(
            PairedRow(
                comparison=name,
                metric="rsr_adj",
                n_tasks=len(rsr_diffs),
                mean_diff=rsr_stats.mean_diff,
                ci_low=rsr_stats.ci_low,
                ci_high=rsr_stats.ci_high,
                better=rsr_stats.better,
                worse=rsr_stats.worse,
                equal=rsr_stats.equal,
                p_value=rsr_stats.p_value,
            )
        )
        token_stats = paired_stats(token_diffs)
        rows.append(
            PairedRow(
                comparison=name,
                metric="tokens",
                n_tasks=len(token_diffs),
                mean_diff=math.exp(token_stats.mean_diff),
                ci_low=math.exp(token_stats.ci_low),
                ci_high=math.exp(token_stats.ci_high),
                better=token_stats.better,
                worse=token_stats.worse,
                equal=token_stats.equal,
                p_value=token_stats.p_value,
            )
        )
    return rows


# --------------------------------------------------------------------- output


def write_runs_adj(
    path: Path,
    runs: Sequence[Mapping[str, str]],
    rsr_adj_by_run: Mapping[str, float],
) -> None:
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=RUNS_ADJ_FIELDS)
        writer.writeheader()
        for run in runs:
            run_id = run["run_id"]
            writer.writerow(
                {
                    "run_id": run_id,
                    "task_id": run["task_id"],
                    "domain": run["domain"],
                    "level": run["level"],
                    "review_mode": run["review_mode"],
                    "rsr": run["rsr"],
                    "rsr_adj": f"{rsr_adj_by_run[run_id]:.6f}",
                    "tokens_total": run["tokens_total"],
                    "wall_time_s": run["wall_time_s"],
                }
            )


def write_paired_csv(path: Path, rows: Sequence[PairedRow]) -> None:
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=PAIRED_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "comparison": row.comparison,
                    "metric": row.metric,
                    "n_tasks": row.n_tasks,
                    "mean_diff": f"{row.mean_diff:.6f}",
                    "ci_low": f"{row.ci_low:.6f}",
                    "ci_high": f"{row.ci_high:.6f}",
                    "better": row.better,
                    "worse": row.worse,
                    "equal": row.equal,
                    "p_value": f"{row.p_value:.6f}",
                }
            )


def _format_effect(row: PairedRow) -> str:
    if row.metric == "tokens":
        return (
            f"\u00d7{row.mean_diff:.2f} "
            f"[\u00d7{row.ci_low:.2f}, \u00d7{row.ci_high:.2f}]"
        )
    return (
        f"{row.mean_diff:+.3f} "
        f"[{row.ci_low:+.3f}, {row.ci_high:+.3f}]"
    )


def write_paired_md(path: Path, rows: Sequence[PairedRow]) -> None:
    lines = [
        "# Paired comparisons",
        "",
        "Per-task differences (arm B minus arm A), 4000-resample bootstrap 95% CI "
        "(seed 1), exact two-sided sign test with ties dropped. "
        "Token effects are ratios: exp(log-token difference).",
        "",
        "| comparison | metric | mean diff [95% CI] | better/worse/equal | p |",
        "|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row.comparison} | {row.metric} | {_format_effect(row)} | "
            f"{row.better}/{row.worse}/{row.equal} | {row.p_value:.2f} |"
        )
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


# ------------------------------------------------------------------------ CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m analysis.paired",
        description="Compute corrected RSR and paired task-level comparisons.",
    )
    parser.add_argument("--results", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--tasks", required=True, type=Path)
    parser.add_argument(
        "--exclude-tests",
        action="append",
        default=[],
        metavar="TEST[,...]",
        help="hidden test names excluded from the corrected metric (repeatable)",
    )
    parser.add_argument(
        "--exclude-reqs",
        action="append",
        default=[],
        metavar="DOMAIN:REQ",
        help="requirement dropped from the denominator for one domain (repeatable)",
    )
    parser.add_argument("--out", required=True, type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    runs = read_runs(args.results)
    requirements_by_run = read_requirements(args.results)
    excluded_tests = parse_exclude_tests(args.exclude_tests)
    excluded_reqs = parse_exclude_reqs(args.exclude_reqs)
    test_reqs_by_task = load_task_requirements(
        args.tasks, sorted({run["task_id"] for run in runs})
    )

    rsr_adj_by_run: dict[str, float] = {}
    for run in runs:
        rsr_adj_by_run[run["run_id"]] = compute_corrected_rsr(
            run,
            requirements_by_run,
            test_reqs_by_task,
            args.archive,
            excluded_tests,
            excluded_reqs,
        )

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    write_runs_adj(out / "runs_adj.csv", runs, rsr_adj_by_run)
    rows = build_paired_rows(runs, rsr_adj_by_run)
    write_paired_csv(out / "paired.csv", rows)
    write_paired_md(out / "paired.md", rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
