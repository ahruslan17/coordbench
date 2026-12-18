"""E19: synthetic tests for the granularity theory fit.

All tables are generated from known parameters of the model in
``../theory-granularity.md`` §2.  No real archives or model calls are used.
"""

from __future__ import annotations

import csv
import dataclasses
import json
import math
import random
import statistics
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
import sys

sys.path.insert(0, str(ROOT))

from analysis import theory  # noqa: E402

TRUTH = {
    "a": 0.05,
    "lambda_k": 0.02,
    "h0_D": 0.3,
    "h1_D": 0.15,
    "h0_GC": 0.1,
    "h1_GC": 0.05,
    "delta_GC": -0.02,
}
DOMAINS = ("d1_rental", "d2_interpreter", "d3_etl")
KAPPAS = (0.05, 0.15, 0.25)
LEVELS = (("s1", 1), ("s2", 2), ("s4", 4), ("s8", 8), ("all", 0))


def synthetic_edges(L: int, kappa: float, rng: random.Random) -> list[tuple[int, int]]:
    """A fixed-density coupling graph over requirements 1..L."""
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


def synthetic_data(
    *,
    seed: int = 20260331,
    seeds_per_cell: int = 18,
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
                    # S0: one context, no handoffs.
                    for requirement in range(1, L + 1):
                        eta = TRUTH["a"] + TRUTH["lambda_k"] * (L + 1) / 2.0
                        passed = draw(eta)
                        rows.append(
                            theory.Row(
                                run_id=f"{task}|S0|solo",
                                task_id=task,
                                domain=domain,
                                condition="S0",
                                family=None,
                                level="solo",
                                L=L,
                                kappa=kappa,
                                passed=passed,
                                u=(L + 1) / 2.0,
                                b=0.0,
                                e=0.0,
                            )
                        )
                        observed.setdefault((task, "S0", "solo"), []).append(passed)
                    for level, size in LEVELS:
                        s = L if size == 0 else size
                        degree = cut_degrees(edges, L, s)
                        for family in ("D", "GC"):
                            for index in range(L):
                                subtask_index = index // s
                                b = 1.0 / s if subtask_index > 0 else 0.0
                                e = degree[index] / 2.0
                                u = (s + 1) / 2.0
                                eta = (
                                    TRUTH["a"]
                                    + TRUTH["lambda_k"] * u
                                    + (TRUTH["h0_D"] if family == "D" else TRUTH["h0_GC"]) * b
                                    + (TRUTH["h1_D"] if family == "D" else TRUTH["h1_GC"]) * e
                                )
                                if family == "GC":
                                    eta += TRUTH["delta_GC"]
                                passed = draw(eta)
                                condition = f"A-{family}@{level}"
                                rows.append(
                                    theory.Row(
                                        run_id=f"{task}|{condition}|{level}",
                                        task_id=task,
                                        domain=domain,
                                        condition=condition,
                                        family=family,
                                        level=level,
                                        L=L,
                                        kappa=kappa,
                                        passed=passed,
                                        u=u,
                                        b=b,
                                        e=e,
                                    )
                                )
                                observed.setdefault((task, condition, level), []).append(passed)
    return rows, meta, observed


@pytest.fixture(scope="module")
def synthetic():
    rows, meta, observed = synthetic_data(seeds_per_cell=60)
    return rows, meta, observed


def estimates(rows):
    return theory.fit_model(rows).parameters()


# ------------------------------------------------------------------ recovery


def test_parameter_recovery_within_twenty_percent(synthetic):
    rows, _meta, _observed = synthetic
    fit = theory.fit_model(rows)
    params = fit.parameters()
    assert fit.gradient_norm < 1e-4, fit.gradient_norm
    for domain in DOMAINS:
        assert abs(params[f"a_{domain}"] - TRUTH["a"]) <= 0.2 * TRUTH["a"] + 1e-4
    for name in ("lambda_k", "h0_D", "h1_D", "h0_GC", "h1_GC", "delta_GC"):
        assert abs(params[name] - TRUTH[name]) <= 0.2 * abs(TRUTH[name]), (name, params[name])


def test_fit_vectors_does_not_stop_on_active_lower_bound():
    # h0_M1 has MLE 0 (its only nonzero feature rows are 2 pass, 1 fail
    # at h1_M1 = ln(5/3)); h1_M1 is interior.  Before the active-bound fix,
    # the zero Newton component at h0_M1 forced alpha = 0 and the fit broke
    # with a large projected gradient.
    vectors = []
    outcomes = []
    for feature, passed, count in (
        ((0.0, 1.0), True, 1),
        ((0.0, 1.0), False, 1),
        ((1.0, 1.0), True, 2),
        ((1.0, 1.0), False, 1),
    ):
        for _ in range(count):
            vectors.append(list(feature))
            outcomes.append(1.0 if passed else 0.0)
    fit = theory.fit_vectors(vectors, outcomes, ("h0_M1", "h1_M1"))
    params = fit.parameters()
    assert fit.gradient_norm < 1e-8, fit.gradient_norm
    assert params["h0_M1"] == pytest.approx(0.0, abs=1e-6)
    assert params["h1_M1"] == pytest.approx(math.log(5.0 / 3.0), abs=1e-6)


# ------------------------------------------------------------------- formulas


def test_s_star_matches_hand_computed_value_and_infinity():
    # 2*0.3 / (0.02 - 0.5*0.1*0.15) = 0.6 / 0.0125 = 48 -> sqrt(48).
    value = theory.s_star(0.3, 0.15, 0.02, 0.5, 0.1)
    assert value == pytest.approx(math.sqrt(48.0))

    # lambda_k = 0.02 <= gamma*kappa*h1 = 1.0*0.2*0.15
    assert math.isinf(theory.s_star(0.3, 0.15, 0.02, 1.0, 0.2))
    assert theory.kappa_critical(0.15, 0.02, 0.5) == pytest.approx(0.02 / (0.5 * 0.15))
    assert math.isinf(theory.kappa_critical(0.0, 0.02, 0.5))


def test_gamma_on_hand_made_plan_and_meta(tmp_path):
    meta = {
        "L": 4,
        "kappa": 0.5,
        "edges": [
            ["R01", "R02"],
            ["R03", "R04"],
            ["R01", "R03"],
            ["R02", "R04"],
        ],
    }
    plan = [
        {"id": "s2_1", "requirements": ["R01", "R02"]},
        {"id": "s2_2", "requirements": ["R03", "R04"]},
    ]
    plan_dir = tmp_path / "plans" / "task-L4" / "s2"
    plan_dir.mkdir(parents=True)
    (plan_dir / "subtasks.json").write_text(json.dumps(plan), encoding="utf-8")

    loaded = theory.load_plan_subtasks(plan_dir)
    edges = theory._normalise_edges(meta["edges"])
    assert theory.cut_edges(loaded, edges) == 2
    # denominator = 0.5 * 4 * (4 - 2) / 2 = 2
    assert theory.plan_gamma(loaded, edges, 0.5, 4, 2) == pytest.approx(1.0)

    one = [{"id": "all", "requirements": ["R01", "R02", "R03", "R04"]}]
    assert theory.plan_gamma(one, edges, 0.5, 4, 4) is None
    assert theory.plan_gamma(loaded, edges, 0.0, 4, 2) is None
    # An edge whose other end is not in the plan does not count as cut.
    assert theory.cut_edges(loaded, [(1, 4), (5, 6)]) == 1
    assert theory.cut_edges(loaded, [(5, 6), (7, 8)]) == 0


def test_level_size_and_plan_gamma_from_directory(tmp_path):
    plan = [
        {"id": "s4_1", "requirements": [1, 2, 3, 4]},
        {"id": "s4_2", "requirements": [5, 6, 7, 8]},
    ]
    assert theory.level_size("s4", 16, plan) == 4
    assert theory.level_size("all", 16, plan) == 16
    assert theory.level_size("free", 16, plan) == 4


# ---------------------------------------------------------------- bootstrap


def test_bootstrap_is_deterministic():
    rows, _meta, _observed = synthetic_data(seed=77, seeds_per_cell=2)
    tasks = {}
    for row in rows:
        tasks.setdefault(
            row.task_id,
            theory.Task(
                task_id=row.task_id,
                domain=row.domain,
                L=row.L,
                kappa=row.kappa,
            ),
        )
    gamma = theory.GammaTable(
        by_task={task_id: {"s1": 0.7, "s2": 0.9} for task_id in sorted(tasks)},
        mean_by_level={"s1": 0.7, "s2": 0.9},
    )
    dataset = theory.Dataset(
        rows=rows,
        tasks=tasks,
        runs={},
        domains=sorted({row.domain for row in rows}),
    )
    first = theory.bootstrap(dataset, rows=rows, gamma=gamma, B=15, seed=123)
    second = theory.bootstrap(dataset, rows=rows, gamma=gamma, B=15, seed=123)
    assert first.parameters == second.parameters
    assert first.theta0 == second.theta0
    assert first.theta1 == second.theta1
    assert first.s_star == second.s_star
    assert first.kappa_c == second.kappa_c
    assert first.s_star["s1"]["D"]


def test_bootstrap_excludes_and_counts_aborted_fits():
    rows, _meta, _observed = synthetic_data(
        seed=13,
        seeds_per_cell=2,
        lengths=(16,),
        domains=("d1_rental",),
        kappas=(0.15,),
    )
    task_ids = sorted({row.task_id for row in rows})
    all_pass_task = task_ids[0]
    rows = [
        dataclasses.replace(row, passed=True)
        if row.task_id == all_pass_task
        else row
        for row in rows
    ]
    tasks = {
        task_id: theory.Task(
            task_id=task_id, domain="d1_rental", L=16, kappa=0.15
        )
        for task_id in task_ids
    }
    gamma = theory.GammaTable(
        by_task={task_id: {"s1": 0.7} for task_id in task_ids},
        mean_by_level={"s1": 0.7},
    )
    dataset = theory.Dataset(
        rows=rows,
        tasks=tasks,
        runs={},
        domains=["d1_rental"],
    )

    result = theory.bootstrap(dataset, rows=rows, gamma=gamma, B=12, seed=123)

    assert result.failures == 2
    assert result.B_effective == 10
    assert len(result.fits) == result.B_effective
    assert len(result.theta0) == result.B_effective
    assert len(result.theta1) == result.B_effective
    assert all(
        not all(value == theory.START_VALUE for value in fit.values())
        for fit in result.fits
    )
    for values in result.parameters.values():
        assert len(values) == result.B_effective
        bounds = theory.interval(values)
        assert bounds is not None
        assert theory.START_VALUE not in bounds
    assert len(result.s_star["s1"]["D"]) == result.B_effective
    assert len(result.kappa_c["s1"]["D"]) == result.B_effective


# --------------------------------------------------------- out of sample fit


def test_out_of_sample_mae_is_small(synthetic):
    rows, _meta, _observed = synthetic
    training = theory.fit_mask(rows, 16)
    fit = theory.fit_model(training, domains=sorted({row.domain for row in rows}))
    predictions = theory.build_predictions(
        _dataset(rows, _meta, _observed), fit.parameters(), 24
    )
    detail, _summary = theory.prediction_tables(predictions)
    errors = [row["abs_error"] for row in detail if row["abs_error"] is not None]
    assert errors
    assert statistics.fmean(errors) < 0.02


# -------------------------------------------------------------- full pipeline


def _dataset(rows, meta, observed):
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
        run_id = f"{task_id}|{condition}|{level}"
        meta_info = meta[task_id]
        runs[run_id] = {
            "run_id": run_id,
            "task_id": task_id,
            "condition": condition,
            "integrity_ok": "true",
            "rsr": sum(passes) / len(passes),
            "L": meta_info["L"],
            "kappa": meta_info["kappa"],
            "domain": meta_info["domain"],
            "family": theory._condition_family(condition),
            "level": level,
        }
    return theory.Dataset(
        rows=rows,
        tasks=tasks,
        runs=runs,
        domains=sorted({row.domain for row in rows}),
    )


def _write_pipeline_inputs(base: Path, rows, meta, observed):
    results = base / "results"
    results.mkdir(parents=True)
    runs_path = results / "runs.csv"
    requirements_path = results / "requirements.csv"
    tasks_root = base / "tasks_out"
    plans_root = base / "plans"

    run_fields = ["run_id", "task_id", "domain", "L", "kappa", "condition", "integrity_ok", "rsr"]
    requirement_fields = [
        "run_id",
        "task_id",
        "domain",
        "condition",
        "pass",
        "subtask_size",
        "subtask_index",
        "cut_edges",
    ]
    run_rows = []
    for (task_id, condition, level), passes in sorted(observed.items()):
        run_rows.append(
            {
                "run_id": f"{task_id}|{condition}|{level}",
                "task_id": task_id,
                "domain": meta[task_id]["domain"],
                "L": meta[task_id]["L"],
                "kappa": meta[task_id]["kappa"],
                "condition": condition,
                "integrity_ok": "true",
                "rsr": sum(passes) / len(passes),
            }
        )
    with runs_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=run_fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(run_rows)
    with requirements_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=requirement_fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "run_id": row.run_id,
                    "task_id": row.task_id,
                    "domain": row.domain,
                    "condition": row.condition,
                    "pass": "true" if row.passed else "false",
                    "subtask_size": (
                        int(round(2 * row.u - 1)) if row.family is not None else ""
                    ),
                    "subtask_index": (
                        0 if row.family is not None and row.b == 0 else 1
                    ) if row.family is not None else "",
                    "cut_edges": int(round(2 * row.e)) if row.family is not None else "",
                }
            )
    for task_id, info in sorted(meta.items()):
        task_dir = tasks_root / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        (task_dir / "meta.json").write_text(json.dumps(info), encoding="utf-8")
        L = info["L"]
        for level, size in LEVELS:
            s = L if size == 0 else size
            groups = [list(range(start, min(start + s, L + 1))) for start in range(1, L + 1, s)]
            plan = [
                {"id": f"{level}_{index + 1}", "requirements": group}
                for index, group in enumerate(groups)
            ]
            plan_dir = plans_root / task_id / level
            plan_dir.mkdir(parents=True, exist_ok=True)
            (plan_dir / "subtasks.json").write_text(json.dumps(plan), encoding="utf-8")
    return results, tasks_root, plans_root


