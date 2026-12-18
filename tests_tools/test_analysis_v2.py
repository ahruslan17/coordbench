"""E23: analysis of design-v2 pipeline runs (Gx / M1|M2).

Everything is synthetic: hand-written ``manifest.json``, ``pipeline.json``,
``grade.json`` and a small work tree for the collector, and a requirement table
generated from known model parameters for the theory.  No model is called.
"""

from __future__ import annotations

import csv
import json
import math
import random
import statistics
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


def suite(tests: dict[str, dict]) -> dict:
    totals = {"tests": len(tests), "pass": 0, "fail": 0, "error": 0, "skip": 0}
    for entry in tests.values():
        totals[entry.get("status") or "error"] = totals.get(
            entry.get("status") or "error", 0
        ) + 1
    return {"totals": totals, "tests": tests}


def marker_test(reqs: list[str] | None = None, inv: list[str] | None = None,
                status: str = "pass") -> dict:
    return {
        "status": status,
        "reqs": list(reqs or []),
        "inv": list(inv or []),
        "absent": [],
        "duration_s": 0.0,
    }


def grade_doc(hidden: dict[str, dict], visible: dict[str, dict] | None = None) -> dict:
    return {
        "integrity": {
            "visible_tests_changed": False,
            "facade_removed": False,
            "visible_tests": {"modified": [], "deleted": []},
            "facade_removed_files": [],
        },
        "suites": {
            "hidden": suite(hidden),
            "visible": suite(visible or {"tests/test_examples.py::test_one": marker_test()}),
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
        "edges": [["R01", "R02"], ["R03", "R04"], ["R05", "R06"], ["R07", "R08"]],
    }
    payload.update(overrides)
    return payload


def manifest_doc(
    run_id: str,
    *,
    condition: str,
    level: str,
    review_mode: str,
    plan_s: int | None,
    plan_k: int | None,
    plan_duplicate_of: str | None = None,
) -> dict:
    return {
        "run_id": run_id,
        "task_id": TASK,
        "condition": condition,
        "rep": 1,
        "mode": "pipeline",
        "level": level,
        "review_mode": review_mode,
        "plan_level": level,
        "plan_k": plan_k,
        "plan_s": plan_s,
        "plan_fallback": False,
        "plan_duplicate_of": plan_duplicate_of,
        "duration_s": 20.0,
        "timeouts": {"run": False},
    }


def step(index: int, kind: str, **overrides) -> dict:
    payload = {
        "index": index,
        "kind": kind,
        "subtask_id": None,
        "requirements": [],
        "thread_id": f"th_{index}",
        "message_id": f"m_{index}",
        "reply_id": f"r_{index}",
        "reply_kind": "result",
        "applied": True,
        "apply_error": None,
        "empty_patch": False,
        "files_changed": [],
        "duration_s": 1.0,
        "executor_timeout": False,
        "tokens": {},
    }
    payload.update(overrides)
    return payload


def make_archive(
    base: Path,
    run_id: str,
    *,
    manifest: dict,
    grade: dict,
    pipeline: dict,
    files: dict[str, str] | None = None,
    meta: dict | None = None,
) -> Path:
    archive = base / "archive" / run_id
    archive.mkdir(parents=True)
    work = base / "work-src" / run_id / "work"
    work.mkdir(parents=True)
    for relative, content in (
        files
        if files is not None
        else {"pkg/__init__.py": "", "plan/subtasks.json": "[]"}
    ).items():
        path = work / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    with tarfile.open(archive / "work.tar.gz", "w:gz") as handle:
        handle.add(work, arcname="work")
    write_json(archive / "manifest.json", manifest)
    write_json(archive / "grade.json", grade)
    write_json(archive / "pipeline.json", pipeline)
    write_json(base / "tasks" / manifest["task_id"] / "meta.json", meta or meta_doc())
    (archive / "COMPLETE").write_text(f"run_id: {run_id}\n", encoding="utf-8")
    return archive


def compute(archive: Path) -> dict:
    meta = json.loads(
        (archive.parent.parent / "tasks" / TASK / "meta.json").read_text(encoding="utf-8")
    )
    with archive_lib.extracted_work(archive) as work:
        return metrics.compute_run(archive, work=work, meta=meta)


def hidden_for_g3() -> dict[str, dict]:
    return {
        "hidden/tests/test_r.py::test_r01": marker_test(["R01"]),
        "hidden/tests/test_r.py::test_r02": marker_test(["R02"]),
        "hidden/tests/test_r.py::test_r03": marker_test(["R03"], status="fail"),
        "hidden/tests/test_r.py::test_r04": marker_test(["R04"]),
        "hidden/tests/test_r.py::test_r05": marker_test(["R05"], status="fail"),
        "hidden/tests/test_r.py::test_r06": marker_test(["R06"], status="fail"),
        "hidden/tests/test_r.py::test_r07": marker_test(["R07"], status="fail"),
        "hidden/tests/test_r.py::test_r08": marker_test(["R08"], status="fail"),
        "hidden/tests/test_g.py::test_g1": marker_test(inv=["G1"]),
    }


def g3_pipeline(review_mode: str = "M2") -> dict:
    steps = [
        step(0, "subtask", subtask_id="T1", requirements=REQUIREMENTS[:4],
             applied=True, approved=True,
             tokens={"input": 100, "output": 10}),
        step(1, "subtask", subtask_id="T2", requirements=REQUIREMENTS[4:],
             applied=True, approved=False,
             tokens={"input": 200, "output": 20}),
        step(2, "integration", applied=True, empty_patch=False,
             tokens={"input": 50, "output": 5}),
    ]
    if review_mode == "M2":
        steps.extend(
            [
                step(3, "review", subtask_id="T1", round=1, verdict="approve",
                     defects=[], tokens={"input": 10, "output": 1}),
                step(4, "review", subtask_id="T2", round=1, verdict="changes",
                     defects=[{"requirement": "R05", "file": "pkg/a.py", "problem": "x"},
                              {"requirement": "R06", "file": "pkg/a.py", "problem": "y"},
                              {"requirement": "R07", "file": "pkg/a.py", "problem": "z"}],
                     tokens={"input": 20, "output": 2}),
                step(5, "review", subtask_id="T2", round=2, verdict="parse_error",
                     defects=[], tokens={"input": 30, "output": 3}),
            ]
        )
    return {
        "level": "G3",
        "review_mode": review_mode,
        "plan_sha256": "deadbeef",
        "steps": steps,
    }


# ------------------------------------------------------------------- metrics


def test_pipeline_run_columns_counts_and_requirement_mapping(tmp_path):
    archive = make_archive(
        tmp_path,
        f"{TASK}__G3-M2__r1",
        manifest=manifest_doc(
            f"{TASK}__G3-M2__r1", condition="G3-M2", level="G3",
            review_mode="M2", plan_s=4, plan_k=2,
        ),
        grade=grade_doc(hidden_for_g3()),
        pipeline=g3_pipeline("M2"),
    )
    result = compute(archive)
    run = result["run"]

    assert run["level"] == "G3"
    assert run["review_mode"] == "M2"
    assert run["plan_duplicate_of"] is None
    assert run["n_steps"] == 3
    assert run["n_applied"] == 3
    assert run["n_apply_failed"] == 0
    assert run["n_empty_patch"] == 0
    assert run["integration_changed"] is True
    assert run["review_rounds_mean"] == pytest.approx(1.5)
    assert run["approved_first_round_share"] == pytest.approx(0.5)
    assert run["never_approved_share"] == pytest.approx(0.5)
    assert run["review_parse_errors"] == 1
    assert run["defects_total"] == 3
    assert run["all_subtasks_approved"] is False

    # R03 belongs to the approved subtask T1 but fails its hidden test.
    assert run["false_approval_share"] == pytest.approx(0.25)
    assert run["resolved"] is False
    assert run["false_success"] is False

    rows = {row["requirement"]: row for row in result["requirements"]}
    for name in REQUIREMENTS[:4]:
        assert rows[name]["approved"] is True, name
        assert rows[name]["subtask_index"] == 0
        assert rows[name]["subtask_size"] == 4
        assert rows[name]["n_subtasks"] == 2
        assert rows[name]["review_mode"] == "M2"
        assert rows[name]["level"] == "G3"
    for name in REQUIREMENTS[4:]:
        assert rows[name]["approved"] is False, name
        assert rows[name]["subtask_index"] == 1
        assert rows[name]["subtask_size"] == 4
        assert rows[name]["n_subtasks"] == 2

    # Edges are inside the two groups, so no boundary is cut.
    assert rows["R01"]["cut_edges"] == 0
    assert rows["R01"]["crosses_boundary"] is False
    assert rows["R01"]["degree"] == 1
    assert rows["R01"]["touched_subtasks"] == "T1"
    assert rows["R05"]["touched_subtasks"] == "T2"

    # Developer tokens come from subtask + integration steps, reviewer from
    # the review entries.
    assert run["tokens"]["developer"]["input"] == 350
    assert run["tokens"]["developer"]["calls"] == 3
    assert run["tokens"]["reviewer"]["input"] == 60
    assert run["tokens"]["reviewer"]["calls"] == 3
    assert run["tokens"]["executor"]["input"] == 0


def test_false_success_when_all_subtasks_approved_but_unresolved(tmp_path):
    hidden = {f"hidden/tests/test_r.py::test_r0{index}": marker_test(
        [f"R0{index}"], status="fail" if index == 3 else "pass"
    ) for index in range(1, 9)}
    hidden["hidden/tests/test_g.py::test_g1"] = marker_test(inv=["G1"])
    pipeline = g3_pipeline("M2")
    for entry in pipeline["steps"]:
        if entry["kind"] == "subtask":
            entry["approved"] = True
    archive = make_archive(
        tmp_path,
        f"{TASK}__G3-M2__all-approved",
        manifest=manifest_doc(
            f"{TASK}__G3-M2__all-approved", condition="G3-M2", level="G3",
            review_mode="M2", plan_s=4, plan_k=2,
        ),
        grade=grade_doc(hidden),
        pipeline=pipeline,
    )
    run = compute(archive)["run"]
    assert run["all_subtasks_approved"] is True
    assert run["resolved"] is False
    assert run["false_success"] is True
    assert run["false_approval_share"] == pytest.approx(0.125)


def test_g0_is_solo_like_and_g1_is_one_subtask(tmp_path):
    g0 = make_archive(
        tmp_path,
        f"{TASK}__G0-M1__r1",
        manifest=manifest_doc(
            f"{TASK}__G0-M1__r1", condition="G0-M1", level="G0",
            review_mode="M1", plan_s=None, plan_k=None,
        ),
        grade=grade_doc(hidden_for_g3()),
        pipeline={
            "level": "G0",
            "review_mode": "M1",
            "steps": [
                step(0, "subtask", subtask_id="solo", requirements=REQUIREMENTS),
                step(1, "integration"),
            ],
        },
        files={"pkg/__init__.py": ""},
    )
    result = compute(g0)
    run = result["run"]
    assert run["level"] == "G0"
    assert run["review_mode"] == "M1"
    for row in result["requirements"]:
        assert row["subtask_size"] == ""
        assert row["subtask_index"] == ""
        assert row["n_subtasks"] == ""
        assert row["approved"] == ""

    g1 = make_archive(
        tmp_path,
        f"{TASK}__G1-M1__r1",
        manifest=manifest_doc(
            f"{TASK}__G1-M1__r1", condition="G1-M1", level="G1",
            review_mode="M1", plan_s=None, plan_k=1,
        ),
        grade=grade_doc(hidden_for_g3()),
        pipeline={
            "level": "G1",
            "review_mode": "M1",
            "steps": [
                step(0, "subtask", subtask_id="T1", requirements=REQUIREMENTS),
                step(1, "integration", empty_patch=True, applied=True),
            ],
        },
    )
    result = compute(g1)
    run = result["run"]
    assert run["integration_changed"] is False
    for row in result["requirements"]:
        assert row["subtask_size"] == 8
        assert row["subtask_index"] == 0
        assert row["n_subtasks"] == 1
        assert row["cut_edges"] == 0


def test_collect_writes_v2_columns_and_amortised_planner(tmp_path):
    planner = make_archive(
        tmp_path,
        f"{TASK}__APLAN-FINE__r1",
        manifest={
            "run_id": f"{TASK}__APLAN-FINE__r1",
            "task_id": TASK,
            "condition": "APLAN-FINE",
            "rep": 1,
            "duration_s": 5.0,
            "timeouts": {"run": False},
        },
        grade=grade_doc({}),
        pipeline={},
        files={"pkg/__init__.py": ""},
    )
    (planner / "logs" / "opus").mkdir(parents=True)
    event = {
        "type": "assistant",
        "message": {
            "role": "assistant",
            "usage": {"input_tokens": 400, "output_tokens": 40},
        },
    }
    (planner / "logs" / "opus" / "stream.jsonl").write_text(
        json.dumps(event) + "\n", encoding="utf-8"
    )

    make_archive(
        tmp_path,
        f"{TASK}__G3-M2__r1",
        manifest=manifest_doc(
            f"{TASK}__G3-M2__r1", condition="G3-M2", level="G3",
            review_mode="M2", plan_s=4, plan_k=2,
        ),
        grade=grade_doc(hidden_for_g3()),
        pipeline=g3_pipeline("M2"),
    )
    out = tmp_path / "out"
    collect_lib.collect(tmp_path, out, tasks_root=tmp_path / "tasks")

    with (out / "runs.csv").open(encoding="utf-8") as handle:
        rows = {row["run_id"]: row for row in csv.DictReader(handle)}
    row = rows[f"{TASK}__G3-M2__r1"]
    assert row["level"] == "G3"
    assert row["review_mode"] == "M2"
    assert row["n_steps"] == "3"
    assert row["n_applied"] == "3"
    assert row["defects_total"] == "3"
    assert row["tokens_developer_input"] == "350"
    assert row["tokens_reviewer_input"] == "60"
    assert row["tokens_planner_input"] == "400"
    assert row["planner_attempts"] == "1"

    with (out / "requirements.csv").open(encoding="utf-8") as handle:
        requirement_rows = [
            item
            for item in csv.DictReader(handle)
            if item["run_id"] == f"{TASK}__G3-M2__r1"
        ]
    assert {item["level"] for item in requirement_rows} == {"G3"}
    assert {item["review_mode"] for item in requirement_rows} == {"M2"}
    assert {item["approved"] for item in requirement_rows} == {"true", "false"}


# --------------------------------------------------------------- theory v2

V2_TRUTH = {
    "a": 0.05,
    "lambda_k": 0.02,
    "h0_M1": 0.3,
    "h1_M1": 0.15,
    "h0_M2": 0.1,
    "h1_M2": 0.05,
    "delta_plan": -0.02,
    "delta_M2": -0.02,
}
DOMAINS = ("d1_rental", "d2_interpreter", "d3_etl")
KAPPAS = (0.05, 0.15, 0.25)
LEVELS_V2 = (("G1", None), ("G2", 8), ("G3", 4), ("G4", 2), ("G5", 1))
MODES = ("M1", "M2")


def synthetic_edges(L: int, kappa: float, rng: random.Random) -> list[tuple[int, int]]:
    total = round(kappa * L * (L - 1) / 2)
    pairs = [(left, right) for left in range(1, L + 1) for right in range(left + 1, L + 1)]
    return sorted(rng.sample(pairs, total))


def cut_degrees(edges: list[tuple[int, int]], L: int, s: int) -> list[int]:
    degree = [0] * L
    for left, right in edges:
        if (left - 1) // s != (right - 1) // s:
            degree[left - 1] += 1
            degree[right - 1] += 1
    return degree


def synthetic_v2_data(
    *,
    seed: int = 20261208,
    seeds_per_cell: int = 40,
    lengths: tuple[int, ...] = (16, 24),
    domains: tuple[str, ...] = DOMAINS,
    kappas: tuple[float, ...] = KAPPAS,
):
    """Requirement rows, per-task metadata and observed group RSR."""
    rng = random.Random(seed)
    rows: list[theory.Row] = []
    observed: dict[tuple[str, str, str], list[bool]] = {}
    meta: dict[str, dict] = {}

    def draw(eta: float) -> bool:
        return rng.random() < math.exp(-max(eta, theory.ETA_FLOOR))

    for domain in domains:
        for L in lengths:
            for kappa_index, kappa in enumerate(kappas):
                for cell_seed in range(seeds_per_cell):
                    task = f"{domain}-L{L}-k{kappa_index}-s{cell_seed}"
                    edges = synthetic_edges(L, kappa, rng)
                    meta[task] = {
                        "task_id": task,
                        "domain": domain,
                        "L": L,
                        "kappa": kappa,
                        "requirements": list(range(1, L + 1)),
                        "edges": [[left, right] for left, right in edges],
                    }
                    # G0 is solo-like in both modes (no family, no plan term).
                    for mode in MODES:
                        condition = f"G0-{mode}"
                        for requirement in range(1, L + 1):
                            eta = (
                                V2_TRUTH["a"]
                                + V2_TRUTH["lambda_k"] * (L + 1) / 2.0
                            )
                            passed = draw(eta)
                            rows.append(
                                theory.Row(
                                    run_id=f"{task}|{condition}|G0",
                                    task_id=task,
                                    domain=domain,
                                    condition=condition,
                                    family=None,
                                    level="G0",
                                    L=L,
                                    kappa=kappa,
                                    passed=passed,
                                    u=(L + 1) / 2.0,
                                    b=0.0,
                                    e=0.0,
                                )
                            )
                            observed.setdefault((task, condition, "G0"), []).append(passed)
                    for level, size in LEVELS_V2:
                        s = L if size is None else size
                        degree = cut_degrees(edges, L, s)
                        for mode in MODES:
                            condition = f"{level}-{mode}"
                            for index in range(L):
                                subtask_index = index // s
                                b = 1.0 / s if subtask_index > 0 else 0.0
                                e = degree[index] / 2.0
                                eta = (
                                    V2_TRUTH["a"]
                                    + V2_TRUTH["lambda_k"] * (s + 1) / 2.0
                                    + V2_TRUTH[f"h0_{mode}"] * b
                                    + V2_TRUTH[f"h1_{mode}"] * e
                                    + V2_TRUTH["delta_plan"]
                                    + (V2_TRUTH["delta_M2"] if mode == "M2" else 0.0)
                                )
                                passed = draw(eta)
                                rows.append(
                                    theory.Row(
                                        run_id=f"{task}|{condition}|{level}",
                                        task_id=task,
                                        domain=domain,
                                        condition=condition,
                                        family=mode,
                                        level=level,
                                        L=L,
                                        kappa=kappa,
                                        passed=passed,
                                        u=(s + 1) / 2.0,
                                        b=b,
                                        e=e,
                                    )
                                )
                                observed.setdefault(
                                    (task, condition, level), []
                                ).append(passed)
    return rows, meta, observed


@pytest.fixture(scope="module")
def synthetic_v2():
    return synthetic_v2_data(seeds_per_cell=40)


def build_dataset(rows, meta, observed) -> theory.Dataset:
    tasks: dict[str, theory.Task] = {}
    for row in rows:
        task = tasks.get(row.task_id)
        if task is None:
            info = meta[row.task_id]
            task = theory.Task(
                task_id=row.task_id,
                domain=row.domain,
                L=row.L,
                kappa=row.kappa,
                edges=theory._normalise_edges(info.get("edges")),
            )
            tasks[row.task_id] = task
        task.rows.append(row)
    runs: dict[str, dict] = {}
    for (task_id, condition, level), passes in observed.items():
        parts = theory._pipeline_parts(condition)
        assert parts is not None
        runs[f"{task_id}|{condition}|{level}"] = {
            "run_id": f"{task_id}|{condition}|{level}",
            "task_id": task_id,
            "condition": condition,
            "integrity_ok": "true",
            "rsr": sum(passes) / len(passes),
            "L": meta[task_id]["L"],
            "kappa": meta[task_id]["kappa"],
            "domain": meta[task_id]["domain"],
            "family": None if parts[0] == "G0" else parts[1],
            "level": parts[0],
        }
    return theory.Dataset(
        rows=rows,
        tasks=tasks,
        runs=runs,
        domains=sorted({row.domain for row in rows}),
    )


def test_v2_parameter_recovery_within_twenty_percent(synthetic_v2):
    rows, _meta, _observed = synthetic_v2
    domains = sorted({row.domain for row in rows})
    fit = theory.fit_model(rows, domains=domains, design="v2")
    params = fit.parameters()
    assert fit.iterations < 200, fit.iterations
    assert fit.gradient_norm < 1e-2, fit.gradient_norm
    for domain in DOMAINS:
        assert abs(params[f"a_{domain}"] - V2_TRUTH["a"]) <= 0.2 * V2_TRUTH["a"] + 1e-4
    for name in ("lambda_k", "h0_M1", "h0_M2", "h1_M1", "h1_M2"):
        assert abs(params[name] - V2_TRUTH[name]) <= 0.2 * abs(V2_TRUTH[name]), (
            name,
            params[name],
        )
    for name in ("delta_plan", "delta_M2"):
        assert abs(params[name] - V2_TRUTH[name]) <= 0.2 * abs(V2_TRUTH[name]), (
            name,
            params[name],
        )


def test_v2_s_star_is_smaller_in_m2_when_theta_below_one(synthetic_v2):
    rows, _meta, _observed = synthetic_v2
    params = theory.fit_model(rows, design="v2").parameters()
    theta = theory.theta_values(params, theory.FAMILIES_V2)
    assert theta["theta0"] < 1.0
    assert theta["theta1"] < 1.0
    quantities = theory.derived_quantities(
        params,
        {"G3": 0.7, "G4": 0.8, "G5": 0.9},
        0.15,
        families=theory.FAMILIES_V2,
    )
    for level in ("G3", "G4", "G5"):
        assert quantities["s_star"][level]["M2"] < quantities["s_star"][level]["M1"]
        assert quantities["kappa_c"][level]["M2"] > quantities["kappa_c"][level]["M1"]


def test_v2_bootstrap_is_deterministic(synthetic_v2):
    rows, meta, observed = synthetic_v2
    dataset = build_dataset(rows, meta, observed)
    gamma = theory.GammaTable(
        by_task={
            task_id: {"G4": 0.8, "G5": 0.9} for task_id in sorted(dataset.tasks)
        },
        mean_by_level={"G4": 0.8, "G5": 0.9},
    )
    first = theory.bootstrap(
        dataset, rows=rows, gamma=gamma, design="v2", B=8, seed=42
    )
    second = theory.bootstrap(
        dataset, rows=rows, gamma=gamma, design="v2", B=8, seed=42
    )
    assert first.parameters == second.parameters
    assert first.theta0 == second.theta0
    assert first.theta1 == second.theta1
    assert first.s_star == second.s_star
    assert first.kappa_c == second.kappa_c
    assert first.s_star["G4"]["M2"]


def test_v2_t8_interaction_sign_and_determinism(synthetic_v2):
    rows, meta, observed = synthetic_v2
    dataset = build_dataset(rows, meta, observed)
    first = theory.t8_interaction(dataset, B=60, seed=7)
    second = theory.t8_interaction(dataset, B=60, seed=7)
    assert first == second
    assert first["spearman_log_s"] is not None
    assert first["spearman_log_s"] < 0
    interaction = first["interaction"]
    assert interaction["G5"]["observed"] > 0
    assert interaction["G5"]["observed"] > interaction["G1"]["observed"]
    assert interaction["G5"]["ci_low"] is not None
    assert interaction["G5"]["ci_high"] is not None


# --------------------------------------------------------- full w2 pipeline


def _write_v2_inputs(base: Path, rows, meta, observed):
    results = base / "results"
    results.mkdir(parents=True)
    tasks_root = base / "tasks_out"
    plans_root = base / "plans"

    run_fields = [
        "run_id", "task_id", "domain", "L", "kappa", "condition",
        "level", "review_mode", "integrity_ok", "rsr",
    ]
    requirement_fields = [
        "run_id", "task_id", "domain", "condition", "level", "review_mode",
        "pass", "subtask_size", "subtask_index", "cut_edges",
    ]
    with (results / "runs.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=run_fields, lineterminator="\n")
        writer.writeheader()
        for (task_id, condition, level), passes in sorted(observed.items()):
            level_value, mode = theory._pipeline_parts(condition)
            writer.writerow(
                {
                    "run_id": f"{task_id}|{condition}|{level}",
                    "task_id": task_id,
                    "domain": meta[task_id]["domain"],
                    "L": meta[task_id]["L"],
                    "kappa": meta[task_id]["kappa"],
                    "condition": condition,
                    "level": level_value,
                    "review_mode": mode,
                    "integrity_ok": "true",
                    "rsr": sum(passes) / len(passes),
                }
            )
    with (results / "requirements.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=requirement_fields, lineterminator="\n"
        )
        writer.writeheader()
        for row in rows:
            level, mode = theory._pipeline_parts(row.condition)
            writer.writerow(
                {
                    "run_id": row.run_id,
                    "task_id": row.task_id,
                    "domain": row.domain,
                    "condition": row.condition,
                    "level": level,
                    "review_mode": mode,
                    "pass": "true" if row.passed else "false",
                    "subtask_size": (
                        int(round(2 * row.u - 1)) if row.family is not None else ""
                    ),
                    "subtask_index": (
                        (0 if row.b == 0 else 1) if row.family is not None else ""
                    ),
                    "cut_edges": (
                        int(round(2 * row.e)) if row.family is not None else ""
                    ),
                }
            )
    for task_id, info in sorted(meta.items()):
        task_dir = tasks_root / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        (task_dir / "meta.json").write_text(json.dumps(info), encoding="utf-8")
        L = info["L"]
        for directory, size in (("all", L), ("s1", 1), ("s2", 2), ("s4", 4), ("s8", 8)):
            groups = [
                list(range(start, min(start + size, L + 1)))
                for start in range(1, L + 1, size)
            ]
            plan = [
                {"id": f"{directory}_{index + 1}", "requirements": group}
                for index, group in enumerate(groups)
            ]
            plan_dir = plans_root / task_id / directory
            plan_dir.mkdir(parents=True, exist_ok=True)
            (plan_dir / "subtasks.json").write_text(
                json.dumps(plan), encoding="utf-8"
            )
    return results, tasks_root, plans_root


def test_v2_run_analysis_writes_deterministic_outputs(tmp_path):
    rows, meta, observed = synthetic_v2_data(
        seed=5,
        seeds_per_cell=2,
        lengths=(16, 24),
        domains=("d1_rental",),
        kappas=(0.15,),
    )
    results, tasks_root, plans_root = _write_v2_inputs(tmp_path, rows, meta, observed)
    out_one = tmp_path / "out-one"
    out_two = tmp_path / "out-two"

    summary = theory.run_analysis(
        results,
        tasks_root,
        plans_root,
        out_one,
        fit_L=(16,),
        predict_L=24,
        B=6,
        seed=theory.BOOTSTRAP_SEED,
        design="v2",
    )
    theory.run_analysis(
        results,
        tasks_root,
        plans_root,
        out_two,
        fit_L=(16,),
        predict_L=24,
        B=6,
        seed=theory.BOOTSTRAP_SEED,
        design="v2",
    )
    assert summary["design"] == "v2"
    assert summary["predictions"] > 0
    for name in ("theory_params.json", "theory_predictions.csv", "theory_summary.md"):
        assert (out_one / name).read_text(encoding="utf-8") == (
            out_two / name
        ).read_text(encoding="utf-8")

    payload = json.loads((out_one / "theory_params.json").read_text(encoding="utf-8"))
    assert payload["design"] == "v2"
    assert set(payload["estimates"]) >= set(theory.FREE_PARAMETERS_V2)
    assert "t8" in payload

    text = (out_one / "theory_summary.md").read_text(encoding="utf-8")
    assert "design v2" in text
    assert "## T8 review interaction" in text
    assert "| condition | level |" in text
    prediction_rows = list(
        csv.DictReader((out_one / "theory_predictions.csv").open(encoding="utf-8"))
    )
    assert prediction_rows
    assert {row["level"] for row in prediction_rows} == {
        "G0", "G1", "G2", "G3", "G4", "G5"
    }
