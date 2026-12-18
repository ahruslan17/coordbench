"""Versions, hashes and the run manifest (E12.4 §1.8).

The manifest is plain JSON with only facts the orchestrator can observe:
versions of the tools, the task hash, the egress list hashes, times, exit codes,
timeout flags and the secret-scan results.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Mapping
from pathlib import Path

VERSIONS = Path(__file__).resolve().parents[1] / "deepseek" / "image" / "VERSIONS.txt"
EGRESS_FILES = {
    "opus": Path(__file__).resolve().parents[1] / "opus" / "egress.txt",
    "deepseek": Path(__file__).resolve().parents[1] / "deepseek" / "egress.txt",
}


def sha256_file(path: Path) -> str | None:
    path = Path(path)
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def bwrap_version(runner=subprocess.run) -> str | None:
    """``bwrap --version`` (``bubblewrap 0.12.0``) or None when bwrap is missing."""
    try:
        proc = runner(["bwrap", "--version"], capture_output=True, text=True, check=False)
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return ((proc.stdout or proc.stderr) or "").strip() or None


def claude_version(claude_dir: str | Path) -> str | None:
    """Version directory name, e.g. ``2.1.325`` from ``/opt/claude-code/2.1.325``."""
    name = Path(claude_dir).name
    return name or None


def read_versions(path: Path = VERSIONS) -> dict[str, str]:
    """``key: value`` lines of ``VERSIONS.txt`` (nested sections ignored)."""
    path = Path(path)
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith(("#", " ")):
            continue
        key, sep, value = line.partition(":")
        if sep and value.strip():
            values[key.strip()] = value.strip()
    return values


def egress_hashes(files: Mapping[str, Path] = EGRESS_FILES) -> dict[str, dict[str, str | None]]:
    return {name: {"path": str(path), "sha256": sha256_file(path)} for name, path in files.items()}


def task_hash(task_dir: Path) -> str | None:
    """sha256 of ``<task>/meta.json``; None when the file is absent."""
    return sha256_file(Path(task_dir) / "meta.json")


def build(
    *,
    run_id: str,
    task_id: str,
    condition: str,
    rep: int,
    mode: str,
    task_meta_sha256: str | None,
    claude_code_version: str | None,
    bwrap_version_value: str | None,
    image: str,
    image_id: str | None,
    versions_sha256: str | None,
    egress: Mapping[str, Mapping[str, str | None]],
    started_at: str,
    ended_at: str,
    duration_s: float,
    timeout_s: float,
    executor_timeout_s: float,
    exit_codes: Mapping[str, int | None],
    timeouts: Mapping[str, bool],
    secret_scan: Mapping[str, object],
    state: Mapping[str, object],
    error: str | None = None,
) -> dict:
    """One JSON-serialisable manifest; key order is stable for diffs."""
    manifest: dict[str, object] = {
        "run_id": run_id,
        "task_id": task_id,
        "task_meta_sha256": task_meta_sha256,
        "condition": condition,
        "rep": int(rep),
        "mode": mode,
        "claude_code_version": claude_code_version,
        "bwrap_version": bwrap_version_value,
        "image": {
            "tag": image,
            "id": image_id,
            "versions_txt_sha256": versions_sha256,
        },
        "egress": {name: dict(values) for name, values in egress.items()},
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_s": round(float(duration_s), 3),
        "timeout_s": float(timeout_s),
        "executor_timeout_s": float(executor_timeout_s),
        "exit_codes": dict(exit_codes),
        "timeouts": dict(timeouts),
        "secret_scan": dict(secret_scan),
        "state": dict(state),
    }
    if error:
        manifest["error"] = error
    return manifest


def write(path: Path, payload: Mapping[str, object]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def read_json(path: Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def versions_sha256(path: Path = VERSIONS) -> str | None:
    return sha256_file(path)
