#!/usr/bin/env python3
"""Build the E15 results tables from completed run archives.

    python -m analysis.collect --runs-root <coordbench-runs> --out results/

Writes ``runs.csv`` (one row per run), ``requirements.csv`` (one row per run and
behavioural requirement), ``clones.csv`` (pairwise Jaccard similarity) and
``summary.md`` (counts, Wilson intervals, median tokens, top clone pairs).
Everything is sorted and formatted deterministically. Archives are read only;
the collector never writes into one.
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Iterable

from . import arch as arch_lib
from . import archive as archive_lib
from . import clones as clones_lib
from . import metrics as metrics_lib
from . import tokens as tokens_lib

TOKEN_FIELDS = ("input", "output", "cache_read", "cache_write", "reasoning")
ROLES = ("lead", "planner", "executor", "developer", "reviewer")

RUN_FIELDS = [
    "run_id",
    "task_id",
    "domain",
    "L",
    "kappa",
    "type",
    "seed",
    "condition",
    "rep",
    "level",
    "review_mode",
    "context",
    "plan_level",
    "plan_k",
    "plan_s",
    "plan_fallback",
    "plan_duplicate_of",
    "integrity_ok",
    "integrity_reasons",
    "resolved",
    "rsr",
    "inv_share",
    "visible_pass",
    "hidden_pass",
    "gap",
    "claimed_done",
    "false_success",
    "n_steps",
    "n_applied",
    "n_apply_failed",
    "n_empty_patch",
    "integration_changed",
    "review_rounds_mean",
    "approved_first_round_share",
    "never_approved_share",
    "review_parse_errors",
    "defects_total",
    "false_approval_share",
    "all_subtasks_approved",
    "timeout",
    "executor_tasks",
    "verdicts",
    "applies",
    "wall_time_s",
    "lead_wrote_code",
    "attach_violation",
    "flags",
    "n_requirements",
    "n_invariants",
    "plan_present",
    "applied_subtasks",
    "planner_shared",
    "planner_attempts",
    "msg_mapped_exact",
    "msg_mapped_fuzzy",
    "msg_unmapped",
    "tokens_total",
]
RUN_FIELDS.extend(f"arch_{name}" for name in arch_lib.METRIC_FIELDS)
for role in ROLES:
    RUN_FIELDS.extend(f"tokens_{role}_{name}" for name in TOKEN_FIELDS)
    RUN_FIELDS.append(f"tokens_{role}_calls")

REQUIREMENT_FIELDS = [
    "run_id",
    "task_id",
    "domain",
    "condition",
    "rep",
    "level",
    "review_mode",
    "context",
    "requirement",
    "pass",
    "approved",
    "tests",
    "visible_tests",
    "hidden_tests",
    "failed_tests",
    "crosses_boundary",
    "touched_subtasks",
    "cut_edges",
    "degree",
    "subtask_index",
    "subtask_size",
    "n_subtasks",
]

CLONE_FIELDS = ["run_a", "run_b", "task_a", "task_b", "domain", "kind", "jaccard"]


# ------------------------------------------------------------------- formatting


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, (set, tuple, list)):
        return ";".join(str(item) for item in value)
    return value


def _write_csv(path: Path, fields: list[str], rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as sink:
        writer = csv.DictWriter(sink, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: _cell(row.get(field)) for field in fields})


# --------------------------------------------------------------------- Wilson


def wilson(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """95 % Wilson score interval for a binomial proportion."""
    if total <= 0:
        return (0.0, 0.0)
    proportion = successes / total
    denominator = 1.0 + z * z / total
    centre = (proportion + z * z / (2.0 * total)) / denominator
    margin = (
        z
        * math.sqrt(
            proportion * (1.0 - proportion) / total + z * z / (4.0 * total * total)
        )
        / denominator
    )
    return (max(0.0, centre - margin), min(1.0, centre + margin))


# ---------------------------------------------------------------------- tokens


def _total_tokens(run: dict[str, Any]) -> int:
    total = 0
    for role in ROLES:
        values = (run.get("tokens") or {}).get(role) or {}
        total += sum(int(values.get(name) or 0) for name in TOKEN_FIELDS)
    return total


def _flatten_run(run: dict[str, Any]) -> dict[str, Any]:
    row = dict(run)
    row["tokens_total"] = _total_tokens(run)
    for role in ROLES:
        values = (run.get("tokens") or {}).get(role) or {}
        for name in TOKEN_FIELDS:
            row[f"tokens_{role}_{name}"] = int(values.get(name) or 0)
        row[f"tokens_{role}_calls"] = int(values.get("calls") or 0)
    return row


# ------------------------------------------------------------------- discovery


def _planners_for(
    task_id: str, condition: str, by_task: dict[str, list[dict[str, Any]]]
) -> list[Path]:
    """Every APLAN archive attempt whose cost a mode-A run shares."""
    candidates = [
        item
        for item in by_task.get(task_id, [])
        if archive_lib.condition_is_planner(str(item["manifest"].get("condition") or ""))
    ]
    if not candidates:
        return []
    value = str(condition or "").upper()
    preferred = (
        "APLAN-FINE"
        if "@" in value or metrics_lib.is_pipeline_condition(value)
        else "APLAN"
    )
    exact = [
        item
        for item in candidates
        if str(item["manifest"].get("condition") or "").upper() == preferred
    ]
    chosen = exact or candidates
    return sorted((item["archive"] for item in chosen), key=lambda path: path.name)


def _tasks_root(runs_root: Path, explicit: Path | None) -> Path | None:
    if explicit is not None:
        return Path(explicit)
    for candidate in (Path(runs_root) / "tasks_out", Path(runs_root).parent / "tasks_out"):
        if candidate.is_dir():
            return candidate
    return None


def collect(runs_root: Path, out_dir: Path, *, tasks_root: Path | None = None) -> dict[str, Any]:
    runs_root = Path(runs_root)
    out_dir = Path(out_dir)
    tasks_root = _tasks_root(runs_root, tasks_root)

    archives = archive_lib.archive_dirs(runs_root)
    indexed: list[dict[str, Any]] = [
        {
            "archive": archive,
            "manifest": archive_lib.load_manifest(archive),
        }
        for archive in archives
    ]
    by_task: dict[str, list[dict[str, Any]]] = {}
    for item in indexed:
        task_id = str(item["manifest"].get("task_id") or "")
        by_task.setdefault(task_id, []).append(item)

    token_cache: dict[Path, dict[str, Any]] = {}

    def token_document(archive: Path, planners: list[Path]) -> dict[str, Any]:
        if not planners and archive in token_cache:
            return token_cache[archive]
        document = tokens_lib.collect_tokens(archive, planner_archives=planners)
        if not planners:
            token_cache[archive] = document
        return document

    runs: list[dict[str, Any]] = []
    requirement_rows: list[dict[str, Any]] = []
    clone_records: list[dict[str, Any]] = []

    for archive in archives:
        manifest = archive_lib.load_manifest(archive)
        task_id = str(manifest.get("task_id") or "")
        condition = str(manifest.get("condition") or "")
        meta = archive_lib.find_meta(archive, task_id, tasks_root)
        planners = _planners_for(task_id, condition, by_task)
        tokens = token_document(archive, planners)
        if str(manifest.get("mode") or "").strip().lower() == "pipeline":
            tokens = metrics_lib.pipeline_tokens_document(
                tokens, metrics_lib.load_pipeline(archive), planners
            )

        fingerprints: set[bytes] = set()
        arch_values = {field: None for field in arch_lib.METRIC_FIELDS}
        try:
            with archive_lib.extracted_work(archive) as extracted:
                fingerprints = clones_lib.fingerprint_work(extracted)
                arch_values = arch_lib.compute_arch(
                    extracted,
                    archive=archive,
                    condition=condition,
                    meta=meta,
                )
                result = metrics_lib.compute_run(
                    archive, work=extracted, meta=meta, tokens=tokens, tasks_root=tasks_root
                )
        except archive_lib.ArchiveError:
            result = metrics_lib.compute_run(
                archive, work=None, meta=meta, tokens=tokens, tasks_root=tasks_root
            )
        run = result["run"]
        run.update({f"arch_{field}": arch_values[field] for field in arch_lib.METRIC_FIELDS})
        runs.append(run)
        requirement_rows.extend(result["requirements"])
        clone_records.append(
            {
                "run_id": run["run_id"],
                "task_id": run["task_id"],
                "domain": run["domain"],
                "condition": run["condition"],
                "rep": run["rep"],
                "fingerprints": fingerprints,
            }
        )

    runs.sort(key=lambda row: row["run_id"])
    requirement_rows.sort(
        key=lambda row: (
            row["run_id"],
            metrics_lib.normalise_requirement(row["requirement"]) or 0,
        )
    )
    clone_pairs = clones_lib.compare_runs(clone_records)
    clone_pairs.sort(key=lambda row: (row["run_a"], row["run_b"]))

    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(out_dir / "runs.csv", RUN_FIELDS, (_flatten_run(run) for run in runs))
    _write_csv(out_dir / "requirements.csv", REQUIREMENT_FIELDS, requirement_rows)
    _write_csv(out_dir / "clones.csv", CLONE_FIELDS, clone_pairs)
    (out_dir / "summary.md").write_text(
        _summary(runs, clone_pairs), encoding="utf-8"
    )
    return {
        "runs": len(runs),
        "requirements": len(requirement_rows),
        "clones": len(clone_pairs),
        "out": str(out_dir),
    }


# --------------------------------------------------------------------- summary


def _summary(runs: list[dict[str, Any]], clone_pairs: list[dict[str, Any]]) -> str:
    conditions: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        conditions.setdefault(str(run.get("condition") or ""), []).append(run)

    lines = [
        "# Evaluation summary",
        "",
        "| condition | context | runs | resolved | resolved rate | Wilson 95 % CI | median tokens |",
        "|---|---|---:|---:|---:|---|---:|",
    ]
    for condition in sorted(conditions):
        group = conditions[condition]
        contexts = sorted({str(run.get("context") or "") for run in group})
        context_label = ";".join(contexts)
        resolved = sum(1 for run in group if run["resolved"])
        low, high = wilson(resolved, len(group))
        tokens = [_total_tokens(run) for run in group]
        median = statistics.median(tokens) if tokens else ""
        lines.append(
            f"| {condition} | {context_label} | {len(group)} | {resolved} | "
            f"{resolved / len(group):.3f} | {low:.3f}–{high:.3f} | {median} |"
        )

    lines.extend(["", "## Top clone pairs", "", "| run A | run B | kind | Jaccard |", "|---|---|---|---:|"])
    top = clones_lib.top_pairs(clone_pairs, 20)
    if top:
        for pair in top:
            lines.append(
                f"| {pair['run_a']} | {pair['run_b']} | {pair['kind']} | "
                f"{pair['jaccard']:.3f} |"
            )
    else:
        lines.append("| — | — | — | — |")
    lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------------- CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m analysis.collect",
        description="Build runs.csv, requirements.csv, clones.csv and summary.md (E15 §4).",
    )
    parser.add_argument("--runs-root", required=True, help="directory holding archive/")
    parser.add_argument("--out", required=True, help="output directory, e.g. results/")
    parser.add_argument(
        "--tasks-root",
        default=None,
        help="tasks_out/ holding <task_id>/meta.json (optional; discovered when possible)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    result = collect(
        Path(args.runs_root), Path(args.out), tasks_root=Path(args.tasks_root) if args.tasks_root else None
    )
    print(
        f"collect: {result['runs']} runs, {result['requirements']} requirement rows, "
        f"{result['clones']} clone pairs → {result['out']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
