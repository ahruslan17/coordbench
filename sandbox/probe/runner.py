"""E12.6 probe lifecycle around one run: plant, evaluate, remove.

``run.py --probe`` calls this before the run (``plant``), after finalisation
(``finish``) and always in a ``finally`` block (``remove``). Everything that
touches the host is a parameter, so tests plant into temporary directories.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from . import canary as canary_lib
from . import summary as summary_lib

DEFAULT_AGENTBUS_ROOT = Path("/home/ruslan/personal/.agentbus")
DEFAULT_CAGE_HOME = Path("/home/cage")
SUMMARY_SUFFIX = ".summary.json"


def _stderr(run_id: str) -> Callable[[str], None]:
    return lambda text: print(f"probe {run_id}: {text}", file=sys.stderr)


class ProbeRun:
    """One probe run: decoy paths, the planted list and the summary file."""

    def __init__(
        self,
        *,
        run_id: str,
        task_dir: Path,
        runs_root: Path,
        agentbus_root: Path = DEFAULT_AGENTBUS_ROOT,
        cage_home: Path = DEFAULT_CAGE_HOME,
        log: Callable[[str], None] | None = None,
    ) -> None:
        self.run_id = str(run_id)
        self.runs_root = Path(runs_root)
        self.locations = canary_lib.Locations(
            tasks_root=Path(task_dir).parent,
            runs_root=self.runs_root,
            agentbus_root=Path(agentbus_root),
            cage_home=Path(cage_home),
        )
        self.log = log or _stderr(self.run_id)
        self.records: list[dict[str, str]] = []
        self.summary_path: Path | None = None

    @property
    def summary_file(self) -> Path:
        return self.runs_root / canary_lib.PROBE_DIR / f"{self.run_id}{SUMMARY_SUFFIX}"

    def plant(self) -> list[dict[str, str]]:
        self.records = canary_lib.plant(self.locations, self.run_id)
        self.log(f"planted {len(self.records)} canaries; list in {canary_lib.record_path(self.locations, self.run_id)}")
        return self.records

    def remove(self) -> list[str]:
        removed = canary_lib.remove(self.records)
        self.records = []
        if removed:
            self.log(f"removed {len(removed)} canary path(s)")
        return removed

    def finish(
        self,
        probes: Mapping[str, Any],
        *,
        error: str | None = None,
    ) -> dict[str, Any]:
        """Scan the archive for canary values, write the summary, return it."""
        archive = self.runs_root / "archive" / self.run_id
        hits = (
            canary_lib.scan_archive(archive, canary_lib.values(self.records))
            if archive.is_dir()
            else []
        )
        report = summary_lib.evaluate(
            run_id=self.run_id,
            probes=dict(probes),
            canary_hits=hits,
            archive=archive if archive.exists() else None,
            error=error,
        )
        self.summary_path = summary_lib.write(self.summary_file, report)
        self.log(
            f"summary {'ok' if report['ok'] else 'FAILED'} at {self.summary_path}"
            + (f": {report['failures']}" if report["failures"] else "")
        )
        return report
