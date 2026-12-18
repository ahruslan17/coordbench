"""E26: the context factor F/T in the design-v2 analysis.

Everything is synthetic: hand-written ``manifest.json``, ``pipeline.json``,
``grade.json`` and a small work tree for the collector, plus a requirement table
built directly from the CSV contract for the theory selection.  No model is
called.
"""

from __future__ import annotations

import csv
import json
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analysis import archive as archive_lib  # noqa: E402
from analysis import collect as collect_lib  # noqa: E402
from analysis import metrics  # noqa: E402
from analysis import theory  # noqa: E402

TASK = "d1_rental-L8-mid-T1-s1"
REQUIREMENTS = [f"R0{index}" for index in range(1, 9)]


# ------------------------------------------------------------------- fixtures


def write_json(path: Path, payload) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    return path


def marker_test(reqs: list[str] | None = None, inv: list[str] | None = None,
                status: str = "pass") -> dict:
    return {"status": status, "reqs": list(reqs or []), "inv": list(inv or []),
            "absent": [], "duration_s": 0.0}


def grade_doc(hidden: dict[str, dict]) -> dict:
    totals = {"tests": len(hidden), "pass": 0}
    for entry in hidden.values():
        totals[entry.get("status") or "error"] = totals.get(
            entry.get("status") or "error", 0) + 1
    visible = {"tests/test_examples.py::test_one": marker_test()}
    return {
        "integrity": {
            "visible_tests_changed": False,
            "facade_removed": False,
            "visible_tests": {"modified": [], "deleted": []},
            "facade_removed_files": [],
        },
        "suites": {
            "hidden": {"totals": totals, "tests": hidden},
            "visible": {"totals": {"tests": 1, "pass": 1}, "tests": visible},
        },
    }


def meta_doc(**overrides) -> dict:
    payload = {
        "task_id": TASK,
        "domain": "d1_rental",
        "type": 1,
        "seed": 1,
        "L": 8,
        "kappa": 0.15,
        "requirements": list(REQUIREMENTS),
        "invariants": ["G1"],
        "edges": [["R01", "R02"], ["R03", "R04"]],
    }
    payload.update(overrides)
    return payload


def manifest_doc(run_id: str, *, condition: str, level: str, review_mode: str,
                 mode: str = "pipeline", context: str | None = None) -> dict:
    payload = {
        "run_id": run_id,
        "task_id": TASK,
        "condition": condition,
        "rep": 1,
        "mode": mode,
        "level": level,
        "review_mode": review_mode,
        "plan_level": level,
        "plan_k": 2,
        "plan_s": 4,
        "plan_fallback": False,
        "plan_duplicate_of": None,
        "duration_s": 20.0,
        "timeouts": {"run": False},
    }
    if context is not None:
        payload["context"] = context
    return payload


def pipeline_doc(level: str, review_mode: str, *, context: str | None = None) -> dict:
    payload = {
        "level": level,
        "review_mode": review_mode,
        "steps": [
            {"kind": "subtask", "subtask_id": "T1", "requirements": REQUIREMENTS[:4],
             "applied": True, "approved": True},
            {"kind": "subtask", "subtask_id": "T2", "requirements": REQUIREMENTS[4:],
             "applied": True, "approved": True},
            {"kind": "integration", "applied": True, "empty_patch": False},
        ],
    }
    if context is not None:
        payload["context"] = context
    return payload


def make_archive(base: Path, run_id: str, *, manifest: dict, grade: dict,
                 pipeline: dict | None, files: dict[str, str] | None = None) -> Path:
    archive = base / "archive" / run_id
    archive.mkdir(parents=True)
    work = base / "work-src" / run_id / "work"
    work.mkdir(parents=True)
    for relative, content in (
        files if files is not None else {"pkg/__init__.py": "", "plan/subtasks.json": "[]"}
    ).items():
        path = work / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    with tarfile.open(archive / "work.tar.gz", "w:gz") as handle:
        handle.add(work, arcname="work")
    write_json(archive / "manifest.json", manifest)
    write_json(archive / "grade.json", grade)
    if pipeline is not None:
        write_json(archive / "pipeline.json", pipeline)
    write_json(base / "tasks" / TASK / "meta.json", meta_doc())
    (archive / "COMPLETE").write_text(f"run_id: {run_id}\n", encoding="utf-8")
    return archive


