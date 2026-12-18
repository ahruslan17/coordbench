"""Paths of one run: ``<runs-root>/live/<run_id>`` and ``<runs-root>/archive/<run_id>``."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

SEPARATOR = "__"
LIVE = "live"
ARCHIVE = "archive"
SUBDIRS = ("control", "work", "ds", "logs")
BUS_SUBDIRS = ("outbox", "inbox", "sent", "failed")


class LayoutError(RuntimeError):
    """The run directory cannot be created or is already there."""


def run_id_for(task_id: str, condition: str, rep: int) -> str:
    """``<task_id>__<condition>__r<k>`` (E12.4 §1.1)."""
    task = str(task_id).strip()
    cond = str(condition).strip()
    if not task or not cond:
        raise LayoutError("task_id and condition must not be empty")
    return f"{task}{SEPARATOR}{cond}{SEPARATOR}r{int(rep)}"


@dataclass(frozen=True)
class Layout:
    """Every host path of one run; ``create`` refuses an existing run."""

    runs_root: Path
    run_id: str

    @property
    def live(self) -> Path:
        return Path(self.runs_root) / LIVE / self.run_id

    @property
    def archive(self) -> Path:
        return Path(self.runs_root) / ARCHIVE / self.run_id

    @property
    def control(self) -> Path:
        return self.live / "control"

    @property
    def work(self) -> Path:
        return self.live / "work"

    @property
    def bus(self) -> Path:
        return self.live / "bus"

    @property
    def ds(self) -> Path:
        return self.live / "ds"

    @property
    def logs(self) -> Path:
        return self.live / "logs"

    def exists(self) -> bool:
        return self.live.exists() or self.archive.exists()

    def create(self) -> None:
        """Create the empty live tree (E12.4 §1.2); refuse a collision (§1.1)."""
        if self.live.exists():
            raise LayoutError(f"live run already exists: {self.live}")
        if self.archive.exists():
            raise LayoutError(f"archived run already exists: {self.archive}")
        for name in SUBDIRS:
            (self.live / name).mkdir(parents=True, exist_ok=True)
        for name in BUS_SUBDIRS:
            (self.bus / name).mkdir(parents=True, exist_ok=True)

    def delete_live(self) -> None:
        """Remove ``live/<run_id>`` after a successful archive (§1.9)."""
        if self.live.exists():
            shutil.rmtree(self.live)

    def archive_ready(self) -> bool:
        return (self.archive / "COMPLETE").is_file()
