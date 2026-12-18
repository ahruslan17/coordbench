"""Secret scan of run files and git objects (E12.4 §1.7, §2a).

The scanned value is only ever a local variable: it is never written to the run
tree, the manifest or a log line.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

REDACTED = "<REDACTED>"
SKIP_DIRS = {".git"}
CHUNK = 1 << 20


def _needle(value: str) -> bytes:
    data = str(value).encode("utf-8")
    if not data:
        raise ValueError("empty secret value")
    return data


def find_in_file(path: Path, needle: bytes) -> bool:
    """True when ``path`` contains ``needle``; read in chunks, never whole files."""
    tail = b""
    overlap = len(needle) - 1
    with Path(path).open("rb") as source:
        while True:
            chunk = source.read(CHUNK)
            if not chunk:
                return False
            window = tail + chunk
            if needle in window:
                return True
            tail = window[-overlap:] if overlap > 0 else b""


def find_in_tree(root: Path, needle: str, *, skip_dirs: Iterable[str] = SKIP_DIRS) -> list[str]:
    """Relative paths of regular files under ``root`` containing ``needle``."""
    value = _needle(needle)
    root = Path(root)
    hits: list[str] = []
    if not root.is_dir():
        return hits
    skip = set(skip_dirs)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(name for name in dirnames if name not in skip)
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.is_symlink() or not path.is_file():
                continue
            if find_in_file(path, value):
                hits.append(path.relative_to(root).as_posix())
    return hits


def find_in_git(repo: Path, needle: str) -> bool:
    """True when any git object of ``repo`` contains ``needle`` (incl. packfiles).

    ``git cat-file --batch-all-objects --batch`` streams every object, so the scan
    also covers blobs that are not checked out and unreachable objects.
    """
    value = _needle(needle)
    repo = Path(repo)
    if not (repo / ".git").exists():
        return False
    overlap = len(value) - 1
    try:
        process = subprocess.Popen(
            ["git", "-C", str(repo), "cat-file", "--batch-all-objects", "--batch"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
        )
    except OSError:
        return False
    assert process.stdout is not None
    tail = b""
    try:
        while True:
            chunk = process.stdout.read(CHUNK)
            if not chunk:
                return False
            window = tail + chunk
            if value in window:
                process.kill()
                return True
            tail = window[-overlap:] if overlap > 0 else b""
    finally:
        process.stdout.close()
        process.wait()


def scan(
    roots: Mapping[str, Path],
    needle: str,
    *,
    git_repos: Sequence[Path] = (),
) -> dict:
    """Scan named trees plus their git objects.

    Returns ``{"hits": {"<name>/<rel>": ...}, "git_hits": [<path>], "leak": bool}``.
    """
    _needle(needle)  # validate even when there is nothing to scan
    hits: list[str] = []
    for name, root in roots.items():
        for rel in find_in_tree(Path(root), needle):
            hits.append(f"{name}/{rel}")
    git_hits = [str(repo) for repo in git_repos if find_in_git(Path(repo), needle)]
    return {"hits": sorted(hits), "git_hits": sorted(git_hits), "leak": bool(hits or git_hits)}


def redact_file(path: Path, needle: bytes) -> bool:
    """Replace ``needle`` with ``<REDACTED>`` in one text file; True when changed."""
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError:
        return False
    if needle not in data:
        return False
    try:
        path.write_bytes(data.replace(needle, REDACTED.encode("utf-8")))
    except OSError:
        return False
    return True


def redact(
    roots: Mapping[str, Path],
    needle: str,
    *,
    skip_dirs: Iterable[str] = SKIP_DIRS,
) -> list[str]:
    """Redact plain files under the named roots; returns ``<name>/<rel>`` paths."""
    value = _needle(needle)
    skip = set(skip_dirs)
    changed: list[str] = []
    for name, root in roots.items():
        root = Path(root)
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(entry for entry in dirnames if entry not in skip)
            for filename in sorted(filenames):
                path = Path(dirpath) / filename
                if path.is_symlink() or not path.is_file():
                    continue
                if redact_file(path, value):
                    changed.append(f"{name}/{path.relative_to(root).as_posix()}")
    return changed