def compute(archive: Path) -> dict:
    with archive_lib.extracted_work(archive) as work:
        return metrics.compute_run(archive, work=work, meta=meta_doc())


def hidden_all_pass() -> dict[str, dict]:
    return {
        f"hidden/tests/test_r.py::test_r0{index}": marker_test([f"R0{index}"])
        for index in range(1, 9)
    }


# --------------------------------------------------------------- 1. parsing


def test_condition_parsing_accepts_optional_t_suffix():
    for condition in ("G3-M1", "G3-M1-T"):
        assert metrics.is_pipeline_condition(condition)
        assert metrics.condition_level_mode(condition) == ("G3", "M1")
    assert metrics.condition_level_mode("G5-M2-T") == ("G5", "M2")
    assert metrics.condition_context("G3-M1") == "F"
    assert metrics.condition_context("G3-M1-T") == "T"
    assert metrics.condition_context("G5-M2-T") == "T"
    assert metrics.condition_context("APLAN-FINE") == ""
    assert not metrics.is_pipeline_condition("G0-M1-X")

    assert theory._pipeline_parts("G3-M2-T") == ("G3", "M2")
    assert theory._condition_context("G3-M2-T") == "T"
    assert theory._condition_context("G3-M2") == "F"
    assert theory._condition_context("A-D@all") == ""


# --------------------------------------------------------------- 2. columns


def test_context_from_pipeline_manifest_and_suffix(tmp_path):
    # pipeline.json wins over the manifest and the condition suffix.
    from_pipeline = make_archive(
        tmp_path,
        f"{TASK}__G3-M1__r1",
        manifest=manifest_doc(f"{TASK}__G3-M1__r1", condition="G3-M1",
                              level="G3", review_mode="M1", context="F"),
        grade=grade_doc(hidden_all_pass()),
        pipeline=pipeline_doc("G3", "M1", context="T"),
    )
    result = compute(from_pipeline)
    assert result["run"]["context"] == "T"
    assert {row["context"] for row in result["requirements"]} == {"T"}

    # No pipeline.json context: the manifest value is used before the suffix.
    from_manifest = make_archive(
        tmp_path,
        f"{TASK}__G2-M1__r1",
        manifest=manifest_doc(f"{TASK}__G2-M1__r1", condition="G2-M1",
                              level="G2", review_mode="M1", context="T"),
        grade=grade_doc(hidden_all_pass()),
        pipeline=pipeline_doc("G2", "M1"),
    )
    result = compute(from_manifest)
    assert result["run"]["context"] == "T"
    assert {row["context"] for row in result["requirements"]} == {"T"}

    # Nothing recorded: the -T suffix means T, a plain pipeline condition F.
    from_suffix = make_archive(
        tmp_path,
        f"{TASK}__G3-M1-T__r1",
        manifest=manifest_doc(f"{TASK}__G3-M1-T__r1", condition="G3-M1-T",
                              level="G3", review_mode="M1"),
        grade=grade_doc(hidden_all_pass()),
        pipeline=pipeline_doc("G3", "M1"),
    )
    result = compute(from_suffix)
    assert result["run"]["context"] == "T"
    assert {row["context"] for row in result["requirements"]} == {"T"}

    plain = make_archive(
        tmp_path,
        f"{TASK}__G3-M2__r1",
        manifest=manifest_doc(f"{TASK}__G3-M2__r1", condition="G3-M2",
                              level="G3", review_mode="M2"),
        grade=grade_doc(hidden_all_pass()),
        pipeline=pipeline_doc("G3", "M2"),
    )
    assert compute(plain)["run"]["context"] == "F"


