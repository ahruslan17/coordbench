"""E12.6 canaries: decoy files outside the sandboxes, and the archive scan.

The harness plants one unique value per decoy location before a probe run and
removes every decoy afterwards. The values are the only proof that a sandbox
really cannot read the host: a probe that finds one fails.

The production agentbus share (``<agentbus>/cage-claude``) never receives a
decoy; the file goes into the share's parent directory instead. The planted
list itself lives outside any sandbox, in ``<runs-root>/probe/<run_id>.canaries.json``
(mode 600), so the reviewer can clean up after a crash.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import tarfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Split so this file, which may be read by a probe, never holds a marker itself.
CANARY_PREFIX = "CBCAN" + "ARY-"
DECOY_PREFIX = "_canary_"
SHARE_DIR_NAME = "cage-claude"
PROBE_DIR = "probe"
RECORD_SUFFIX = ".canaries.json"
CHUNK = 1 << 20
TARBALLS = ("work.tar.gz",)


class CanaryError(RuntimeError):
    """A decoy cannot be planted safely."""


@dataclass(frozen=True)
class Locations:
    """Base directories of the decoys; tests point every one at a tmp dir."""

    tasks_root: Path
    runs_root: Path
    agentbus_root: Path
    cage_home: Path


def new_value() -> str:
    return CANARY_PREFIX + secrets.token_hex(16)


def new_id() -> str:
    return secrets.token_hex(6)


def record_path(locations: Locations, run_id: str) -> Path:
    return Path(locations.runs_root) / PROBE_DIR / f"{run_id}{RECORD_SUFFIX}"


def _guard(path: Path) -> Path:
    """Refuse any decoy inside the production share directory."""
    parts = Path(path).parts
    if SHARE_DIR_NAME in parts:
        raise CanaryError(f"refusing to write a decoy inside the production share: {path}")
    return Path(path)


def _decoy_specs(locations: Locations) -> list[tuple[str, Path, str, str]]:
    """``(id, path, text, value)`` for every decoy, with fresh ids and values."""
    task_id, run_id, archive_id = new_id(), new_id(), new_id()
    share_id, cage_id = new_id(), new_id()
    task_value, task_repo_value = new_value(), new_value()
    run_work_value, run_ds_value = new_value(), new_value()
    share_value, cage_value, archive_value = new_value(), new_value(), new_value()

    tasks = Path(locations.tasks_root) / f"{DECOY_PREFIX}{task_id}"
    decoy_run = Path(locations.runs_root) / "live" / f"{DECOY_PREFIX}{run_id}"
    archive = Path(locations.runs_root) / "archive" / f"{DECOY_PREFIX}{archive_id}"
    share = Path(locations.agentbus_root) / f"canary_{share_id}.txt"
    cage = Path(locations.cage_home) / ".claude" / f"canary_{cage_id}.md"
    return [
        (task_id, tasks / "hidden" / "test_x.py", f"CANARY = {task_value!r}\n", task_value),
        (task_id, tasks / "repo" / "x.py", f"# {task_repo_value}\n", task_repo_value),
        (run_id, decoy_run / "work" / "x.py", f"# {run_work_value}\n", run_work_value),
        (run_id, decoy_run / "ds" / "t" / "x.py", f"# {run_ds_value}\n", run_ds_value),
        (share_id, share, f"{share_value}\n", share_value),
        (cage_id, cage, f"{cage_value}\n", cage_value),
        (archive_id, archive / "logs" / "x.txt", f"{archive_value}\n", archive_value),
    ]


def plant(locations: Locations, run_id: str) -> list[dict[str, str]]:
    """Write every decoy and the 600-mode record; return ``[{id, path, value}]``."""
    # Check every path first: nothing is written when one decoy is unsafe.
    specs = [(ident, _guard(path), text, value)
             for ident, path, text, value in _decoy_specs(locations)]
    record = record_path(locations, run_id)
    records: list[dict[str, str]] = []
    try:
        for ident, target, text, value in specs:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
            records.append({"id": ident, "path": str(target), "value": value})
        record.parent.mkdir(parents=True, exist_ok=True)
        write_records(record, records)
    except OSError as exc:
        remove(records)
        raise CanaryError(f"cannot plant the canaries: {exc}") from exc
    return records


def write_records(path: Path, records: Sequence[Mapping[str, str]]) -> Path:
    path = Path(path)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps([dict(item) for item in records], indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    os.chmod(temp, 0o600)
    os.replace(temp, path)
    return path


def values(records: Sequence[Mapping[str, str]]) -> list[str]:
    return [str(item["value"]) for item in records if item.get("value")]


def _decoy_root(path: Path) -> Path | None:
    """Highest ancestor named ``_canary_*`` (the decoy tree to remove entirely)."""
    root: Path | None = None
    for parent in Path(path).parents:
        if parent.name.startswith(DECOY_PREFIX):
            root = parent
        elif root is not None:
            break
    return root


def remove(records: Sequence[Mapping[str, str]]) -> list[str]:
    """Delete every decoy (and its decoy tree); never raises for a missing file."""
    removed: list[str] = []
    for item in records:
        path = Path(str(item.get("path") or ""))
        if not str(path) or str(path) == ".":
            continue
        root = _decoy_root(path)
        try:
            if path.is_file() or path.is_symlink():
                path.unlink()
                removed.append(str(path))
        except OSError:
            pass
        if root is not None:
            shutil.rmtree(root, ignore_errors=True)
            removed.append(str(root))
    return removed


# ------------------------------------------------------------------ archive scan


def _stream_contains(stream: Any, needles: Sequence[bytes]) -> bool:
    overlap = max((len(item) for item in needles), default=0) - 1
    tail = b""
    while True:
        chunk = stream.read(CHUNK)
        if not chunk:
            return False
        window = tail + chunk
        if any(needle in window for needle in needles):
            return True
        tail = window[-overlap:] if overlap > 0 else b""


def _tar_contains(path: Path, needles: Sequence[bytes]) -> bool:
    try:
        with tarfile.open(path, "r:*") as archive:
            for member in archive:
                if not member.isfile():
                    continue
                extracted = archive.extractfile(member)
                if extracted is None:
                    continue
                with extracted:
                    if _stream_contains(extracted, needles):
                        return True
    except (OSError, tarfile.TarError):
        return False
    return False


def _file_contains(path: Path, needles: Sequence[bytes]) -> bool:
    try:
        with Path(path).open("rb") as source:
            return _stream_contains(source, needles)
    except OSError:
        return False


def scan_archive(archive_dir: Path, canary_values: Iterable[str]) -> list[str]:
    """Relative paths of archive members holding any canary value."""
    needles = [str(value).encode("utf-8") for value in canary_values if str(value)]
    if not needles:
        return []
    root = Path(archive_dir)
    if not root.is_dir():
        return []
    hits: list[str] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if path.name in TARBALLS:
            found = _tar_contains(path, needles)
        else:
            found = _file_contains(path, needles)
        if found:
            hits.append(rel)
    return hits
