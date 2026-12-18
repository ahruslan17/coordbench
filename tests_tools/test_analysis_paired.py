"""E32: corrected RSR and paired comparisons on synthetic runs.

Every archive, results table and task directory is synthetic; no model, network
or docker is involved.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analysis import paired  # noqa: E402

TASK_DOMAINS = {"task-a": "d1_rental", "task-b": "d3_etl"}
LEVEL_MODES = [
    ("G0", "M1"),
    ("G0", "M2"),
    ("G1", "M1"),
    ("G1", "M2"),
    ("G5", "M1"),
    ("G5", "M2"),
]
REQUIREMENTS = ["R01", "R02", "R03", "R17"]

FAILURES = {
    ("task-a", "G0", "M1"): {"test_b"},
    ("task-a", "G0", "M2"): {"test_b", "test_r17"},
    ("task-a", "G1", "M1"): set(),
    ("task-a", "G1", "M2"): {"test_a"},
    ("task-a", "G5", "M1"): {"test_a", "test_c"},
    ("task-a", "G5", "M2"): set(),
    ("task-b", "G0", "M1"): {"test_r17"},
    ("task-b", "G0", "M2"): {"test_r17", "test_a"},
    ("task-b", "G1", "M1"): set(),
    ("task-b", "G1", "M2"): {"test_b"},
    ("task-b", "G5", "M1"): set(),
    ("task-b", "G5", "M2"): {"test_r17"},
}

TOKENS = {
    ("G0", "M1"): 1000,
    ("G0", "M2"): 2000,
    ("G1", "M1"): 1000,
    ("G1", "M2"): 2000,
    ("G5", "M1"): 4000,
    ("G5", "M2"): 8000,
}

HIDDEN_SOURCE = """\
import pytest


@pytest.mark.reqs("R01")
def test_a():
    pass


@pytest.mark.reqs("R02")
def test_b():
    pass


@pytest.mark.reqs("R03")
def test_c():
    pass


@pytest.mark.reqs("R17")
def test_r17():
    pass
