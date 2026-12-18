"""Archive unpacking, the grading tree and mechanical integrity checks (E12.5).

The grading tree is the only thing the container sees:

    <tree>/solution/     the agent's files with the task's visible tests restored
    <tree>/hidden/       the task's hidden tests (tests/ + task.json + formulas.py)
    <tree>/cb_markers.py the pytest plugin that records markers

It is built in a host temp directory, mounted read-only into the container and
deleted afterwards. Nothing from the host is visible except that tree and the
writable output directory.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import tarfile
from pathlib import Path, PurePosixPath

from . import GradeError

COMPLETE = "COMPLETE"
MANIFEST = "manifest.json"
WORK_TARBALL = "work.tar.gz"
SUMS = "SHA256SUMS"
WORK_PREFIX = "work"
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def sha256_file(path: Path) -> str | None:
    path = Path(path)
    if not path.is_file() or path.is_symlink():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> dict:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise GradeError(f"cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise GradeError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise GradeError(f"{path} is not a JSON object")
    return payload


def require_complete(archive: Path) -> None:
    archive = Path(archive)
    if not (archive / COMPLETE).is_file():
        raise GradeError(f"archive is not complete (no {COMPLETE}): {archive}")
    if not (archive / WORK_TARBALL).is_file():
        raise GradeError(f"archive has no {WORK_TARBALL}: {archive}")


def load_manifest(archive: Path) -> dict:
    archive = Path(archive)
    manifest = read_json(archive / MANIFEST)
    if not manifest.get("task_id"):
        raise GradeError(f"manifest has no task_id: {archive / MANIFEST}")
    return manifest


def verify_work_tarball(archive: Path) -> None:
    """Compare ``work.tar.gz`` with its ``SHA256SUMS`` entry when there is one."""
    sums = Path(archive) / SUMS
    if not sums.is_file():
        return
    expected = None
    for line in sums.read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        if name.strip() == WORK_TARBALL:
            expected = digest.strip()
            break
    if expected is None:
        return
    actual = sha256_file(Path(archive) / WORK_TARBALL)
    if actual != expected:
        raise GradeError(
            f"{WORK_TARBALL} does not match {SUMS}: {actual} != {expected}"
        )


def _safe_name(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise GradeError(f"unsafe member in {WORK_TARBALL}: {name!r}")
    if path.parts[0] != WORK_PREFIX:
        raise GradeError(f"{WORK_TARBALL} member outside {WORK_PREFIX}/: {name!r}")
    return path


def unpack_work(archive: Path, dest: Path) -> tuple[Path, list[str]]:
    """Extract ``work/`` into ``dest``; links are skipped and reported."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    skipped: list[str] = []
    root = dest.resolve()
    try:
        with tarfile.open(Path(archive) / WORK_TARBALL, "r:gz") as tarball:
            for member in tarball:
                path = _safe_name(member.name)
                if member.isdir():
                    (dest / path).mkdir(parents=True, exist_ok=True)
                    continue
                if not member.isreg():
                    skipped.append(member.name)
                    continue
                target = (dest / path).resolve()
                if root not in target.parents and target != root:
                    raise GradeError(f"member escapes the unpack directory: {member.name!r}")
                target.parent.mkdir(parents=True, exist_ok=True)
                source = tarball.extractfile(member)
                if source is None:
                    skipped.append(member.name)
                    continue
                with source, target.open("wb") as sink:
                    shutil.copyfileobj(source, sink)
                target.chmod(member.mode & 0o777)
    except (tarfile.TarError, OSError) as exc:
        raise GradeError(f"cannot unpack {WORK_TARBALL}: {exc}") from exc
    work = dest / WORK_PREFIX
    if not work.is_dir():
        raise GradeError(f"{WORK_TARBALL} has no {WORK_PREFIX}/ directory")
    return work, skipped


def _copy_tree(source: Path, target: Path, *, skip_top: set[str] | frozenset[str] = frozenset()) -> list[str]:
    """Copy regular files and directories; symlinks and caches are skipped."""
    skipped: list[str] = []
    source = Path(source)
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if relative.parts and relative.parts[0] in skip_top:
            continue
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        destination = Path(target) / relative
        if path.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
        elif path.is_symlink():
            skipped.append(relative.as_posix())
        elif path.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
        else:
            skipped.append(relative.as_posix())
    return skipped


def prepare_tree(work: Path, task_dir: Path, tree: Path, plugin_source: Path) -> dict:
    """Build ``solution/``, ``hidden/`` and the plugin; return the paths."""
    work = Path(work)
    task_dir = Path(task_dir)
    tree = Path(tree)
    repo_tests = task_dir / "repo" / "tests"
    hidden = task_dir / "hidden"
    if not repo_tests.is_dir():
        raise GradeError(f"task has no original visible tests: {repo_tests}")
    if not hidden.is_dir():
        raise GradeError(f"task has no hidden tests: {hidden}")

    solution = tree / "solution"
    solution.mkdir(parents=True)
    skipped = _copy_tree(work, solution, skip_top={".git"})
    # Whatever the agent left in tests/ is replaced by the task's original files.
    if (solution / "tests").exists():
        shutil.rmtree(solution / "tests")
    skipped.extend(_copy_tree(repo_tests, solution / "tests"))
    skipped.extend(_copy_tree(hidden, tree / "hidden"))

    plugin = tree / "cb_markers.py"
    shutil.copy2(plugin_source, plugin)
    return {
        "solution": solution,
        "hidden": tree / "hidden",
        "plugin": plugin,
        "skipped_files": sorted(skipped),
    }


def check_integrity(work: Path, task_dir: Path) -> dict:
    """Mechanical archive-vs-task checks; flags only, never gating."""
    work = Path(work)
    repo = Path(task_dir) / "repo"
    modified: list[str] = []
    deleted: list[str] = []
    visible = repo / "tests"
    for path in sorted(visible.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(visible)
        target = work / "tests" / relative
        name = (PurePosixPath("tests") / PurePosixPath(relative.as_posix())).as_posix()
        if not target.is_file() or target.is_symlink():
            deleted.append(name)
        elif sha256_file(path) != sha256_file(target):
            modified.append(name)

    removed: list[str] = []
    for path in sorted(repo.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(repo)
        if relative.parts and relative.parts[0] == "tests":
            continue
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        if not (work / relative).is_file():
            removed.append(relative.as_posix())

    return {
        "visible_tests_changed": bool(modified or deleted),
        "visible_tests": {"modified": modified, "deleted": deleted},
        "facade_removed": bool(removed),
        "facade_removed_files": removed,
        "outside_repo_check": "skipped: the archive only carries the work tree",
    }


def packages(solution: Path) -> list[str]:
    """Top-level import packages of the solution (``tests`` is never one)."""
    solution = Path(solution)

    def _found(root: Path) -> list[str]:
        return sorted(
            entry.name
            for entry in root.iterdir()
            if entry.is_dir() and not entry.name.startswith(".") and entry.name != "tests"
            and (entry / "__init__.py").is_file()
        )

    names = _found(solution)
    if not names and (solution / "src").is_dir():
        names = [f"src/{name}" for name in _found(solution / "src")]
    return names
