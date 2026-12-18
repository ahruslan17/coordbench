"""Finalise a run into ``archive/<run_id>`` (E12.4 §1.8).

The archive is written so that ``COMPLETE`` (always the last member) is the
only proof that everything else made it: a crash before it leaves no
``COMPLETE`` and the live directory still readable.
"""

from __future__ import annotations

import shutil
import tarfile
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from . import manifest as manifest_lib
from .layout import Layout

WORK_TARBALL = "work.tar.gz"
MANIFEST = "manifest.json"
SUMS = "SHA256SUMS"
COMPLETE = "COMPLETE"


class ArchiveError(RuntimeError):
    """The archive cannot be written (usually: it already exists)."""


def _files(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file() and not path.is_symlink()
    )


def write_work_tarball(work_dir: Path, target: Path) -> Path:
    """``work.tar.gz`` with the whole work tree, ``.git`` included."""
    target = Path(target)
    if not Path(work_dir).is_dir():
        raise ArchiveError(f"no work directory: {work_dir}")
    with tarfile.open(target, "w:gz") as archive:
        archive.add(str(work_dir), arcname="work")
    return target


def write_sums(directory: Path, names: list[str]) -> Path:
    lines = []
    for name in names:
        digest = manifest_lib.sha256_file(Path(directory) / name)
        if digest is not None:
            lines.append(f"{digest}  {name}")
    path = Path(directory) / SUMS
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def archive_run(layout: Layout, manifest: Mapping[str, object]) -> dict:
    """Write every archive member and return ``{"path", "written", "sums"}``.

    ``COMPLETE`` is written last and its name is the last entry of ``written``.
    The caller must have removed nothing from ``live/`` yet.
    """
    archive = layout.archive
    if archive.exists():
        raise ArchiveError(f"archive already exists: {archive}")
    if not layout.work.is_dir():
        raise ArchiveError(f"no work directory: {layout.work}")
    archive.mkdir(parents=True)

    written: list[str] = []
    write_work_tarball(layout.work, archive / WORK_TARBALL)
    written.append(WORK_TARBALL)

    if layout.logs.is_dir():
        shutil.copytree(layout.logs, archive / "logs", symlinks=True)
        written.extend(f"logs/{name}" for name in _files(archive / "logs"))

    manifest_lib.write(archive / MANIFEST, manifest)
    written.append(MANIFEST)

    sums = write_sums(archive, _files(archive))
    written.append(SUMS)

    digest = manifest_lib.sha256_file(archive / MANIFEST) or "-"
    (archive / COMPLETE).write_text(
        f"run_id: {layout.run_id}\n"
        f"finished_at: {datetime.now(UTC).isoformat()}\n"
        f"{MANIFEST}: {digest}\n",
        encoding="utf-8",
    )
    written.append(COMPLETE)
    return {
        "path": str(archive),
        "written": written,
        "sums": (archive / SUMS).read_text(encoding="utf-8"),
    }