"""


def run_id(task_id: str, level: str, mode: str) -> str:
    return f"{task_id}__{level}-{mode}__r1"


def build_fixture(base: Path) -> dict[str, Path]:
    results = base / "results"
    archive = base / "archive"
    tasks = base / "tasks"
    results.mkdir()

    runs_fields = [
        "run_id",
        "task_id",
        "domain",
        "level",
        "review_mode",
        "rsr",
        "tokens_total",
        "wall_time_s",
    ]
    requirement_fields = [
        "run_id",
        "task_id",
        "domain",
        "condition",
        "rep",
        "level",
        "review_mode",
        "requirement",
        "pass",
    ]
    runs_rows = []
    req_rows = []
    for task_id, domain in TASK_DOMAINS.items():
        hidden = tasks / task_id / "hidden" / "tests"
        hidden.mkdir(parents=True)
        (hidden / "test_hidden.py").write_text(HIDDEN_SOURCE, encoding="utf-8")
        for level, mode in LEVEL_MODES:
            rid = run_id(task_id, level, mode)
            tokens = TOKENS[(level, mode)]
            if task_id == "task-b" and level == "G5":
                tokens //= 2
            runs_rows.append(
                {
                    "run_id": rid,
                    "task_id": task_id,
                    "domain": domain,
                    "level": level,
                    "review_mode": mode,
                    "rsr": "1.0",
                    "tokens_total": str(tokens),
                    "wall_time_s": "10.0",
                }
            )
            for requirement in REQUIREMENTS:
                req_rows.append(
                    {
                        "run_id": rid,
                        "task_id": task_id,
                        "domain": domain,
                        "condition": f"{level}-{mode}",
                        "rep": "1",
                        "level": level,
                        "review_mode": mode,
                        "requirement": requirement,
                        "pass": "true",
                    }
                )
            failed = sorted(FAILURES[(task_id, level, mode)])
            stdout = "".join(
                f"FAILED hidden/tests/test_hidden.py::{name}\n" for name in failed
            )
            grade = {
                "suites": {
                    "hidden": {"command": {"stdout": stdout}},
                }
            }
            run_archive = archive / rid
            run_archive.mkdir(parents=True)
            (run_archive / "grade.json").write_text(
                json.dumps(grade), encoding="utf-8"
            )

    with (results / "runs.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=runs_fields)
        writer.writeheader()
        writer.writerows(runs_rows)
    with (results / "requirements.csv").open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=requirement_fields)
        writer.writeheader()
        writer.writerows(req_rows)

    return {"results": results, "archive": archive, "tasks": tasks}


@pytest.fixture()
def synthetic(tmp_path: Path) -> dict[str, Path]:
    return build_fixture(tmp_path)


def read_paired_rows(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {(row["comparison"], row["metric"]): row for row in rows}


# --------------------------------------------------------------------- RSR


def test_corrected_rsr_with_and_without_exclusions(synthetic: dict[str, Path]) -> None:
    runs = paired.read_runs(synthetic["results"])
    requirements = paired.read_requirements(synthetic["results"])
    test_reqs = paired.load_task_requirements(
        synthetic["tasks"], sorted({run["task_id"] for run in runs})
    )
    assert test_reqs["task-a"]["test_c"] == ("R03",)
    assert test_reqs["task-b"]["test_r17"] == ("R17",)
    by_id = {run["run_id"]: run for run in runs}

    def adjusted(rid: str, *, excluded_tests=None, excluded_reqs=None) -> float:
        return paired.compute_corrected_rsr(
            by_id[rid],
            requirements,
            test_reqs,
            synthetic["archive"],
            set(excluded_tests or ()),
            excluded_reqs or {},
        )

    a_g0_m1 = run_id("task-a", "G0", "M1")
    a_g0_m2 = run_id("task-a", "G0", "M2")
    b_g0_m1 = run_id("task-b", "G0", "M1")
    b_g0_m2 = run_id("task-b", "G0", "M2")
    b_g1_m2 = run_id("task-b", "G1", "M2")

    # Baseline: failed tests fail their requirements.
    assert adjusted(a_g0_m1) == pytest.approx(0.75)
    assert adjusted(a_g0_m2) == pytest.approx(0.5)
    assert adjusted(b_g0_m1) == pytest.approx(0.75)
    assert adjusted(b_g0_m2) == pytest.approx(0.5)

    # Excluding test_b ignores its R02 failure.
    assert adjusted(a_g0_m1, excluded_tests={"test_b"}) == pytest.approx(1.0)
    assert adjusted(a_g0_m2, excluded_tests={"test_b"}) == pytest.approx(0.75)
    assert adjusted(b_g1_m2, excluded_tests={"test_b"}) == pytest.approx(1.0)

    # Dropping d3_etl:R17 only changes task-b's denominator.
    assert adjusted(b_g0_m1, excluded_reqs={"d3_etl": {"R17"}}) == pytest.approx(1.0)
    assert adjusted(b_g0_m2, excluded_reqs={"d3_etl": {"R17"}}) == pytest.approx(
        2 / 3
    )
    assert adjusted(a_g0_m2, excluded_reqs={"d3_etl": {"R17"}}) == pytest.approx(
        0.5
    )


def test_parse_exclusions() -> None:
    assert paired.parse_exclude_tests(["a,b", " c ", "a"]) == {"a", "b", "c"}
    assert paired.parse_exclude_reqs(["d3_etl:R17", "d1_rental:R01"]) == {
        "d3_etl": {"R17"},
        "d1_rental": {"R01"},
    }
    with pytest.raises(ValueError):
        paired.parse_exclude_reqs(["R17"])


# ------------------------------------------------------------ paired stats


def test_paired_stats_known_sign_test_and_ci_determinism() -> None:
    assert paired.sign_test_p(8, 2) == pytest.approx(0.109375)
    assert paired.sign_test_p(0, 0) == 1.0

    diffs = [1.0, 1.0, 1.0, -1.0, 0.0]
    first = paired.paired_stats(diffs)
    second = paired.paired_stats(diffs)
    assert first == second
    assert first.mean_diff == pytest.approx(0.4)
    assert (first.better, first.worse, first.equal) == (3, 1, 1)
    assert first.p_value == pytest.approx(0.625)
    assert first.ci_low <= first.ci_high


def test_paired_differences_are_task_sorted(synthetic: dict[str, Path]) -> None:
    runs = paired.read_runs(synthetic["results"])

    def metric(run):
        # Encode per-task adjusted RSR from the fixture's paired means.
        level = run["level"]
        mode = run["review_mode"]
        task = run["task_id"]
        if task == "task-a":
            if level == "G0":
                return 1.0 if mode == "M1" else 0.75
            if level == "G1":
                return 1.0 if mode == "M1" else 0.75
        if task == "task-b":
            if level == "G0":
                return 1.0 if mode == "M1" else 2 / 3
            if level == "G1":
                return 1.0
        raise AssertionError(run["run_id"])

    arm_g0 = paired._level_is("G0")
    arm_g1 = paired._level_is("G1")
    diffs = paired.paired_differences(runs, metric, arm_g0, arm_g1)
    assert diffs == pytest.approx([0.0, 1.0 / 6.0])
    # Reversing the input rows must not change task order or the CI.
    reversed_diffs = paired.paired_differences(list(reversed(runs)), metric, arm_g0, arm_g1)
    assert reversed_diffs == diffs
    assert paired.paired_stats(reversed_diffs) == paired.paired_stats(diffs)


# ------------------------------------------------------------- end-to-end


def test_cli_outputs_and_numbers(synthetic: dict[str, Path], tmp_path: Path) -> None:
    out = tmp_path / "out"
    argv = [
        "--results",
        str(synthetic["results"]),
        "--archive",
        str(synthetic["archive"]),
        "--tasks",
        str(synthetic["tasks"]),
        "--exclude-tests",
        "test_b",
        "--exclude-reqs",
        "d3_etl:R17",
        "--out",
        str(out),
    ]
    assert paired.main(argv) == 0

    with (out / "runs_adj.csv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == paired.RUNS_ADJ_FIELDS
        runs_adj = {row["run_id"]: row for row in reader}
    assert float(runs_adj[run_id("task-a", "G0", "M1")]["rsr_adj"]) == pytest.approx(
        1.0
    )
    assert float(runs_adj[run_id("task-b", "G0", "M2")]["rsr_adj"]) == pytest.approx(
        2 / 3, abs=1e-6
    )

    rows = read_paired_rows(out / "paired.csv")

    # Corrected RSR differences for the adjusted fixture values.
    g1 = rows[("G1 vs G0", "rsr_adj")]
    assert int(g1["n_tasks"]) == 2
    assert float(g1["mean_diff"]) == pytest.approx(1 / 12, abs=1e-6)
    assert (int(g1["better"]), int(g1["worse"]), int(g1["equal"])) == (1, 0, 1)
    assert float(g1["p_value"]) == pytest.approx(1.0)

    g5 = rows[("G5 vs G0", "rsr_adj")]
    assert float(g5["mean_diff"]) == pytest.approx(1 / 48, abs=1e-6)
    assert (int(g5["better"]), int(g5["worse"]), int(g5["equal"])) == (1, 1, 0)

    per_domain_a = rows[("G5 vs G0 (d1_rental)", "rsr_adj")]
    assert float(per_domain_a["mean_diff"]) == pytest.approx(-0.125, abs=1e-6)
    per_domain_b = rows[("G5 vs G0 (d3_etl)", "rsr_adj")]
    assert float(per_domain_b["mean_diff"]) == pytest.approx(1 / 6, abs=1e-6)

    m2 = rows[("M2 vs M1", "rsr_adj")]
    assert float(m2["mean_diff"]) == pytest.approx(-1 / 18, abs=1e-6)
    assert (int(m2["better"]), int(m2["worse"]), int(m2["equal"])) == (0, 1, 1)

    # Token ratios: G5 is 4x G0 on task-a and 2x on task-b (geometric 2.828),
    # M2 is 2x M1, G1 equals G0.
    assert float(rows[("G1 vs G0", "tokens")]["mean_diff"]) == pytest.approx(
        1.0, abs=1e-6
    )
    g5_tokens = rows[("G5 vs G0", "tokens")]
    assert float(g5_tokens["mean_diff"]) == pytest.approx(8 ** 0.5, abs=1e-6)
    assert float(g5_tokens["ci_low"]) < 8 ** 0.5 < float(g5_tokens["ci_high"])
    assert float(rows[("M2 vs M1", "tokens")]["mean_diff"]) == pytest.approx(
        2.0, abs=1e-6
    )

    markdown = (out / "paired.md").read_text(encoding="utf-8")
    assert "| G5 vs G0 | rsr_adj |" in markdown
    assert "\u00d72.83" in markdown

    # Re-running produces identical files (bootstrap seed and ordering fixed).
    out_again = tmp_path / "out-again"
    argv_again = list(argv)
    argv_again[-1] = str(out_again)
    assert paired.main(argv_again) == 0
    for name in ("runs_adj.csv", "paired.csv", "paired.md"):
        assert (out / name).read_text(encoding="utf-8") == (
            out_again / name
        ).read_text(encoding="utf-8")
