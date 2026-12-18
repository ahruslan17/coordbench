"""E22 §3: design v2 batch order, parallel scheduling and the pipeline argv.

No model, bwrap, docker or network: every row is an in-process fake runner and
the plan artefacts are not read by ``batch.py`` itself.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"

sys.path.insert(0, str(SANDBOX))

import batch as batch_lib  # noqa: E402
import make_runs as make_runs_lib  # noqa: E402


# --------------------------------------------------------------------- helpers


def _archive(runs_root: Path, row: batch_lib.Row, payload: dict | None = None) -> None:
    archive = runs_root / "archive" / row.run_id
    archive.mkdir(parents=True, exist_ok=True)
    (archive / "COMPLETE").write_text("done\n")
    if payload is not None:
        (archive / "manifest.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )


def _ids(lines: list[str]) -> list[str]:
    return [line.split()[0] for line in lines]


def _v2_text(task: str = "t1", reps: str = "1-2") -> str:
    items = make_runs_lib.v2_rows([task], "core", make_runs_lib.parse_reps(reps))
    return make_runs_lib.render_csv(items)


# ---------------------------------------------------------------- make_runs v2


def test_make_runs_v2_rows_and_counts(tmp_path):
    items = make_runs_lib.v2_rows(["t1", "t2"], "core", [1, 2])
    # one APLAN-FINE (rep 1) per task + tasks × 6 levels × 2 modes × 2 reps
    assert len(items) == 2 + 2 * 6 * 2 * 2
    assert items[0] == ("t1", "APLAN-FINE", 1)
    assert items[1:5] == [
        ("t1", "G0-M1", 1), ("t1", "G0-M1", 2),
        ("t1", "G0-M2", 1), ("t1", "G0-M2", 2),
    ]
    assert [condition for _, condition, _ in items].count("APLAN-FINE") == 2

    conditions = {condition for _, condition, _ in items}
    assert conditions == {
        "APLAN-FINE",
        *{f"G{level}-{mode}" for level in range(6) for mode in ("M1", "M2")},
    }
    # rows of t1 come before t2, and every mode/rep is present for every level.
    t1 = [condition for task, condition, _ in items if task == "t1"]
    assert t1[0] == "APLAN-FINE" and t1.count("APLAN-FINE") == 1
    assert len(t1) == 1 + 6 * 2 * 2

    tasks = tmp_path / "tasks.txt"
    tasks.write_text("t1\nt2\n", encoding="utf-8")
    out = tmp_path / "runs.csv"
    proc = subprocess.run(
        [
            sys.executable, str(SANDBOX / "make_runs.py"), "--tasks", str(tasks),
            "--v2", "core", "--reps", "1-2", "--out", str(out),
        ],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    lines = out.read_text().splitlines()
    assert lines[0] == "task_id,condition,rep"
    assert lines[1] == "t1,APLAN-FINE,1"
    assert lines[-1] == "t2,G5-M2,2"
    assert len(lines) == 1 + 50


# ----------------------------------------------------------------- validation


def test_condition_validation_rejects_unknown_before_runner(tmp_path):
    calls: list[str] = []
    batch = batch_lib.Batch(tmp_path, runner=lambda argv, row: calls.append(row.run_id) or 0)

    for bad in ("G7-M1", "G3-M3", "G3", "X1", "A-D@s9", "A-G@s4"):
        with pytest.raises(batch_lib.BatchError):
            batch.run([batch_lib.Row("t1", bad, 1)])
    assert calls == []

    for good in (
        "G0-M1", "G5-M2", "APLAN", "APLAN-FINE", "S0", "A-D@s4", "A-GC@all", "A-G",
    ):
        batch_lib.validate_condition(good)


# ---------------------------------------------------------------- dependencies


def test_dry_run_puts_g1_g5_after_fine_plan(tmp_path):
    rows = batch_lib.parse_runs(
        "t1,G2-M1,1\nt1,APLAN-FINE,1\nt1,G0-M1,1\nt1,G1-M2,1\n"
    )
    lines = batch_lib.Batch(tmp_path).dry_run(rows)
    ids = _ids(lines)
    fine = ids.index("t1__APLAN-FINE__r1")
    assert fine <= ids.index("t1__G2-M1__r1")
    assert fine <= ids.index("t1__G1-M2__r1")

    # G0 has no fine-plan dependency, so some seed legitimately starts with it.
    first_g0_seeds = []
    for seed in range(60):
        order = _ids(batch_lib.Batch(tmp_path, shuffle_seed=seed).dry_run(rows))
        assert order.index("t1__G1-M2__r1") > order.index("t1__APLAN-FINE__r1")
        assert order.index("t1__G2-M1__r1") > order.index("t1__APLAN-FINE__r1")
        if order.index("t1__G0-M1__r1") < order.index("t1__APLAN-FINE__r1"):
            first_g0_seeds.append(seed)
    assert first_g0_seeds


def test_invalid_fine_plan_skips_dependents_but_not_g0(tmp_path):
    rows = batch_lib.parse_runs(
        "t1,G1-M1,1\nt1,G0-M1,1\nt1,APLAN-FINE,1\n"
    )
    runs_root = tmp_path / "runs"
    calls: list[str] = []

    def runner(argv, row):
        calls.append(row.run_id)
        payload = {"plan_status": "plan_invalid"} if row.is_fine_plan else None
        _archive(runs_root, row, payload)
        return 0

    batch = batch_lib.Batch(runs_root, runner=runner, command_for=lambda row: ["stub", row.run_id])
    result = batch.run(rows)

    assert sorted(calls) == [
        "t1__APLAN-FINE__r1", "t1__APLAN-FINE__r2", "t1__G0-M1__r1",
    ]
    assert result["ok"] is False
    assert "t1__G1-M1__r1" in result["skipped"]
    assert "t1__G0-M1__r1" not in result["skipped"]
    log = (runs_root / "batch.log").read_text()
    assert "fine plan not frozen: plan_invalid" in log
    assert "skip: fine plan invalid after 2 attempt(s)" in log


def test_valid_second_fine_attempt_releases_dependents(tmp_path):
    rows = batch_lib.parse_runs("t1,G1-M1,1\nt1,APLAN-FINE,1\n")
    runs_root = tmp_path / "runs"
    calls: list[str] = []

    def runner(argv, row):
        calls.append(row.run_id)
        if row.is_fine_plan:
            status = "frozen" if row.rep == 2 else "plan_invalid"
            _archive(runs_root, row, {"plan_status": status})
        else:
            _archive(runs_root, row)
        return 0

    batch = batch_lib.Batch(runs_root, runner=runner, command_for=lambda row: ["stub", row.run_id])
    result = batch.run(rows)

    assert calls == ["t1__APLAN-FINE__r1", "t1__APLAN-FINE__r2", "t1__G1-M1__r1"]
    assert result["ok"] is True
    assert "t1__G1-M1__r1" not in result["skipped"]


# ------------------------------------------------------------- shuffle order


def test_shuffle_seed_is_deterministic_and_interleaves(tmp_path):
    text = _v2_text("t1", "1-2")

    def order(seed: int) -> list[str]:
        rows = batch_lib.parse_runs(text)
        return _ids(batch_lib.Batch(tmp_path, shuffle_seed=seed).dry_run(rows))

    assert order(1) == order(1)
    assert order(1) != order(2)

    shuffled = [run_id for run_id in order(1) if "-M" in run_id]
    stable = [
        f"t1__G{level}-{mode}__r{rep}"
        for level in range(6)
        for mode in ("M1", "M2")
        for rep in (1, 2)
    ]
    assert shuffled != stable
    # reps are interleaved with levels/modes instead of being grouped.
    r1 = [index for index, run_id in enumerate(shuffled) if run_id.endswith("__r1")]
    r2 = [index for index, run_id in enumerate(shuffled) if run_id.endswith("__r2")]
    assert any(second < first for second in r2 for first in r1)


# ------------------------------------------------------------ parallel limits


def test_parallel_never_exceeds_n_pipelines_or_two_opus(tmp_path):
    conditions = [f"t1,G0-M{mode},{rep}" for mode in (1, 2) for rep in (1, 2, 3)]
    conditions += [f"t1,A-G,{rep}" for rep in (1, 2, 3)]
    rows = batch_lib.parse_runs("\n".join(conditions))
    runs_root = tmp_path / "runs"
    lock = threading.Lock()
    active = {"pipeline": 0, "opus": 0}
    peak = {"pipeline": 0, "opus": 0}

    def runner(argv, row):
        kind = "pipeline" if row.is_pipeline else "opus"
        with lock:
            active[kind] += 1
            peak[kind] = max(peak[kind], active[kind])
        time.sleep(0.1)
        with lock:
            active[kind] -= 1
        _archive(runs_root, row)
        return 0

    batch = batch_lib.Batch(
        runs_root,
        runner=runner,
        command_for=lambda row: ["stub", row.run_id],
        parallel=2,
    )
    result = batch.run(rows)

    assert result["ok"] is True
    assert peak["pipeline"] <= 2
    assert peak["pipeline"] == 2  # the fake runner really overlapped
    assert peak["opus"] <= 1


# ------------------------------------------------------------------ argv


def test_pipeline_argv_has_mode_and_no_token_file(tmp_path):
    row = batch_lib.Row("t1", "G3-M1", 1)
    argv = batch_lib.runner_command(
        row,
        runs_root=tmp_path / "runs",
        tasks_root=tmp_path / "tasks",
        plans_root=None,
        token_file=tmp_path / "token",
        image="coordbench-deepseek:test",
        claude_dir="/tmp/claude",
    )
    assert argv[argv.index("--mode") + 1] == "pipeline"
    assert argv[argv.index("--condition") + 1] == "G3-M1"
    assert "--token-file" not in argv
    assert "--opus-cmd-file" not in argv
    assert "--claude-dir" not in argv

    opus = batch_lib.runner_command(
        batch_lib.Row("t1", "A-G", 1),
        runs_root=tmp_path / "runs",
        tasks_root=tmp_path / "tasks",
        plans_root=None,
        token_file=tmp_path / "token",
    )
    assert "--mode" not in opus
    assert opus[opus.index("--token-file") + 1] == str(tmp_path / "token")
