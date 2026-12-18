"""Commands for the grading container and the ``docker run`` that carries them (E12.5).

Every command is described once with container paths (``/grade``, ``/out``) and
then wrapped in a locked-down ``docker run``: no network, read-only root, the
grading tree read-only, only ``/out`` writable, no capabilities, limits and a
host-side timeout. Tests replace the runner with a local one; the argv builder
itself is pure.
"""

from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import GradeError

TREE_MOUNT = "/grade"
OUT_MOUNT = "/out"
SOLUTION_DIR = "/grade/solution"
PLUGIN = "cb_markers"
PYTEST = ("python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", PLUGIN)

CPUS = "2"
MEMORY = "2g"
PIDS = "512"
OUTPUT_LIMIT = 4000


@dataclass(frozen=True)
class Command:
    """One command inside the grading container (paths are container paths)."""

    name: str
    workdir: str
    argv: tuple[str, ...]
    env: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class CommandResult:
    """What one command did; serialisable for ``grade.json``."""

    name: str
    argv: tuple[str, ...]
    exit_code: int | None
    stdout: str
    stderr: str
    timeout: bool
    duration_s: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "argv": list(self.argv),
            "exit_code": self.exit_code,
            "timeout": self.timeout,
            "duration_s": self.duration_s,
            "stdout": _tail(self.stdout),
            "stderr": _tail(self.stderr),
        }


def _tail(text: str) -> str:
    text = text or ""
    if len(text) <= OUTPUT_LIMIT:
        return text
    return "..." + text[-OUTPUT_LIMIT:]


def pytest_command(suite: str, target: str) -> Command:
    """Visible or hidden suite; junit and marker output go to ``/out``."""
    if suite not in ("visible", "hidden"):
        raise GradeError(f"unknown suite {suite!r}")
    return Command(
        name=suite,
        workdir=SOLUTION_DIR,
        argv=(
            *PYTEST,
            f"--junitxml={OUT_MOUNT}/junit-{suite}.xml",
            target,
        ),
        env=(
            ("PYTHONDONTWRITEBYTECODE", "1"),
            ("PYTHONPATH", TREE_MOUNT),
            ("CB_MARKERS_OUT", f"{OUT_MOUNT}/markers-{suite}.json"),
        ),
    )


def tool_command(name: str, argv: Sequence[str]) -> Command:
    """ruff/mypy run on the solution package; never gating."""
    return Command(
        name=name,
        workdir=SOLUTION_DIR,
        argv=tuple(argv),
        env=(("PYTHONDONTWRITEBYTECODE", "1"),),
    )


def versions_command() -> Command:
    """Tool versions as the image reports them (recorded, not trusted blindly)."""
    script = "python --version; pytest --version; ruff --version; mypy --version"
    return Command(
        name="versions",
        workdir=SOLUTION_DIR,
        argv=("sh", "-c", script),
        env=(("PYTHONDONTWRITEBYTECODE", "1"),),
    )


def docker_argv(
    command: Command,
    *,
    tree: Path,
    out: Path,
    image: str,
    user: str | None = None,
    cpus: str = CPUS,
    memory: str = MEMORY,
    pids: str = PIDS,
) -> list[str]:
    """Full ``docker run --rm`` argv for one command; pure, testable."""
    if not image:
        raise GradeError("image is required")
    tree = Path(tree).resolve()
    out = Path(out).resolve()
    for path, flag in ((tree, "grading tree"), (out, "output")):
        if not path.is_dir():
            raise GradeError(f"{flag} directory does not exist: {path}")
    env_flags = [item for name, value in command.env for item in ("-e", f"{name}={value}")]
    return [
        "docker", "run", "--rm", "--init",
        "--network", "none",
        "--read-only",
        "--tmpfs", "/tmp:rw,size=256m,mode=1777",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--user", user or f"{os.getuid()}:{os.getgid()}",
        "--cpus", str(cpus),
        "--memory", str(memory),
        "--pids-limit", str(pids),
        "-e", "HOME=/tmp",
        "-v", f"{tree}:{TREE_MOUNT}:ro",
        "-v", f"{out}:{OUT_MOUNT}:rw",
        "--workdir", command.workdir,
        *env_flags,
        image,
        *command.argv,
    ]


CommandRunner = Callable[[Command, Path, Path, float], CommandResult]


def run_docker(
    command: Command,
    tree: Path,
    out: Path,
    timeout_s: float,
    *,
    image: str,
    user: str | None = None,
    cpus: str = CPUS,
    memory: str = MEMORY,
    pids: str = PIDS,
    executor: Callable[..., Any] = subprocess.run,
) -> CommandResult:
    """Run one command in a fresh locked-down container."""
    argv = docker_argv(
        command, tree=tree, out=out, image=image, user=user, cpus=cpus, memory=memory, pids=pids
    )
    started = time.monotonic()
    try:
        proc = executor(
            argv,
            capture_output=True,
            text=True,
            timeout=max(timeout_s, 0.001),
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return CommandResult(
            name=command.name,
            argv=tuple(command.argv),
            exit_code=None,
            stdout=_text(exc.stdout),
            stderr=_text(exc.stderr),
            timeout=True,
            duration_s=round(time.monotonic() - started, 3),
        )
    except OSError as exc:
        raise GradeError(f"cannot run docker for {command.name}: {exc}") from exc
    return CommandResult(
        name=command.name,
        argv=tuple(command.argv),
        exit_code=proc.returncode,
        stdout=proc.stdout or "",
        stderr=proc.stderr or "",
        timeout=False,
        duration_s=round(time.monotonic() - started, 3),
    )


def docker_runner(
    image: str,
    *,
    user: str | None = None,
    cpus: str = CPUS,
    memory: str = MEMORY,
    pids: str = PIDS,
    executor: Callable[..., Any] = subprocess.run,
) -> CommandRunner:
    """Bind the image and limits once; return a ``CommandRunner``."""

    def runner(command: Command, tree: Path, out: Path, timeout_s: float) -> CommandResult:
        return run_docker(
            command, tree, out, timeout_s,
            image=image, user=user, cpus=cpus, memory=memory, pids=pids, executor=executor,
        )

    return runner


def _text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value
