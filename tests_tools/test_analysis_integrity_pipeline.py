"""E24: integrity of design-v2 pipeline runs uses the DeepSeek key scan.

A pipeline run has no Claude token, so ``run.py`` writes
``secret_scan = {"token": {"scanned": false}, "key_leak": <hostd>,
"status": "not_scanned"}``.  The token check does not apply there; the DeepSeek
``key_leak`` flag decides.  Every other mode keeps the old behaviour, where
``status == "not_scanned"`` is itself a hit.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analysis import metrics  # noqa: E402

TASK = "d1_rental-L16-mid-T1-s2"
RUN_ID = f"{TASK}__G1-M1__r1"


# ------------------------------------------------------------------- fixtures


def marker_test(reqs: list[str] | None = None, inv: list[str] | None = None) -> dict:
    return {
        "status": "pass",
        "reqs": list(reqs or []),
        "inv": list(inv or []),
        "absent": [],
        "duration_s": 0.0,
    }


def grade_doc(*, canary: bool = False) -> dict:
    hidden = {"hidden/tests/test_r.py::test_r01": marker_test(["R01"], ["G1"])}
    visible = {"tests/test_examples.py::test_one": marker_test()}
    totals = {"tests": 1, "pass": 1, "fail": 0, "error": 0, "skip": 0}
    return {
        "integrity": {
            "visible_tests_changed": False,
            "facade_removed": False,
            "visible_tests": {"modified": [], "deleted": []},
            "facade_removed_files": [],
        },
        "suites": {
            "hidden": {"totals": totals, "tests": hidden},
            "visible": {"totals": totals, "tests": visible},
        },
        "canary": canary,
    }


def meta_doc() -> dict:
    return {
        "task_id": TASK,
        "domain": "d1_rental",
        "type": 1,
        "seed": 2,
        "L": 16,
        "kappa": "mid",
        "requirements": ["R01"],
        "invariants": ["G1"],
        "edges": [],
    }


def pipeline_manifest(
    *,
    key_leak: object = False,
    in_state: bool = True,
    in_scan: bool = True,
    canary: bool = False,
) -> dict:
    scan: dict = {
        "token": {"scanned": False},
        "status": "not_scanned",
    }
    if in_scan:
        scan["key_leak"] = key_leak
    state: dict = {"final": "stopped", "timeout": False}
    if in_state:
        state["key_leak"] = key_leak
    return {
        "run_id": RUN_ID,
        "task_id": TASK,
        "condition": "G1-M1",
        "rep": 1,
        "mode": "pipeline",
        "secret_scan": scan,
        "state": state,
        "timeouts": {"run": False},
        "canary": canary,
    }


def write_archive(base: Path, manifest: dict, grade: dict) -> Path:
    archive = base / "archive" / str(manifest["run_id"])
    archive.mkdir(parents=True)
    (archive / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (archive / "grade.json").write_text(json.dumps(grade), encoding="utf-8")
    (archive / "COMPLETE").write_text(f"run_id: {manifest['run_id']}\n", encoding="utf-8")
    return archive


# ------------------------------------------------------------------ key scan


def test_pipeline_key_scan_clean_is_integrity_ok():
    ok, reasons = metrics._integrity(grade_doc(), pipeline_manifest(key_leak=False))
    assert ok is True
    assert reasons == []


def test_pipeline_key_leak_is_canary_or_secret_hit():
    ok, reasons = metrics._integrity(grade_doc(), pipeline_manifest(key_leak=True))
    assert ok is False
    assert reasons == ["canary_or_secret_hit"]


def test_pipeline_key_leak_missing_everywhere_is_key_not_scanned():
    manifest = pipeline_manifest(in_state=False, in_scan=False)
    ok, reasons = metrics._integrity(grade_doc(), manifest)
    assert ok is False
    assert reasons == ["key_not_scanned"]


def test_pipeline_key_leak_null_everywhere_is_key_not_scanned():
    manifest = pipeline_manifest(key_leak=None)
    ok, reasons = metrics._integrity(grade_doc(), manifest)
    assert ok is False
    assert reasons == ["key_not_scanned"]


def test_pipeline_key_leak_from_state_when_secret_scan_has_none():
    clean = pipeline_manifest(key_leak=False, in_scan=False)
    ok, reasons = metrics._integrity(grade_doc(), clean)
    assert ok is True
    assert reasons == []

    leaking = pipeline_manifest(key_leak=True, in_scan=False)
    ok, reasons = metrics._integrity(grade_doc(), leaking)
    assert ok is False
    assert reasons == ["canary_or_secret_hit"]


def test_pipeline_canary_still_fails_with_clean_key_scan():
    ok, reasons = metrics._integrity(grade_doc(canary=True), pipeline_manifest())
    assert ok is False
    assert reasons == ["canary_or_secret_hit"]

    manifest = pipeline_manifest(canary=True)
    ok, reasons = metrics._integrity(grade_doc(), manifest)
    assert ok is False
    assert reasons == ["canary_or_secret_hit"]


# ------------------------------------------------------------- other modes


def test_pair_mode_not_scanned_still_fails_as_before():
    manifest = pipeline_manifest(key_leak=False)
    manifest["mode"] = "pair"
    ok, reasons = metrics._integrity(grade_doc(), manifest)
    assert ok is False
    assert reasons == ["canary_or_secret_hit"]


def test_manifest_without_mode_keeps_old_behaviour():
    manifest = pipeline_manifest(key_leak=False)
    manifest.pop("mode")
    ok, reasons = metrics._integrity(grade_doc(), manifest)
    assert ok is False
    assert reasons == ["canary_or_secret_hit"]


# ------------------------------------------------------------------ end to end


def test_compute_run_pipeline_key_scan_resolves(tmp_path):
    archive = write_archive(tmp_path, pipeline_manifest(), grade_doc())
    run = metrics.compute_run(
        archive, work=None, meta=meta_doc(), tokens={}
    )["run"]
    assert run["integrity_ok"] is True
    assert run["integrity_reasons"] == []
    assert run["resolved"] is True


def test_compute_run_pair_not_scanned_stays_unresolved(tmp_path):
    manifest = pipeline_manifest()
    manifest["mode"] = "pair"
    archive = write_archive(tmp_path, manifest, grade_doc())
    run = metrics.compute_run(
        archive, work=None, meta=meta_doc(), tokens={}
    )["run"]
    assert run["integrity_ok"] is False
    assert run["integrity_reasons"] == ["canary_or_secret_hit"]
    assert run["resolved"] is False