def test_full_pipeline_writes_deterministic_outputs(tmp_path):
    rows, meta, observed = synthetic_data(seed=11, seeds_per_cell=1)
    results, tasks_root, plans_root = _write_pipeline_inputs(tmp_path, rows, meta, observed)
    out_one = tmp_path / "out-one"
    out_two = tmp_path / "out-two"

    # The CLI always uses B = 1000; this test drives the same code path with a
    # smaller deterministic bootstrap and then checks byte-identical outputs.
    summary = theory.run_analysis(
        results, tasks_root, plans_root, out_one, B=12, seed=theory.BOOTSTRAP_SEED
    )
    theory.run_analysis(
        results, tasks_root, plans_root, out_two, B=12, seed=theory.BOOTSTRAP_SEED
    )
    assert summary["predictions"] > 0
    for name in ("theory_params.json", "theory_predictions.csv", "theory_summary.md"):
        assert (out_one / name).read_text(encoding="utf-8") == (out_two / name).read_text(
            encoding="utf-8"
        )

    params = json.loads((out_one / "theory_params.json").read_text(encoding="utf-8"))
    assert params["n_rows"] == len(rows)
    assert "estimates" in params and "ci95" in params
    summary_text = (out_one / "theory_summary.md").read_text(encoding="utf-8")
    assert "Out-of-sample predictions" in summary_text
    assert "| condition | level |" in summary_text
    assert "B_effective = " in summary_text
    prediction_rows = list(
        csv.DictReader((out_one / "theory_predictions.csv").open(encoding="utf-8"))
    )
    assert prediction_rows
    assert set(prediction_rows[0]) == {
        "task_id",
        "domain",
        "L",
        "condition",
        "family",
        "level",
        "n_runs",
        "n_requirements",
        "predicted_rsr",
        "observed_rsr",
        "abs_error",
        "predicted_ci_low",
        "predicted_ci_high",
    }
