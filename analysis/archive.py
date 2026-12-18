"""Shared reading of one archived run (E15).

An archive is the directory ``<runs-root>/archive/<run_id>`` written by
``sandbox/runlib/archive.py`` plus the bus channel added by ``sandbox/run.py``.
This module only knows the documented layout: ``COMPLETE``, ``manifest.json``,
``grade.json``, ``audit.json``, ``work.tar.gz`` and ``bus/``.
"""

from __future__ import annotations

import json
import tarfile
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

COMPLETE = "COMPLETE"
MANIFEST = "manifest.json"
GRADE = "grade.json"
AUDIT = "audit.json"
WORK_TARBALL = "work.tar.gz"
BUS = "bus"

PLANNER_CONDITIONS = ("APLAN", "APLAN-FINE")


class ArchiveError(RuntimeError):
    """An archive cannot be read."""


def read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def is_complete(archive: Path) -> bool:
    return (Path(archive) / COMPLETE).is_file()


def archive_dirs(runs_root: Path) -> list[Path]:
    """Completed archives under ``runs_root/archive``, sorted by run id."""
    root = Path(runs_root) / "archive"
    if not root.is_dir():
        return []
    return sorted(
        (path for path in root.iterdir() if path.is_dir() and is_complete(path)),
        key=lambda path: path.name,
    )


def load_manifest(archive: Path) -> dict[str, Any]:
    return read_json(Path(archive) / MANIFEST)


def load_grade(archive: Path) -> dict[str, Any]:
    return read_json(Path(archive) / GRADE)


def load_audit(archive: Path) -> dict[str, Any]:
    return read_json(Path(archive) / AUDIT)


def find_meta(archive: Path, task_id: str, tasks_root: Path | None = None) -> dict[str, Any]:
    """The task's ``meta.json`` if the caller can reach the task tree.

    E15 needs ``meta.json`` for the selected requirements, invariants, coupling
    edges and the type-2 base set. Archives do not carry it, so the collector
    accepts ``--tasks-root`` and otherwise tries the conventional locations.
    A missing file degrades to ``{}``; the caller then falls back to the grade
    document.
    """
    archive = Path(archive)
    candidates: list[Path] = []
    if tasks_root is not None:
        candidates.append(Path(tasks_root) / task_id / "meta.json")
    candidates.extend(
        [
            archive / "meta.json",
            archive.parent.parent / "tasks_out" / task_id / "meta.json",
            archive.parent.parent.parent / "tasks_out" / task_id / "meta.json",
        ]
    )
    for path in candidates:
        if path.is_file():
            return read_json(path)
    return {}


@contextmanager
def extracted_work(archive: Path) -> Iterator[Path]:
    """Yield the ``work/`` tree of ``work.tar.gz`` in a temporary directory."""
    tarball = Path(archive) / WORK_TARBALL
    if not tarball.is_file():
        raise ArchiveError(f"archive has no {WORK_TARBALL}: {archive}")
    with tempfile.TemporaryDirectory(prefix=f"cb-analysis-{Path(archive).name}-") as name:
        target = Path(name)
        try:
            with tarfile.open(tarball, "r:gz") as handle:
                try:
                    handle.extractall(target, filter="data")
                except TypeError:  # Python without extraction filters
                    handle.extractall(target)
        except (OSError, tarfile.TarError) as exc:
            raise ArchiveError(f"cannot unpack {tarball}: {exc}") from exc
        work = target / "work"
        if not work.is_dir():
            raise ArchiveError(f"{tarball} has no work/ member")
        yield work


def condition_is_planner(condition: str) -> bool:
    return str(condition or "").strip().upper() in PLANNER_CONDITIONS


def condition_is_a_run(condition: str) -> bool:
    """Mode-A execution condition, including ``A-D@s4`` style levels."""
    value = str(condition or "").strip().upper()
    return value.startswith("A-")


def condition_is_solo(condition: str, mode: str = "") -> bool:
    value = str(condition or "").strip().upper()
    if str(mode or "").strip().lower() == "solo":
        return True
    return value in ("S0", "S2") or value.startswith("S0") or value.startswith("S2")
