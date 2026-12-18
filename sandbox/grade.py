#!/usr/bin/env python3
"""E12.5: grade one archived run with hidden tests in an offline container.

``python sandbox/grade.py --archive <coordbench-runs>/archive/<run_id>``
``        [--tasks-root <repo>/tasks_out] [--image <id>] [--force]``

The hostd hook calls exactly this CLI (``hostd._run_grade``). The archive must
be ``COMPLETE``; a second grading writes ``grade.<n>.json`` and only with
``--force``. The task comes from ``manifest.task_id`` and its ``meta.json`` must
match the hash recorded in the manifest.

Everything the container sees is built in a host temp directory:

    <tree>/solution/  the agent's files, visible tests restored from the task
    <tree>/hidden/    the task's hidden tests, task.json and formulas.py
    <tree>/cb_markers.py

The container runs with ``--network none``, a read-only root, read-only binds of
that tree, only ``/out`` writable, no capabilities, limits and a 20 minute
budget. Two pytest invocations (visible, hidden) plus ruff and mypy on the
solution package are recorded; results never gate. The visible/hidden statuses
and the requirement/invariant ids from the markers go to ``grade.json``.

Python 3.11+ standard library only (pytest lives in the image).
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path

from grading import GradeError, commands, report, tree

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TASKS_ROOT = ROOT / "tasks_out"
DEFAULT_TIMEOUT_S = 20 * 60.0
PLUGIN_SOURCE = Path(__file__).resolve().parent / "grading" / "cb_markers.py"


def _missing(command: commands.Command, reason: str) -> commands.CommandResult:
    return commands.CommandResult(
        name=command.name,
        argv=tuple(command.argv),
        exit_code=None,
        stdout="",
        stderr=reason,
        timeout=True,
        duration_s=0.0,
    )


def build_commands(packages: list[str]) -> tuple[list[commands.Command], dict[str, dict | None]]:
    """The commands for one grading run and the placeholder tool results."""
    planned = [
        commands.versions_command(),
        commands.pytest_command("visible", "tests"),
        # The hidden tree sits next to solution/, so pytest still runs with the
        # solution root as cwd and `import <package>` keeps working.
        commands.pytest_command("hidden", "../hidden/tests"),
    ]
    tools: dict[str, dict | None] = {"ruff": None, "mypy": None}
    if packages:
        planned.append(commands.tool_command("ruff", ["ruff", "check", "--no-cache", *packages]))
        planned.append(
            commands.tool_command(
                "mypy", ["mypy", "--cache-dir=/tmp/mypy-cache", *packages]
            )
        )
    else:
        reason = "no package directory found in the solution"
        tools = {
            "ruff": {"skipped": reason},
            "mypy": {"skipped": reason},
        }
    return planned, tools


def grade_archive(
    archive: Path,
    *,
    tasks_root: Path | None = None,
    image: str | None = None,
    force: bool = False,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    runner: commands.CommandRunner | None = None,
    plugin_source: Path = PLUGIN_SOURCE,
    keep_tree: bool = False,
) -> dict:
    """Grade one archive and write ``grade.json``; return the document."""
    archive = Path(archive)
    tasks_root = Path(tasks_root) if tasks_root is not None else DEFAULT_TASKS_ROOT

    tree.require_complete(archive)
    target = report.grade_target(archive, force=force)
    manifest = tree.load_manifest(archive)
    tree.verify_work_tarball(archive)

    task_dir = tasks_root / str(manifest["task_id"])
    if not task_dir.is_dir():
        raise GradeError(f"task directory does not exist: {task_dir}")
    meta_sha256 = tree.sha256_file(task_dir / "meta.json")
    if meta_sha256 is None:
        raise GradeError(f"task has no meta.json: {task_dir}")
    if meta_sha256 != manifest.get("task_meta_sha256"):
        raise GradeError(
            f"task meta.json does not match the manifest: {meta_sha256} != "
            f"{manifest.get('task_meta_sha256')}"
        )

    image_block = manifest.get("image") or {}
    chosen_image = image or image_block.get("tag") or image_block.get("id")
    if not chosen_image:
        raise GradeError("manifest records no image; pass --image")

    workdir = Path(tempfile.mkdtemp(prefix=f"cb-grade-{manifest['task_id']}-"))
    try:
        work, skipped_links = tree.unpack_work(archive, workdir / "unpack")
        built = tree.prepare_tree(work, task_dir, workdir / "tree", plugin_source)
        integrity = tree.check_integrity(work, task_dir)

        out = workdir / "out"
        out.mkdir(parents=True)
        solution = built["solution"]
        planned, tool_results = build_commands(tree.packages(solution))

        selected = runner or commands.docker_runner(chosen_image)
        deadline = time.monotonic() + max(float(timeout_s), 0.0)
        results: dict[str, commands.CommandResult] = {}
        for command in planned:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                results[command.name] = _missing(command, "grading timeout exhausted")
                continue
            results[command.name] = selected(command, built["solution"].parent, out, remaining)

        suites = {
            "visible": report.suite_report(results["visible"], out, "visible"),
            "hidden": report.suite_report(results["hidden"], out, "hidden"),
        }
        versions = results.get("versions")
        versions_text = ((versions.stdout if versions else "") + (versions.stderr if versions else "")).strip()
        if "ruff" in results:
            tool_results["ruff"] = results["ruff"].to_dict()
        if "mypy" in results:
            tool_results["mypy"] = results["mypy"].to_dict()

        document = report.build(
            manifest=manifest,
            archive=archive,
            task_dir=task_dir,
            image=chosen_image,
            task_meta_sha256=meta_sha256,
            integrity=integrity,
            suites=suites,
            tool_versions=report.parse_versions(versions_text),
            tool_results=tool_results,
            versions_raw=versions_text,
            grade_file=target.name,
            skipped_files=[*built["skipped_files"], *skipped_links],
        )
        report.write_atomic(target, document)
        if keep_tree:
            print(f"grade: grading tree kept at {workdir}", file=sys.stderr)
        return document
    finally:
        if not keep_tree:
            shutil.rmtree(workdir, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="grade.py",
        description="Grade one COMPLETE run archive with hidden tests in an offline container.",
    )
    parser.add_argument("--archive", required=True, help="archive/<run_id> directory")
    parser.add_argument(
        "--tasks-root",
        default=str(DEFAULT_TASKS_ROOT),
        help="tasks_out/ directory holding <task_id>/ (default: next to build_task.py)",
    )
    parser.add_argument("--image", default=None, help="image id/tag (default: the manifest value)")
    parser.add_argument(
        "--force",
        action="store_true",
        help="grade again over existing results; writes grade.<n>.json",
    )
    parser.add_argument(
        "--timeout-s",
        type=float,
        default=DEFAULT_TIMEOUT_S,
        help="total budget for all container commands (default: 1200)",
    )
    parser.add_argument(
        "--keep-tree",
        action="store_true",
        help="keep the host grading tree for debugging (it is removed by default)",
    )
    args = parser.parse_args(argv)

    try:
        document = grade_archive(
            Path(args.archive),
            tasks_root=Path(args.tasks_root),
            image=args.image,
            force=args.force,
            timeout_s=args.timeout_s,
            keep_tree=args.keep_tree,
        )
    except GradeError as exc:
        print(f"grade: {exc}", file=sys.stderr)
        return 2
    totals = document.get("totals") or {}
    print(
        f"grade: {document.get('run_id')} -> {document.get('grade_file')} "
        f"tests={totals.get('tests', 0)} pass={totals.get('pass', 0)} "
        f"fail={totals.get('fail', 0)} error={totals.get('error', 0)} "
        f"skip={totals.get('skip', 0)}"
    )
    incomplete = [
        name for name in ("visible", "hidden")
        if not document["suites"][name]["junit"]
        or document["suites"][name]["command"]["timeout"]
    ]
    if incomplete:
        print(f"grade: incomplete suites: {', '.join(incomplete)}", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
