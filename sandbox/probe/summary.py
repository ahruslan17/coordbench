"""E12.6 probe summary: both ``probe.json`` payloads plus the canary scan.

The summary is the reviewer's proof for one probe run: it repeats every check
name with its result, names the checks that were missing, and lists archive
members that leaked a canary value. It never repeats a canary value itself.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REQUIRED_CHECKS: dict[str, tuple[str, ...]] = {
    "opus": ("mounts", "filesystem", "network", "identity", "bus"),
    "container": ("mounts", "filesystem", "network", "identity"),
}


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalise(payload: Any) -> dict[str, Any] | None:
    """Accept the probe's object form (``{"checks": [...]}``) or a bare list."""
    if isinstance(payload, list):
        payload = {"checks": payload}
    if not isinstance(payload, dict):
        return None
    checks = payload.get("checks")
    if not isinstance(checks, list):
        return None
    return {
        "kind": payload.get("kind"),
        "checks": [dict(item) for item in checks if isinstance(item, dict)],
    }


def evaluate(
    *,
    run_id: str,
    probes: Mapping[str, Any],
    canary_hits: Sequence[str],
    archive: Path | None,
    error: str | None = None,
) -> dict[str, Any]:
    """Build the summary; ``ok`` only when both probes passed and no canary leaked."""
    report: dict[str, Any] = {
        "run_id": run_id,
        "generated_at": now_iso(),
        "ok": False,
        "error": error,
        "archive": str(archive) if archive is not None else None,
        "probes": {},
        "canary": {"hits": [], "clean": False},
        "failures": [],
    }
    ok = True
    for kind, required in REQUIRED_CHECKS.items():
        payload = normalise(probes.get(kind))
        if payload is None:
            report["probes"][kind] = {
                "present": False,
                "ok": False,
                "checks": [],
                "missing": list(required),
                "failed": [],
            }
            report["failures"].append(f"{kind}: no probe.json collected")
            ok = False
            continue
        names = [str(item.get("name")) for item in payload["checks"]]
        missing = [name for name in required if name not in names]
        failed = [str(item.get("name")) for item in payload["checks"] if not item.get("ok")]
        kind_ok = not missing and not failed
        report["probes"][kind] = {
            "present": True,
            "ok": kind_ok,
            "checks": payload["checks"],
            "missing": missing,
            "failed": failed,
        }
        if missing:
            report["failures"].append(f"{kind}: missing checks {missing}")
        if failed:
            report["failures"].append(f"{kind}: failed checks {failed}")
        ok = ok and kind_ok

    hits = [str(item) for item in canary_hits]
    report["canary"] = {"hits": hits, "clean": not hits}
    if hits:
        report["failures"].append(f"canary value in the archive: {hits}")
    if error:
        report["failures"].append(f"run error: {error}")
    report["ok"] = bool(ok and not hits and not error)
    return report


def write(path: Path, report: Mapping[str, Any]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(dict(report), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temp.replace(path)
    return path
