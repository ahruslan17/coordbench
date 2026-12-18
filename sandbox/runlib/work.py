"""Build the run's work repository (E12.4 §1.3).

Only ``<task>/repo/`` is copied: ``hidden/``, ``meta.json`` and everything else
from the task directory stay outside the run. The result is one commit named
``task`` by ``CoordBench`` at a fixed date.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

AUTHOR = "CoordBench"
EMAIL = "coordbench@localhost"
DATE = "2000-01-01T00:00:00+00:00"
MESSAGE = "task"
SPEC = "spec.md"
SPEC_PREVIOUS = "spec_previous.md"
# E25: in the ticket context plan/ and spec.md stay in the work tree but never
# enter git history; the attachments are copied from the tree, not from a commit.
TICKET_EXCLUDES = ("/plan/", "/plan/spec/", "/plan/review/", "/spec.md")


class WorkError(RuntimeError):
    """The task directory cannot be turned into a run repository."""


def git_env() -> dict[str, str]:
    """Environment that pins author, committer, date and ignores host git config."""
    env = dict(os.environ)
    env.update(
        {
            "GIT_AUTHOR_NAME": AUTHOR,
            "GIT_AUTHOR_EMAIL": EMAIL,
            "GIT_COMMITTER_NAME": AUTHOR,
            "GIT_COMMITTER_EMAIL": EMAIL,
            "GIT_AUTHOR_DATE": DATE,
            "GIT_COMMITTER_DATE": DATE,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        }
    )
    return env


def git(work_dir: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(work_dir),
        capture_output=True,
        text=True,
        env=git_env(),
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()[:800]
        raise WorkError(f"git {args[0]} failed: {detail or proc.returncode}")
    return proc.stdout


def prepare(work_dir: Path, *, init: bool) -> None:
    """``git init`` when the task repository has no ``.git`` of its own."""
    if init:
        # --template=: no host hooks or templates leak into the new repository
        git(work_dir, "init", "-q", "-b", "main", "--template=")


def commit(work_dir: Path, message: str = MESSAGE) -> str:
    git(work_dir, "add", "-A", "-f")
    git(
        work_dir,
        "-c", "commit.gpgsign=false",
        "commit", "--quiet", "--no-verify", "-m", message,
    )
    return git(work_dir, "rev-parse", "HEAD").strip()


def build(task_dir: Path, work_dir: Path) -> dict:
    """Copy ``<task>/repo`` + spec into ``work_dir`` and commit it as ``task``.

    Returns ``{"task_type": 1|2, "commit": <sha>, "spec_previous": bool}``.
    A type-2 repository keeps its ``.git`` and the ``task`` commit is made on top.
    """
    task_dir = Path(task_dir)
    repo = task_dir / "repo"
    spec = task_dir / SPEC
    if not repo.is_dir():
        raise WorkError(f"no repo/ in the task directory: {repo}")
    if not spec.is_file():
        raise WorkError(f"no {SPEC} in the task directory: {spec}")

    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    previous = task_dir / SPEC_PREVIOUS
    had_git = (repo / ".git").exists()
    # copy only repo/: hidden/, meta.json and anything else never leave the task dir
    shutil.copytree(repo, work_dir, symlinks=True, dirs_exist_ok=True)
    shutil.copy2(spec, work_dir / SPEC)
    if previous.is_file():
        shutil.copy2(previous, work_dir / SPEC_PREVIOUS)

    prepare(work_dir, init=not had_git)
    commit(work_dir, MESSAGE)
    return {
        "task_type": 2 if previous.is_file() else 1,
        "commit": git(work_dir, "rev-parse", "HEAD").strip(),
        "spec_previous": previous.is_file(),
    }


def rebuild_code_only(work_dir: Path) -> str:
    """E25: replace ``work_dir``'s git repository by one root commit of the code.

    ``spec.md`` is deleted and ``plan/`` is kept in the tree but excluded via
    ``.git/info/exclude``: no commit, no object and therefore no clone carries
    the specification or the frozen plan. Returns the new root commit id.
    """
    work_dir = Path(work_dir)
    spec = work_dir / SPEC
    if spec.is_symlink() or spec.exists():
        spec.unlink()
    git_dir = work_dir / ".git"
    if git_dir.is_dir():
        shutil.rmtree(git_dir)
    elif git_dir.exists():
        git_dir.unlink()
    prepare(work_dir, init=True)
    info = work_dir / ".git" / "info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "exclude").write_text(
        "\n".join(TICKET_EXCLUDES) + "\n", encoding="utf-8"
    )
    # -f keeps files the project's own .gitignore may match, then plan/ is
    # dropped from the index again (the files stay on disk for attachments).
    git(work_dir, "add", "-A", "-f")
    if git(work_dir, "ls-files", "--", "plan").strip():
        git(work_dir, "rm", "-r", "--cached", "--quiet", "--", "plan")
    git(
        work_dir,
        "-c", "commit.gpgsign=false",
        "commit", "--quiet", "--no-verify", "-m", MESSAGE,
    )
    return git(work_dir, "rev-parse", "HEAD").strip()
