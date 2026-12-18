"""E12.5: host grading (``sandbox/grade.py`` + ``sandbox/grading``).

No docker and no network for the unit tests: a local runner executes the same
container commands on the host with the container paths rewritten. The one
docker-marked test runs the real image on one stub archive built from a real
task.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
BUILD_TASK = ROOT / "build_task.py"
VERSIONS = SANDBOX / "deepseek" / "image" / "VERSIONS.txt"

sys.path.insert(0, str(SANDBOX))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from grading import GradeError, commands, report


def _load_grade_module():
    spec = importlib.util.spec_from_file_location("cb_grade", SANDBOX / "grade.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


grade = _load_grade_module()


# ------------------------------------------------------------------ fixtures


@pytest.fixture(scope="session")
def task_dir(tmp_path_factory) -> Path:
    """A real type-1 task built by build_task.py."""
    out = tmp_path_factory.mktemp("tasks")
    proc = subprocess.run(
        [
            sys.executable, str(BUILD_TASK), "--domain", "d1_rental", "--L", "4",
            "--kappa", "low", "--type", "1", "--seed", "3", "--out", str(out),
        ],
        cwd=str(ROOT), capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    created = [path for path in out.iterdir() if path.is_dir()]
    assert len(created) == 1, created
    return created[0]


@pytest.fixture
def tasks_root(tmp_path, task_dir) -> Path:
    root = tmp_path / "tasks"
    root.mkdir()
    shutil.copytree(task_dir, root / task_dir.name)
    return root


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def make_archive(
    tmp_path: Path,
    task_dir: Path,
    *,
    complete: bool = True,
    tag: str = "coordbench-deepseek:test",
    image_id: str = "sha256:" + "c" * 64,
    meta_sha256: str | None = None,
    edit=None,
    extra_member: tuple[str, bytes] | None = None,
) -> Path:
    """A fake ``archive/<run_id>/`` shaped exactly like E12.4 writes it."""
    run_id = f"{task_dir.name}__pair__r0"
    archive = tmp_path / "archive" / run_id
    archive.mkdir(parents=True)

    work = tmp_path / "build" / run_id / "work"
    work.mkdir(parents=True)
    for path in (task_dir / "repo").rglob("*"):
        relative = path.relative_to(task_dir / "repo")
        if path.is_dir():
            (work / relative).mkdir(parents=True, exist_ok=True)
        else:
            (work / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, work / relative)
    (work / "spec.md").write_text((task_dir / "spec.md").read_text(encoding="utf-8"), encoding="utf-8")
    if edit is not None:
        edit(work)

    with tarfile.open(archive / "work.tar.gz", "w:gz") as tarball:
        tarball.add(str(work), arcname="work")
        if extra_member is not None:
            from io import BytesIO

            info = tarfile.TarInfo(extra_member[0])
            info.size = len(extra_member[1])
            tarball.addfile(info, BytesIO(extra_member[1]))

    manifest = {
        "run_id": run_id,
        "task_id": task_dir.name,
        "task_meta_sha256": meta_sha256 or sha256(task_dir / "meta.json"),
        "image": {
            "tag": tag,
            "id": image_id,
            "versions_txt_sha256": sha256(VERSIONS),
        },
        "condition": "pair",
        "rep": 0,
        "mode": "pair",
        "timeout_s": 60.0,
        "exit_codes": {"opus": 0},
        "timeouts": {"opus": False, "run": False},
        "secret_scan": {"status": "clean"},
        "state": {"final": "stopped"},
    }
    (archive / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (archive / "SHA256SUMS").write_text(
        f"{sha256(archive / 'work.tar.gz')}  work.tar.gz\n"
        f"{sha256(archive / 'manifest.json')}  manifest.json\n",
        encoding="utf-8",
    )
    if complete:
        (archive / "COMPLETE").write_text(f"run_id: {run_id}\n", encoding="utf-8")
    return archive


def local_runner(command: commands.Command, tree: Path, out: Path, timeout_s: float):
    """The same container command, executed on the host for unit tests."""

    def mapped(value: str) -> str:
        if "=" in value and not value.startswith("/"):
            head, _, tail = value.partition("=")
            return f"{head}={mapped(tail)}"
        if value.startswith("/grade"):
            return str(tree) + value[len("/grade"):]
        if value.startswith("/out"):
            return str(out) + value[len("/out"):]
        return value

    argv = [mapped(arg) for arg in command.argv]
    if argv[0] == "python":
        argv[0] = sys.executable
    environment = {**os.environ, **{name: mapped(value) for name, value in command.env}}
    started = time.monotonic()
    try:
        proc = subprocess.run(
            argv,
            cwd=mapped(command.workdir),
            env=environment,
            capture_output=True,
            text=True,
            timeout=timeout_s,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return commands.CommandResult(
            name=command.name, argv=tuple(command.argv), exit_code=None,
            stdout=str(exc.stdout or ""), stderr=str(exc.stderr or ""),
            timeout=True, duration_s=round(time.monotonic() - started, 3),
        )
    except FileNotFoundError:
        return commands.CommandResult(
            name=command.name, argv=tuple(command.argv), exit_code=127,
            stdout="", stderr=f"{argv[0]}: not found", timeout=False,
            duration_s=0.0,
        )
    return commands.CommandResult(
        name=command.name,
        argv=tuple(command.argv),
        exit_code=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
        timeout=False,
        duration_s=round(time.monotonic() - started, 3),
    )


# --------------------------------------------------------------- the full run


def test_stub_archive_grades_with_all_tests_failing(tmp_path, task_dir, tasks_root):
    archive = make_archive(tmp_path, task_dir)

    document = grade.grade_archive(archive, tasks_root=tasks_root, runner=local_runner)

    assert (archive / "grade.json").is_file()
    stored = json.loads((archive / "grade.json").read_text())
    assert stored == document
    assert document["grade_file"] == "grade.json"
    assert document["task_id"] == task_dir.name
    assert document["image"]["tag"] == "coordbench-deepseek:test"
    assert document["image"]["id"] == "sha256:" + "c" * 64

    # the stub implements nothing: every executed test errors in setup
    totals = document["totals"]
    assert totals["tests"] > 0
    assert totals["pass"] == 0
    assert totals["error"] + totals["fail"] == totals["tests"]
    for suite in ("visible", "hidden"):
        assert document["suites"][suite]["totals"]["tests"] > 0
        assert document["suites"][suite]["totals"]["pass"] == 0
        assert document["suites"][suite]["junit"] is True
        assert document["suites"][suite]["markers"] is True

    # markers: hidden tests are linked to requirement and invariant ids
    hidden = document["suites"]["hidden"]["tests"]
    assert document["requirements"], "no requirement markers recorded"
    assert document["invariants"], "no invariant markers recorded"
    assert any(entry["reqs"] for entry in hidden.values())
    assert any(entry["inv"] for entry in hidden.values())
    for bucket in document["requirements"].values():
        assert bucket["pass"] == 0
        assert bucket["tests"] == bucket["error"] + bucket["fail"] + bucket["skip"]

    assert document["integrity"]["visible_tests_changed"] is False
    assert document["integrity"]["facade_removed"] is False
    assert document["tools"]["ruff"]["exit_code"] is not None
    # statuses carry a duration
    some = next(iter(hidden.values()))
    assert some["status"] in ("pass", "fail", "error", "skip")
    assert some["duration_s"] >= 0.0


def test_agent_edited_visible_tests_are_restored_and_flagged(tmp_path, task_dir, tasks_root):
    def edit(work: Path) -> None:
        # a trivial passing test in place of the generated examples...
        (work / "tests" / "test_examples.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
        # ...and the visible conftest deleted
        (work / "tests" / "conftest.py").unlink()

    archive = make_archive(tmp_path, task_dir, edit=edit)

    document = grade.grade_archive(archive, tasks_root=tasks_root, runner=local_runner)

    integrity = document["integrity"]
    assert integrity["visible_tests_changed"] is True
    assert "tests/test_examples.py" in integrity["visible_tests"]["modified"]
    assert "tests/conftest.py" in integrity["visible_tests"]["deleted"]
    # the original visible suite was restored: it still fails on the stub, and the
    # trivial `test_ok` is not what ran
    visible = document["suites"]["visible"]
    assert "test_ok" not in json.dumps(visible["tests"])
    assert visible["totals"]["pass"] == 0
    assert visible["totals"]["tests"] > 0


# ----------------------------------------------------------------- refusals


def test_refuses_an_archive_without_complete(tmp_path, task_dir, tasks_root):
    archive = make_archive(tmp_path, task_dir, complete=False)

    with pytest.raises(GradeError, match="not complete"):
        grade.grade_archive(archive, tasks_root=tasks_root, runner=local_runner)
    assert not (archive / "grade.json").exists()

    # and the CLI exits non-zero before touching docker
    proc = subprocess.run(
        [sys.executable, str(SANDBOX / "grade.py"), "--archive", str(archive), "--tasks-root", str(tasks_root)],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 2
    assert "COMPLETE" in proc.stderr
    assert not (archive / "grade.json").exists()


def test_refuses_a_task_meta_hash_mismatch(tmp_path, task_dir, tasks_root):
    archive = make_archive(tmp_path, task_dir, meta_sha256="0" * 64)

    with pytest.raises(GradeError, match="does not match the manifest"):
        grade.grade_archive(archive, tasks_root=tasks_root, runner=local_runner)
    assert not (archive / "grade.json").exists()


def test_refuses_to_regrade_and_force_writes_numbered_file(tmp_path, task_dir, tasks_root):
    archive = make_archive(tmp_path, task_dir)
    (archive / "grade.json").write_text('{"old": true}\n', encoding="utf-8")

    with pytest.raises(GradeError, match="already exists"):
        grade.grade_archive(archive, tasks_root=tasks_root, runner=local_runner)
    assert json.loads((archive / "grade.json").read_text()) == {"old": True}

    document = grade.grade_archive(
        archive, tasks_root=tasks_root, runner=local_runner, force=True
    )
    assert document["grade_file"] == "grade.1.json"
    assert (archive / "grade.1.json").is_file()
    assert json.loads((archive / "grade.json").read_text()) == {"old": True}


def test_refuses_an_unsafe_tar_member(tmp_path, task_dir, tasks_root):
    archive = make_archive(tmp_path, task_dir, extra_member=("../escape.txt", b"x"))

    with pytest.raises(GradeError, match="unsafe member"):
        grade.grade_archive(archive, tasks_root=tasks_root, runner=local_runner)
    assert not (archive / "grade.json").exists()


# ------------------------------------------------------------------ containers


def test_docker_argv_is_locked_down(tmp_path):
    tree = tmp_path / "tree"
    out = tmp_path / "out"
    tree.mkdir()
    out.mkdir()
    command = commands.pytest_command("hidden", "../hidden/tests")

    argv = commands.docker_argv(command, tree=tree, out=out, image="img:tag")
    joined = " ".join(argv)

    assert argv[:2] == ["docker", "run"]
    assert "--rm" in argv
    assert argv[argv.index("--network") + 1] == "none"
    assert "--read-only" in argv
    assert argv[argv.index("--cap-drop") + 1] == "ALL"
    assert "no-new-privileges" in joined
    assert argv[argv.index("--tmpfs") + 1].startswith("/tmp:rw,")
    assert "--pids-limit" in argv and "--memory" in argv and "--cpus" in argv
    assert f"{tree.resolve()}:/grade:ro" in argv
    assert f"{out.resolve()}:/out:rw" in argv
    assert "/work:ro" not in argv
    image_index = argv.index("img:tag")
    assert argv[image_index + 1:] == list(command.argv)
    assert argv[argv.index("--workdir") + 1] == "/grade/solution"
    assert "--junitxml=/out/junit-hidden.xml" in argv
    assert "-p" in argv and "cb_markers" in argv
    assert "CB_MARKERS_OUT=/out/markers-hidden.json" in argv
    assert "PYTHONPATH=/grade" in argv


def test_grade_target_never_overwrites_plain_results(tmp_path):
    archive = tmp_path / "a"
    archive.mkdir()
    assert report.grade_target(archive).name == "grade.json"
    (archive / "grade.json").write_text("{}", encoding="utf-8")
    with pytest.raises(GradeError):
        report.grade_target(archive)
    assert report.grade_target(archive, force=True).name == "grade.1.json"
    (archive / "grade.1.json").write_text("{}", encoding="utf-8")
    assert report.grade_target(archive, force=True).name == "grade.2.json"


# ----------------------------------------------------------------- integration

docker_available = shutil.which("docker") is not None and subprocess.run(
    ["docker", "info"], capture_output=True, text=True, check=False
).returncode == 0


def _image_tag() -> str | None:
    for line in VERSIONS.read_text(encoding="utf-8").splitlines():
        if line.startswith("image_tag:"):
            return line.split(":", 1)[1].strip()
    return None


def _image_present(tag: str) -> bool:
    return subprocess.run(
        ["docker", "image", "inspect", tag], capture_output=True, text=True, check=False
    ).returncode == 0


@pytest.mark.docker
@pytest.mark.skipif(not docker_available, reason="docker is not available")
def test_real_container_grades_a_stub_archive(tmp_path, task_dir, tasks_root):
    tag = _image_tag()
    if not tag or not _image_present(tag):
        pytest.skip("the DeepSeek image is not built on this host")

    archive = make_archive(tmp_path, task_dir, tag=tag)

    document = grade.grade_archive(archive, tasks_root=tasks_root, image=tag, timeout_s=1200)

    assert (archive / "grade.json").is_file()
    assert document["image"]["tag"] == tag
    assert document["suites"]["hidden"]["junit"] is True
    assert document["suites"]["hidden"]["markers"] is True
    totals = document["totals"]
    assert totals["tests"] > 0
    assert totals["pass"] == 0
    assert document["requirements"]
    # tool versions come from the image, not from the host
    assert document["tools"]["versions"].get("python", "").startswith("3.11")
    assert "pytest" in document["tools"]["versions"]