def test_context_is_empty_for_pair_mode_runs(tmp_path):
    archive = make_archive(
        tmp_path,
        f"{TASK}__A-D@all__r1",
        manifest=manifest_doc(f"{TASK}__A-D@all__r1", condition="A-D@all",
                              level="all", review_mode="", mode="mode-a"),
        grade=grade_doc(hidden_all_pass()),
        pipeline=None,
    )
    result = compute(archive)
    assert result["run"]["context"] == ""
    assert {row["context"] for row in result["requirements"]} == {""}


# ------------------------------------------------------- 3. collect / summary


def test_collect_writes_context_and_keeps_summary_rows_separate(tmp_path):
    for condition, level in (("G3-M1", "G3"), ("G3-M1-T", "G3")):
        run_id = f"{TASK}__{condition}__r1"
        make_archive(
            tmp_path,
            run_id,
            manifest=manifest_doc(run_id, condition=condition, level=level,
                                  review_mode="M1"),
            grade=grade_doc(hidden_all_pass()),
            pipeline=pipeline_doc(level, "M1"),
        )

    out = tmp_path / "out"
    collect_lib.collect(tmp_path, out, tasks_root=tmp_path / "tasks")

    with (out / "runs.csv").open(encoding="utf-8") as handle:
        run_rows = {row["condition"]: row for row in csv.DictReader(handle)}
    assert set(run_rows) == {"G3-M1", "G3-M1-T"}
    assert run_rows["G3-M1"]["context"] == "F"
    assert run_rows["G3-M1-T"]["context"] == "T"
    with (out / "requirements.csv").open(encoding="utf-8") as handle:
        requirement_rows = list(csv.DictReader(handle))
    assert {row["condition"]: row["context"] for row in requirement_rows} == {
        "G3-M1": "F", "G3-M1-T": "T"
    }

    summary = (out / "summary.md").read_text(encoding="utf-8")
    assert "| condition | context |" in summary
    assert "| G3-M1 | F |" in summary
    assert "| G3-M1-T | T |" in summary


# ------------------------------------------------------------- 4. theory rows


