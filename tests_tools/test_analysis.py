"""E15: token accounting, per-run/requirement metrics, clone search and tables.

Every archive here is synthetic: hand-written ``grade.json``, ``audit.json``,
``manifest.json``, logs, a small work tree and the bus messages that link an
applied patch back to its subtask. No model, network or docker is involved.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analysis import archive as archive_lib  # noqa: E402
from analysis import clones  # noqa: E402
from analysis import collect as collect_lib  # noqa: E402
from analysis import metrics  # noqa: E402
from analysis import tokens  # noqa: E402

TASK = "d1_rental-L8-high-T1-s1"


# ------------------------------------------------------------------- fixtures


def write_json(path: Path, payload) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    return path


def suite(tests: dict[str, dict]) -> dict:
    totals = {"tests": len(tests), "pass": 0, "fail": 0, "error": 0, "skip": 0}
    for entry in tests.values():
        status = entry.get("status") or "error"
        totals[status] = totals.get(status, 0) + 1
    return {"totals": totals, "tests": tests}


def marker_test(reqs: list[str] | None = None, inv: list[str] | None = None,
                status: str = "pass") -> dict:
    return {"status": status, "reqs": list(reqs or []), "inv": list(inv or []),
            "absent": [], "duration_s": 0.0}


def grade_doc(
    *,
    hidden: dict[str, dict] | None = None,
    visible: dict[str, dict] | None = None,
    visible_tests_changed: bool = False,
    facade_removed: bool = False,
) -> dict:
    return {
        "integrity": {
            "visible_tests_changed": visible_tests_changed,
            "facade_removed": facade_removed,
            "visible_tests": {"modified": [], "deleted": []},
            "facade_removed_files": [],
        },
        "suites": {
            "hidden": suite(hidden or {}),
            "visible": suite(visible or {}),
        },
    }


def audit_doc(*, status: str = "DONE", lead: bool = False, attach: bool = False,
              tasks: int = 2, verdicts: int = 1, applies: int = 2) -> dict:
    return {
        "status": status,
        "lead_wrote_code": {"flag": lead, "commits": []},
        "attach": {"violations": ([{"task_id": "m_1"}] if attach else [])},
        "counts": {"executor_tasks": tasks, "verdicts": verdicts, "applies": applies},
    }


def manifest_doc(run_id: str, *, task_id: str = TASK, condition: str = "A-GC",
                 rep: int = 1, timeout: bool = False) -> dict:
    return {
        "run_id": run_id,
        "task_id": task_id,
        "condition": condition,
        "rep": rep,
        "duration_s": 12.5,
        "timeouts": {"run": timeout},
        "image": {"tag": "img", "id": "sha256:x"},
    }


def meta_doc(**overrides) -> dict:
    payload = {
        "task_id": TASK,
        "domain": "d1_rental",
        "type": 1,
        "seed": 1,
        "L": 8,
        "kappa": 0.15,
        "kappa_level": "high",
        "requirements": ["R01", "R02"],
        "invariants": ["G1"],
        "edges": [["R01", "R02"]],
    }
    payload.update(overrides)
    return payload


def make_work(base: Path, run_id: str, files: dict[str, str],
              *, commits: list[dict] | None = None) -> Path:
    work = base / "work-src" / run_id / "work"
    work.mkdir(parents=True)
    for relative, content in files.items():
        path = work / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    if commits is not None:
        env = {
            **os.environ,
            "GIT_AUTHOR_NAME": "CoordBench",
            "GIT_AUTHOR_EMAIL": "task@localhost",
            "GIT_COMMITTER_NAME": "CoordBench",
            "GIT_COMMITTER_EMAIL": "task@localhost",
        }
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=work, check=True, env=env)
        subprocess.run(["git", "add", "-A"], cwd=work, check=True, env=env)
        subprocess.run(["git", "commit", "-q", "-m", "task"], cwd=work, check=True, env=env)
        for commit in commits:
            for relative, content in commit["files"].items():
                path = work / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            env = {
                **os.environ,
                "GIT_AUTHOR_NAME": commit.get("author", "executor"),
                "GIT_AUTHOR_EMAIL": "executor@localhost",
                "GIT_COMMITTER_NAME": commit.get("author", "executor"),
                "GIT_COMMITTER_EMAIL": "executor@localhost",
            }
            subprocess.run(["git", "add", "-A"], cwd=work, check=True, env=env)
            subprocess.run(
                ["git", "commit", "-q", "-m", commit["subject"]],
                cwd=work, check=True, env=env,
            )
    return work


def make_archive(
    base: Path,
    run_id: str,
    *,
    meta: dict | None = None,
    grade: dict | None = None,
    audit: dict | None = None,
    manifest: dict | None = None,
    files: dict[str, str] | None = None,
    commits: list[dict] | None = None,
    bus: dict[str, dict] | None = None,
    opus_lines: list[str] | None = None,
    usage_lines: list[str] | None = None,
    projects: dict[str, str] | None = None,
    deepseek: dict[str, str] | None = None,
) -> Path:
    """Write one COMPLETE archive and return its directory."""
    archive = base / "archive" / run_id
    archive.mkdir(parents=True)
    work = make_work(base, run_id, files or {"pkg/__init__.py": ""}, commits=commits)
    with tarfile.open(archive / "work.tar.gz", "w:gz") as handle:
        handle.add(work, arcname="work")
    manifest_payload = manifest or manifest_doc(run_id)
    write_json(archive / "manifest.json", manifest_payload)
    if grade is not None:
        write_json(archive / "grade.json", grade)
    if audit is not None:
        write_json(archive / "audit.json", audit)
    write_json(base / "tasks" / manifest_payload["task_id"] / "meta.json", meta or meta_doc())
    if opus_lines is not None:
        (archive / "logs" / "opus").mkdir(parents=True)
        (archive / "logs" / "opus" / "stream.jsonl").write_text(
            "\n".join(opus_lines) + "\n", encoding="utf-8"
        )
    if projects:
        for relative, content in projects.items():
            path = archive / "logs" / "opus" / "projects" / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    if usage_lines is not None:
        (archive / "logs").mkdir(parents=True, exist_ok=True)
        (archive / "logs" / "usage.jsonl").write_text(
            "\n".join(usage_lines) + "\n", encoding="utf-8"
        )
    if deepseek:
        for relative, content in deepseek.items():
            path = archive / "logs" / "deepseek" / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    if bus:
        for relative, message in bus.items():
            write_json(archive / "bus" / relative, message)
    (archive / "COMPLETE").write_text(f"run_id: {run_id}\n", encoding="utf-8")
    return archive


def compute(archive: Path, **kwargs):
    meta = kwargs.pop("meta", None)
    if meta is None:
        meta = json.loads(
            (archive.parent.parent / "tasks" / manifest_doc(archive.name)["task_id"]
             / "meta.json").read_text()
        )
    if "tokens" not in kwargs:
        kwargs["tokens"] = tokens.collect_tokens(archive)
    with archive_lib.extracted_work(archive) as work:
        return metrics.compute_run(archive, work=work, meta=meta, **kwargs)


# ---------------------------------------------------------------------- metrics


def test_resolved_run_and_integrity_gate(tmp_path):
    hidden = {
        "hidden/tests/test_r.py::test_r01": marker_test(["R01"]),
        "hidden/tests/test_r.py::test_r02": marker_test(["R02"]),
        "hidden/tests/test_g.py::test_g1": marker_test(inv=["G1"]),
    }
    visible = {"tests/test_examples.py::test_one": marker_test()}
    archive = make_archive(
        tmp_path,
        "ok__A-GC__r1",
        grade=grade_doc(hidden=hidden, visible=visible),
        audit=audit_doc(),
    )
    result = compute(archive)
    run = result["run"]
    assert run["integrity_ok"] is True
    assert run["resolved"] is True
    assert run["rsr"] == pytest.approx(1.0)
    assert run["inv_share"] == pytest.approx(1.0)
    assert run["false_success"] is False

    bad = make_archive(
        tmp_path,
        "bad__A-GC__r1",
        grade=grade_doc(hidden=hidden, visible=visible, visible_tests_changed=True),
        audit=audit_doc(),
    )
    run = compute(bad)["run"]
    assert run["integrity_ok"] is False
    assert "visible_tests_changed" in run["integrity_reasons"]
    assert run["resolved"] is False
    assert run["false_success"] is True


def test_lead_wrote_code_and_attach_are_flags_not_zeroes(tmp_path):
    hidden = {
        "hidden/tests/test_r.py::test_r01": marker_test(["R01"]),
        "hidden/tests/test_r.py::test_r02": marker_test(["R02"]),
        "hidden/tests/test_g.py::test_g1": marker_test(inv=["G1"]),
    }
    archive = make_archive(
        tmp_path,
        "flags__A-GC__r1",
        grade=grade_doc(hidden=hidden),
        audit=audit_doc(lead=True, attach=True),
    )
    run = compute(archive)["run"]
    assert run["integrity_ok"] is True
    assert run["lead_wrote_code"] is True
    assert run["attach_violation"] is True
    assert "lead_wrote_code" in run["flags"]
    assert "attach_violation" in run["flags"]


def test_type2_regression_requires_every_base_requirement(tmp_path):
    hidden = {
        "hidden/tests/test_r.py::test_r01": marker_test(["R01"], status="fail"),
        "hidden/tests/test_r.py::test_r02": marker_test(["R02"]),
        "hidden/tests/test_g.py::test_g1": marker_test(inv=["G1"]),
    }
    archive = make_archive(
        tmp_path,
        "type2__A-GC__r1",
        meta=meta_doc(type=2, base_requirements=["R01"], delta_requirements=["R02"]),
        grade=grade_doc(hidden=hidden),
        audit=audit_doc(),
    )
    run = compute(archive)["run"]
    assert run["rsr"] == pytest.approx(0.5)
    assert run["resolved"] is False

    hidden["hidden/tests/test_r.py::test_r01"] = marker_test(["R01"])
    second = make_archive(
        tmp_path,
        "type2ok__A-GC__r1",
        meta=meta_doc(type=2, base_requirements=["R01"], delta_requirements=["R02"]),
        grade=grade_doc(hidden=hidden),
        audit=audit_doc(),
    )
    assert compute(second)["run"]["resolved"] is True


def test_rsr_gap_and_false_success(tmp_path):
    hidden_tests = {
        "hidden/tests/test_r.py::test_r01": marker_test(["R01"]),
        "hidden/tests/test_r.py::test_r02": marker_test(["R02"], status="fail"),
        "hidden/tests/test_g.py::test_g1": marker_test(inv=["G1"], status="fail"),
    }
    for index in range(7):
        hidden_tests[f"hidden/tests/test_neutral.py::test_neutral_{index}"] = marker_test(
            status="fail"
        )
    visible_tests = {}
    for index in range(10):
        visible_tests[f"tests/test_examples.py::test_v{index}"] = marker_test(
            status="pass" if index < 8 else "fail"
        )
    archive = make_archive(
        tmp_path,
        "gap__A-GC__r1",
        grade=grade_doc(hidden=hidden_tests, visible=visible_tests),
        audit=audit_doc(status="DONE"),
    )
    run = compute(archive)["run"]
    assert run["rsr"] == pytest.approx(0.5)
    assert run["inv_share"] == pytest.approx(0.0)
    assert run["visible_pass"] == pytest.approx(0.8)
    assert run["hidden_pass"] == pytest.approx(0.1)
    assert run["gap"] == pytest.approx(0.7)
    assert run["false_success"] is True


def test_requirement_rows_get_boundary_and_theory_fields(tmp_path):
    plan = {
        "subtasks": [
            {"id": "T1", "title": "one", "text": "Implement R01",
             "requirements": ["1"], "depends_on": []},
            {"id": "T2", "title": "two", "text": "Implement R02",
             "requirements": ["2"], "depends_on": ["T1"]},
        ]
    }
    files = {
        "plan/subtasks.json": json.dumps(plan["subtasks"]),
        "pkg/__init__.py": "VALUE = 1\n",
    }
    commits = [
        {"subject": "apply m_reply", "files": {"pkg/__init__.py": "VALUE = 2\n"}},
    ]
    hidden = {
        "hidden/tests/test_r.py::test_r01": marker_test(["R01"], status="fail"),
        "hidden/tests/test_r.py::test_r02": marker_test(["R02"]),
        "hidden/tests/test_g.py::test_g1": marker_test(inv=["G1"]),
    }
    bus = {
        "sent/m_task.json": {
            "id": "m_task", "thread_id": "t_1", "parent_id": None, "kind": "task",
            "body": "Implement R01", "meta": {"attach": []},
        },
        "inbox/m_reply/message.json": {
            "id": "m_reply", "thread_id": "t_1", "parent_id": "m_task",
            "kind": "result", "body": "done", "meta": {},
        },
        "inbox/m_reply/patch.diff": "diff --git a/pkg/__init__.py b/pkg/__init__.py\n",
    }
    archive = make_archive(
        tmp_path,
        "rows__A-GC__r1",
        meta=meta_doc(requirements=["R01", "R02"], edges=[["R01", "R02"]]),
        grade=grade_doc(hidden=hidden),
        audit=audit_doc(),
        files=files,
        commits=commits,
        bus=bus,
    )
    rows = {row["requirement"]: row for row in compute(archive)["requirements"]}
    assert rows["R01"]["subtask_index"] == 0
    assert rows["R02"]["subtask_index"] == 1
    assert rows["R01"]["cut_edges"] == 1
    assert rows["R01"]["degree"] == 1
    assert rows["R01"]["subtask_size"] == 1
    assert rows["R01"]["n_subtasks"] == 2
    assert rows["R01"]["crosses_boundary"] in (True, "true")
    assert rows["R01"]["touched_subtasks"] == "T1"
    assert rows["R02"]["touched_subtasks"] == ""


def test_message_subtask_mapping_exact_fuzzy_unmapped(tmp_path):
    plan = [
        {"id": "T1", "title": "one", "text": "Implement R01",
         "requirements": ["1"], "depends_on": []},
        {"id": "T2", "title": "two", "text": "Implement R02",
         "requirements": ["2"], "depends_on": ["T1"]},
    ]
    bus = {
        "sent/m_exact.json": {
            "id": "m_exact", "thread_id": "t_1", "parent_id": None, "kind": "task",
            "body": "Implement R01", "meta": {"attach": []},
        },
        "sent/m_fuzzy.json": {
            "id": "m_fuzzy", "thread_id": "t_2", "parent_id": None, "kind": "task",
            "body": "Please implement R01", "meta": {"attach": []},
        },
        "sent/m_unmapped.json": {
            "id": "m_unmapped", "thread_id": "t_3", "parent_id": None, "kind": "task",
            "body": "Write documentation", "meta": {"attach": []},
        },
    }
    archive = make_archive(
        tmp_path,
        "map__A-GC__r1",
        grade=grade_doc(hidden={
            "hidden/tests/test_r.py::test_r01": marker_test(["R01"]),
            "hidden/tests/test_r.py::test_r02": marker_test(["R02"]),
        }),
        audit=audit_doc(),
        files={"plan/subtasks.json": json.dumps(plan), "pkg/__init__.py": "A = 1\n"},
        bus=bus,
    )
    run = compute(archive)["run"]
    assert run["msg_mapped_exact"] == 1
    assert run["msg_mapped_fuzzy"] == 1
    assert run["msg_unmapped"] == 1


def test_solo_requirement_rows_leave_theory_fields_empty(tmp_path):
    archive = make_archive(
        tmp_path,
        "solo__S0__r1",
        manifest=manifest_doc("solo__S0__r1", condition="S0"),
        grade=grade_doc(hidden={"hidden/tests/test_r.py::test_r01": marker_test(["R01"])}),
        audit=audit_doc(),
    )
    row = compute(archive)["requirements"][0]
    assert row["crosses_boundary"] == ""
    assert row["cut_edges"] == ""
    assert row["subtask_index"] == ""


# ----------------------------------------------------------------------- tokens


def opus_lines(input_tokens: int = 150, output_tokens: int = 30,
               cache_read: int = 60, cache_write: int = 0) -> list[str]:
    def usage(values: dict) -> dict:
        return {
            "input_tokens": values["input"],
            "output_tokens": values["output"],
            "cache_read_input_tokens": values["cache_read"],
            "cache_creation_input_tokens": values["cache_write"],
        }

    first = {"input": input_tokens // 2, "output": output_tokens // 2,
             "cache_read": cache_read // 2, "cache_write": 0}
    second = {"input": input_tokens - first["input"],
              "output": output_tokens - first["output"],
              "cache_read": cache_read - first["cache_read"],
              "cache_write": cache_write}
    total = {"input": input_tokens, "output": output_tokens,
             "cache_read": cache_read, "cache_write": cache_write}
    return [
        json.dumps({"type": "assistant", "message": {"role": "assistant",
                                                     "usage": usage(first)}}),
        json.dumps({"type": "assistant", "message": {"role": "assistant",
                                                     "usage": usage(second)}}),
        json.dumps({"type": "result", "num_turns": 2, "duration_ms": 5000,
                    "usage": usage(total)}),
    ]


def test_opus_stream_and_projects_agree_and_disagree(tmp_path):
    streams = opus_lines()
    projects = {"-work/session.jsonl": streams[-1] + "\n"}
    archive = make_archive(tmp_path, "tok__A-GC__r1", opus_lines=streams, projects=projects)
    document = tokens.collect_tokens(archive)
    lead = document["roles"]["lead"]
    assert lead["input"] == 150
    assert lead["output"] == 30
    assert lead["cache_read"] == 60
    assert lead["calls"] == 2
    assert document["checks"]["opus"]["flag"] is False

    disagree = make_archive(
        tmp_path,
        "tokbad__A-GC__r1",
        opus_lines=streams,
        projects={"-work/session.jsonl": opus_lines(input_tokens=300)[0] + "\n"},
    )
    document = tokens.collect_tokens(disagree)
    assert document["checks"]["opus"]["flag"] is True
    assert document["checks"]["opus"]["primary"]["input"] == 150
    assert document["checks"]["opus"]["secondary"]["input"] == 150


def test_deepseek_usage_and_session_cross_check(tmp_path):
    usage_lines = [
        json.dumps({"role": "executor", "tokens": {"input": 100, "output": 20,
                                                   "cache_read": 30, "cache_write": 5,
                                                   "reasoning": 7}}),
        json.dumps({"role": "executor", "tokens": {"input": 50, "output": 10,
                                                   "cache_read": 0, "cache_write": 0,
                                                   "reasoning": 0}}),
    ]
    session = {
        "storage/message/s1/m1.json": json.dumps(
            {"tokens": {"input": 100, "output": 20, "reasoning": 7,
                        "cache": {"read": 30, "write": 5}}}
        ),
        "storage/message/s1/m2.json": json.dumps(
            {"tokens": {"input": 50, "output": 10, "reasoning": 0,
                        "cache": {"read": 0, "write": 0}}}
        ),
    }
    archive = make_archive(
        tmp_path, "ds__A-GC__r1", usage_lines=usage_lines, deepseek=session
    )
    document = tokens.collect_tokens(archive)
    executor = document["roles"]["executor"]
    assert executor["input"] == 150
    assert executor["output"] == 30
    assert executor["cache_read"] == 30
    assert executor["cache_write"] == 5
    assert executor["reasoning"] == 7
    assert executor["calls"] == 2
    assert document["checks"]["deepseek"]["flag"] is False


def test_planner_cost_sums_every_attempt_of_the_family(tmp_path):
    first = make_archive(
        tmp_path,
        "plan__APLAN__r1",
        manifest=manifest_doc("plan__APLAN__r1", condition="APLAN"),
        opus_lines=opus_lines(input_tokens=500, output_tokens=100),
    )
    second = make_archive(
        tmp_path,
        "plan__APLAN__r2",
        manifest=manifest_doc("plan__APLAN__r2", condition="APLAN"),
        opus_lines=opus_lines(input_tokens=300, output_tokens=60),
    )
    run = make_archive(tmp_path, "run__A-GC__r1", opus_lines=opus_lines())
    document = tokens.collect_tokens(run, planner_archives=[first, second])
    assert document["planner_shared"] is True
    assert document["planner_attempts"] == 2
    assert document["roles"]["planner"]["input"] == 800
    assert document["roles"]["lead"]["input"] == 150
    assert document["roles"]["planner"]["calls"] == 4


# ----------------------------------------------------------------------- clones


def test_clone_similarity_identical_renamed_and_different(tmp_path):
    source = (
        "def alpha(values):\n"
        "    total = 0\n"
        "    for value in values:\n"
        "        total += value * 2\n"
        "    return total\n"
    )
    copied = (
        '"""A module docstring."""\n'
        "# a comment\n"
        + source
    )
    renamed = source.replace("alpha", "beta").replace("values", "items").replace("total", "acc")
    left = tmp_path / "left.py"
    right = tmp_path / "right.py"
    other = tmp_path / "other.py"
    left.write_text(source, encoding="utf-8")
    right.write_text(copied, encoding="utf-8")
    other.write_text("def parse(text):\n    return text.split(',')\n", encoding="utf-8")
    assert clones.jaccard(clones.fingerprint_file(left), clones.fingerprint_file(right)) == 1.0
    assert 0.0 <= clones.jaccard(
        clones.fingerprint_file(left), clones.fingerprint_file(other)
    ) < 1.0
    renamed_path = tmp_path / "renamed.py"
    renamed_path.write_text(renamed, encoding="utf-8")
    similarity = clones.jaccard(
        clones.fingerprint_file(left), clones.fingerprint_file(renamed_path)
    )
    assert 0.0 <= similarity < 1.0


def test_clone_pairs_are_limited_to_same_task_or_domain(tmp_path):
    work_a = make_work(tmp_path, "a", {"pkg/a.py": "A = 1\n"})
    work_b = make_work(tmp_path, "b", {"pkg/a.py": "A = 1\n"})
    work_c = make_work(tmp_path, "c", {"pkg/a.py": "A = 2\n"})
    records = [
        {"run_id": "a", "task_id": "t1", "domain": "d", "condition": "S0", "rep": 1,
         "fingerprints": clones.fingerprint_work(work_a)},
        {"run_id": "b", "task_id": "t1", "domain": "d", "condition": "S2", "rep": 2,
         "fingerprints": clones.fingerprint_work(work_b)},
        {"run_id": "c", "task_id": "t2", "domain": "d", "condition": "S0", "rep": 1,
         "fingerprints": clones.fingerprint_work(work_c)},
        {"run_id": "x", "task_id": "t3", "domain": "other", "condition": "S0", "rep": 1,
         "fingerprints": set()},
    ]
    pairs = clones.compare_runs(records)
    kinds = {(pair["run_a"], pair["run_b"]): pair["kind"] for pair in pairs}
    assert kinds[("a", "b")] == "same_task"
    assert kinds[("a", "c")] == "same_domain"
    assert ("a", "x") not in kinds


# ----------------------------------------------------------------------- Wilson


def test_wilson_interval_known_values():
    assert collect_lib.wilson(0, 10) == pytest.approx((0.0, 0.277532), abs=1e-6)
    assert collect_lib.wilson(5, 10) == pytest.approx((0.236593, 0.763407), abs=1e-6)
    assert collect_lib.wilson(10, 10) == pytest.approx((0.722468, 1.0), abs=1e-6)
    assert collect_lib.wilson(0, 0) == (0.0, 0.0)


# ---------------------------------------------------------------------- collect


def test_collect_writes_deterministic_tables(tmp_path):
    hidden = {
        "hidden/tests/test_r.py::test_r01": marker_test(["R01"]),
        "hidden/tests/test_r.py::test_r02": marker_test(["R02"]),
        "hidden/tests/test_g.py::test_g1": marker_test(inv=["G1"]),
    }
    grade = grade_doc(hidden=hidden)
    plan = [
        {"id": "T1", "title": "one", "text": "Implement R01",
         "requirements": ["1"], "depends_on": []},
        {"id": "T2", "title": "two", "text": "Implement R02",
         "requirements": ["2"], "depends_on": ["T1"]},
    ]
    make_archive(
        tmp_path,
        f"{TASK}__A-GC__r1",
        manifest=manifest_doc(f"{TASK}__A-GC__r1", condition="A-GC", rep=1),
        grade=grade,
        audit=audit_doc(),
        files={"pkg/__init__.py": "A = 1\n",
               "plan/subtasks.json": json.dumps(plan)},
    )
    make_archive(
        tmp_path,
        f"{TASK}__S0__r1",
        manifest=manifest_doc(f"{TASK}__S0__r1", condition="S0", rep=1),
        grade=grade,
        audit=audit_doc(),
        files={"pkg/__init__.py": "A = 1\n"},
    )
    out_one = tmp_path / "out1"
    out_two = tmp_path / "out2"
    first = collect_lib.collect(tmp_path, out_one, tasks_root=tmp_path / "tasks")
    second = collect_lib.collect(tmp_path, out_two, tasks_root=tmp_path / "tasks")
    assert {key: value for key, value in first.items() if key != "out"} == {
        key: value for key, value in second.items() if key != "out"
    }
    for name in ("runs.csv", "requirements.csv", "clones.csv", "summary.md"):
        assert (out_one / name).is_file()
        assert (out_one / name).read_bytes() == (out_two / name).read_bytes()

    with (out_one / "runs.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["run_id"] for row in rows] == sorted(row["run_id"] for row in rows)
    assert len(rows) == 2
    assert "resolved" in rows[0]
    with (out_one / "requirements.csv").open(encoding="utf-8") as handle:
        requirement_rows = list(csv.DictReader(handle))
    assert {row["requirement"] for row in requirement_rows} == {"R01", "R02"}
    multi = [
        row for row in requirement_rows
        if row["condition"] == "A-GC" and row["requirement"] == "R01"
    ][0]
    assert multi["n_subtasks"] == "2"
    assert multi["cut_edges"] == "1"
    assert multi["subtask_index"] == "0"
    summary = (out_one / "summary.md").read_text(encoding="utf-8")
    assert "Wilson 95 % CI" in summary


def test_collect_sums_all_planner_attempts(tmp_path):
    first = make_archive(
        tmp_path,
        f"{TASK}__APLAN__r1",
        manifest=manifest_doc(f"{TASK}__APLAN__r1", condition="APLAN"),
        opus_lines=opus_lines(input_tokens=500, output_tokens=100),
    )
    second = make_archive(
        tmp_path,
        f"{TASK}__APLAN__r2",
        manifest=manifest_doc(f"{TASK}__APLAN__r2", condition="APLAN"),
        opus_lines=opus_lines(input_tokens=300, output_tokens=60),
    )
    make_archive(
        tmp_path,
        f"{TASK}__A-GC__r1",
        manifest=manifest_doc(f"{TASK}__A-GC__r1", condition="A-GC", rep=1),
        opus_lines=opus_lines(),
        grade=grade_doc(hidden={
            "hidden/tests/test_r.py::test_r01": marker_test(["R01"]),
            "hidden/tests/test_r.py::test_r02": marker_test(["R02"]),
        }),
        audit=audit_doc(),
    )
    out = tmp_path / "out"
    collect_lib.collect(tmp_path, out, tasks_root=tmp_path / "tasks")
    with (out / "runs.csv").open(encoding="utf-8") as handle:
        rows = {row["run_id"]: row for row in csv.DictReader(handle)}
    row = rows[f"{TASK}__A-GC__r1"]
    assert row["planner_attempts"] == "2"
    assert row["tokens_planner_input"] == "800"
    assert first.is_dir() and second.is_dir()
