"""Turn container output into ``grade.json`` (E12.5).

Statuses come from the junit XML pytest writes; the requirement/invariant ids
come from the ``cb_markers`` plugin side file. Nothing here runs anything.
"""

from __future__ import annotations

import json
import os
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path

from . import GradeError

STATUSES = ("pass", "fail", "error", "skip")
GRADE_JSON = "grade.json"


# ------------------------------------------------------------------- file I/O


def write_atomic(path: Path, payload: Mapping[str, object]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(dict(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp, path)
    return path


def grade_target(archive: Path, *, force: bool = False) -> Path:
    """``grade.json``; never regrade over results unless ``--force``."""
    archive = Path(archive)
    plain = archive / GRADE_JSON
    if not plain.exists():
        return plain
    if not force:
        raise GradeError(f"{plain} already exists; refusing to regrade (use --force)")
    index = 1
    while (archive / f"grade.{index}.json").exists():
        index += 1
    return archive / f"grade.{index}.json"


def load_markers(out: Path, suite: str) -> dict | None:
    path = Path(out) / f"markers-{suite}.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


# ---------------------------------------------------------------------- junit


def _status(case: ET.Element) -> str:
    if case.find("error") is not None:
        return "error"
    if case.find("failure") is not None:
        return "fail"
    if case.find("skipped") is not None:
        return "skip"
    return "pass"


def junit_tests(path: Path) -> dict[str, dict]:
    """``nodeid -> {status, duration_s}`` from a pytest junit XML file."""
    path = Path(path)
    if not path.is_file():
        return {}
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as exc:
        raise GradeError(f"cannot read {path}: {exc}") from exc
    tests: dict[str, dict] = {}
    for case in root.iter("testcase"):
        try:
            duration = float(case.get("time") or 0.0)
        except ValueError:
            duration = 0.0
        classname = case.get("classname") or ""
        name = case.get("name") or ""
        tests[f"{classname}::{name}"] = {
            "classname": classname,
            "name": name,
            "status": _status(case),
            "duration_s": round(duration, 6),
        }
    return tests


def _dotted(nodeid: str) -> tuple[str, str]:
    path_part, *rest = nodeid.split("::")
    module = path_part.removesuffix(".py")
    dotted = module.replace("/", ".").lstrip(".")
    if len(rest) > 1:
        dotted = f"{dotted}.{'.'.join(rest[:-1])}"
    return dotted, (rest[-1] if rest else "")


def _match_nodeid(classname: str, name: str, known: Iterable[str]) -> str:
    for nodeid in known:
        dotted, test = _dotted(nodeid)
        if dotted == classname and test == name:
            return nodeid
    return f"{classname.replace('.', '/')}::{name}"


# --------------------------------------------------------------------- suites


def _empty_totals() -> dict[str, int]:
    return {status: 0 for status in STATUSES}


def _count(tests: Mapping[str, Mapping]) -> dict[str, int]:
    totals = _empty_totals()
    totals["tests"] = 0
    for entry in tests.values():
        status = entry.get("status")
        totals["tests"] += 1
        if status in STATUSES:
            totals[status] += 1
        else:
            totals["error"] += 1
    return totals


def suite_report(result, out: Path, suite: str) -> dict:
    """One suite: statuses of executed tests plus their marker ids."""
    markers = load_markers(out, suite)
    known = list((markers or {}).get("nodeids") or {})
    marker_entries = (markers or {}).get("nodeids") or {}
    raw = junit_tests(Path(out) / f"junit-{suite}.xml")

    tests: dict[str, dict] = {}
    for case in raw.values():
        nodeid = _match_nodeid(case["classname"], case["name"], known)
        marker = marker_entries.get(nodeid) or {}
        tests[nodeid] = {
            "status": case["status"],
            "duration_s": case["duration_s"],
            "reqs": list(marker.get("reqs") or []),
            "inv": list(marker.get("inv") or []),
            "absent": list(marker.get("absent") or []),
        }
    for nodeid, marker in marker_entries.items():
        if nodeid in tests:
            continue
        tests[nodeid] = {
            "status": "unknown",
            "duration_s": float(marker.get("duration_s") or 0.0),
            "reqs": list(marker.get("reqs") or []),
            "inv": list(marker.get("inv") or []),
            "absent": list(marker.get("absent") or []),
        }
    return {
        "command": result.to_dict(),
        "junit": (Path(out) / f"junit-{suite}.xml").is_file(),
        "markers": markers is not None,
        "collected": int((markers or {}).get("collected") or 0),
        "totals": _count(tests),
        "tests": tests,
    }


def _per_ids(suites: Mapping[str, Mapping], attribute: str) -> dict[str, dict[str, int]]:
    totals: dict[str, dict[str, int]] = {}
    for suite in suites.values():
        for entry in (suite.get("tests") or {}).values():
            for identifier in entry.get(attribute) or []:
                bucket = totals.setdefault(identifier, _empty_totals())
                status = entry.get("status")
                bucket["tests"] = bucket.get("tests", 0) + 1
                if status in STATUSES:
                    bucket[status] += 1
                else:
                    bucket["error"] += 1
    return dict(sorted(totals.items()))


def total(suites: Mapping[str, Mapping]) -> dict[str, int]:
    merged = _empty_totals()
    merged["tests"] = 0
    for suite in suites.values():
        for status in STATUSES:
            merged[status] += int((suite.get("totals") or {}).get(status) or 0)
        merged["tests"] += int((suite.get("totals") or {}).get("tests") or 0)
    return merged


# --------------------------------------------------------------------- report


def parse_versions(text: str) -> dict[str, str]:
    """``python --version`` etc. output, one line per tool."""
    found: dict[str, str] = {}
    for line in (text or "").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[0] in ("Python", "pytest", "ruff", "mypy"):
            found[parts[0].lower() if parts[0] != "Python" else "python"] = parts[1]
    return found


def build(
    *,
    manifest: Mapping,
    archive: Path,
    task_dir: Path,
    image: str,
    task_meta_sha256: str,
    integrity: Mapping,
    suites: Mapping[str, Mapping],
    tool_versions: Mapping[str, str],
    tool_results: Mapping[str, Mapping | None],
    versions_raw: str,
    grade_file: str = GRADE_JSON,
    skipped_files: Iterable[str] = (),
) -> dict:
    """The full ``grade.json`` document; key order is stable for diffs."""
    image_block = dict(manifest.get("image") or {})
    return {
        "run_id": manifest.get("run_id") or Path(archive).name,
        "task_id": manifest.get("task_id"),
        "archive": str(Path(archive).name),
        "grade_file": grade_file,
        "graded_at": datetime.now(UTC).isoformat(),
        "image": {
            "tag": image,
            "id": image_block.get("id"),
            "recorded_tag": image_block.get("tag"),
            "recorded_id": image_block.get("id"),
            "versions_txt_sha256": image_block.get("versions_txt_sha256"),
        },
        "task": {
            "path": str(Path(task_dir).name),
            "meta_sha256": task_meta_sha256,
            "manifest_meta_sha256": manifest.get("task_meta_sha256"),
        },
        "integrity": dict(integrity),
        "suites": {name: dict(suite) for name, suite in suites.items()},
        "totals": total(suites),
        "requirements": _per_ids(suites, "reqs"),
        "invariants": _per_ids(suites, "inv"),
        "tools": {
            "versions": dict(sorted(tool_versions.items())),
            "versions_raw": versions_raw,
            "ruff": tool_results.get("ruff"),
            "mypy": tool_results.get("mypy"),
        },
        "skipped_files": sorted(skipped_files),
    }