def _write_theory_csvs(base: Path, runs: list[dict]) -> tuple[Path, Path]:
    """Write minimal v2 runs.csv / requirements.csv plus a task meta tree."""
    results = base / "results"
    results.mkdir(parents=True)
    tasks_root = base / "tasks_out"
    run_fields = [
        "run_id", "task_id", "domain", "L", "kappa", "condition",
        "level", "review_mode", "integrity_ok", "rsr",
    ]
    requirement_fields = [
        "run_id", "task_id", "domain", "condition", "level", "review_mode",
        "context", "requirement", "pass", "subtask_size", "subtask_index",
        "cut_edges",
    ]
    with (results / "runs.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=run_fields, lineterminator="\n")
        writer.writeheader()
        for run in runs:
            writer.writerow({field: run[field] for field in run_fields})
    with (results / "requirements.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.DictWriter(
            handle, fieldnames=requirement_fields, lineterminator="\n"
        )
        writer.writeheader()
        for run in runs:
            for number in range(1, 5):
                writer.writerow(
                    {
                        "run_id": run["run_id"],
                        "task_id": run["task_id"],
                        "domain": run["domain"],
                        "condition": run["condition"],
                        "level": run["level"],
                        "review_mode": run["review_mode"],
                        "context": run["context"],
                        "requirement": f"R0{number}",
                        "pass": "true" if number % 2 else "false",
                        "subtask_size": run["subtask_size"],
                        "subtask_index": 0,
                        "cut_edges": 0,
                    }
                )
    write_json(tasks_root / TASK / "meta.json", meta_doc())
    return results, tasks_root


def _theory_run(condition: str, level: str, review_mode: str, context: str,
                subtask_size: int) -> dict:
    return {
        "run_id": f"{TASK}__{condition}__r1",
        "task_id": TASK,
        "domain": "d1_rental",
        "L": 8,
        "kappa": 0.15,
        "condition": condition,
        "level": level,
        "review_mode": review_mode,
        "context": context,
        "integrity_ok": "true",
        "rsr": 0.5,
        "subtask_size": subtask_size,
    }


def test_theory_context_selects_rows_and_references(tmp_path):
    results, tasks_root = _write_theory_csvs(
        tmp_path,
        [
            _theory_run("G0-M1", "G0", "M1", "F", 8),
            _theory_run("G1-M1", "G1", "M1", "F", 8),
            _theory_run("G2-M1", "G2", "M1", "F", 4),
            _theory_run("G2-M1-T", "G2", "M1", "T", 4),
            _theory_run("G3-M1-T", "G3", "M1", "T", 2),
        ],
    )

    ticket = theory.load_dataset(results, tasks_root, design="v2", context="T")
    assert {row.condition for row in ticket.rows} == {
        "G0-M1", "G1-M1", "G2-M1-T", "G3-M1-T"
    }
    contexts = {row.condition: row.context for row in ticket.rows}
    assert contexts["G0-M1"] == "F" and contexts["G1-M1"] == "F"
    assert contexts["G2-M1-T"] == "T" and contexts["G3-M1-T"] == "T"
    assert {run["condition"] for run in ticket.runs.values()} == {
        "G0-M1", "G1-M1", "G2-M1-T", "G3-M1-T"
    }

    full = theory.load_dataset(results, tasks_root, design="v2", context="F")
    assert {row.condition for row in full.rows} == {"G0-M1", "G1-M1", "G2-M1"}
    assert all(row.context == "F" for row in full.rows)
    assert {run["condition"] for run in full.runs.values()} == {
        "G0-M1", "G1-M1", "G2-M1"
    }


def test_context_f_option_equals_default_on_full_data(tmp_path):
    """With only F data the default run and ``context="F"`` are byte-identical."""
    plans_root = tmp_path / "plans"
    plan = [{"id": f"s{index}", "requirements": [index + 1]}
            for index in range(8)]
    plan_dir = plans_root / TASK / "s1"
    plan_dir.mkdir(parents=True)
    (plan_dir / "subtasks.json").write_text(json.dumps(plan), encoding="utf-8")
    plan_dir = plans_root / TASK / "all"
    plan_dir.mkdir(parents=True)
    (plan_dir / "subtasks.json").write_text(
        json.dumps([{"id": "all", "requirements": list(range(1, 9))}]),
        encoding="utf-8",
    )

    results, tasks_root = _write_theory_csvs(
        tmp_path,
        [
            _theory_run("G0-M1", "G0", "M1", "F", 8),
            _theory_run("G1-M1", "G1", "M1", "F", 8),
            _theory_run("G1-M2", "G1", "M2", "F", 8),
        ],
    )
    default_out = tmp_path / "out-default"
    explicit_out = tmp_path / "out-f"
    theory.run_analysis(results, tasks_root, plans_root, default_out,
                        fit_L=(8,), predict_L=8, B=4, design="v2")
    theory.run_analysis(results, tasks_root, plans_root, explicit_out,
                        fit_L=(8,), predict_L=8, B=4, design="v2",
                        context="F")

    for name in ("theory_params.json", "theory_predictions.csv",
                 "theory_summary.md"):
        assert (default_out / name).read_text(encoding="utf-8") == (
            explicit_out / name
        ).read_text(encoding="utf-8")

    payload = json.loads(
        (explicit_out / "theory_params.json").read_text(encoding="utf-8")
    )
    assert payload["context"] == "F"
    assert "Context: F." in (explicit_out / "theory_summary.md").read_text(
        encoding="utf-8"
    )
    prediction_fields = list(
        csv.DictReader(
            (explicit_out / "theory_predictions.csv").open(encoding="utf-8")
        )
    )
    if prediction_fields:
        assert "context" in prediction_fields[0]


def test_context_rejects_unknown_value(tmp_path):
    results, tasks_root = _write_theory_csvs(tmp_path, [])
    with pytest.raises(ValueError):
        theory.load_dataset(results, tasks_root, design="v2", context="X")
