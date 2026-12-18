"""E12.4: run orchestrator (``sandbox/run.py`` + ``sandbox/runlib``), archive,
secret scan and the host-daemon additions.

No bwrap, no docker, no network, no model: the Opus side is a fake module and a
small thread plays the host daemon by writing ``control/state.json``. The one
real task directory is built with ``build_task.py``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
BUILD_TASK = ROOT / "build_task.py"
INSTALL_CAGE = SANDBOX / "install_cage.sh"
TOKEN = "sk-ant-oat01-E12-4-FAKE-TOKEN-0123456789abcdef"
KEY = "oc_sk_e12_4_fake_deepseek_key_0123456789"

sys.path.insert(0, str(SANDBOX))
sys.path.insert(0, str(SANDBOX / "bus"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import hostd  # noqa: E402
from runlib import archive as archive_lib  # noqa: E402
from runlib import layout as layout_lib  # noqa: E402
from runlib import manifest as manifest_lib  # noqa: E402
from runlib import secrets  # noqa: E402
from runlib import work as work_lib  # noqa: E402
from test_sandbox_bus import FakeContainer, daemon, make_run, state_of, tick  # noqa: E402


def _load_run_module():
    spec = importlib.util.spec_from_file_location("cb_run", SANDBOX / "run.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


run = _load_run_module()


# ----------------------------------------------------------------------- git


def git(*args: str, cwd: Path, env: dict | None = None) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(cwd), capture_output=True, text=True,
        env={**os.environ, **(env or {})}, check=False,
    )
    assert proc.returncode == 0, f"git {args}: {proc.stderr}"
    return proc.stdout


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------- fixtures


@pytest.fixture(scope="session")
def task_dir(tmp_path_factory) -> Path:
    """A real type-1 task built by build_task.py (repo/ + spec.md + hidden/ + meta.json)."""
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


class FakeOpus:
    """`sandbox/opus/opus_sandbox.py` without bwrap, sudo or network."""

    HOME_ROOT: Path
    META_ROOT: Path
    DEFAULT_HOSTS = ["api.anthropic.com"]
    DEFAULT_SETTINGS = {"permissions": {"defaultMode": "acceptEdits"}}

    def __init__(self, root: Path) -> None:
        self.HOME_ROOT = Path(root) / "home"
        self.META_ROOT = Path(root) / "meta"
        self.calls: list[dict] = []
        self.fail: Exception | None = None

    def egress_check_ok(self) -> bool:
        return True

    def hosts_for(self, names) -> str:
        return "160.79.104.10 api.anthropic.com\n"

    def write_run_files(self, directory, *, hosts_text: str = "", **_kwargs) -> dict:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "hosts").write_text(hosts_text, encoding="utf-8")
        return {"hosts": str(directory / "hosts")}

    def prepare_home(self, home_dir, token_file, settings, *, own=None) -> dict:
        home = Path(home_dir)
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / "settings.json").write_text(
            json.dumps(dict(settings)), encoding="utf-8"
        )
        return {"CLAUDE_CODE_OAUTH_TOKEN": Path(token_file).read_text().strip()}

    def make_config(self, run_dir, *, env, command, claude_dir, meta=None):
        self.calls.append({"run_dir": Path(run_dir), "command": list(command), "env": dict(env)})
        return {"run_dir": Path(run_dir), "command": list(command)}

    def read_token(self, token_file) -> str:
        return Path(token_file).read_text().strip()

    def run(self, cfg, timeout_s) -> dict:
        if self.fail is not None:
            raise self.fail
        return {"exit_code": 0, "timeout": False, "duration_s": 0.01}

    def collect(self, home_dir, logs_dir, *, meta_dir=None) -> Path:
        target = Path(logs_dir) / "opus"
        target.mkdir(parents=True, exist_ok=True)
        (target / "session.jsonl").write_text('{"type": "text"}\n', encoding="utf-8")
        shutil.rmtree(home_dir, ignore_errors=True)
        return target


class HostStub(threading.Thread):
    """Writes ``control/state.json`` the way ``hostd.py`` would."""

    def __init__(self, control: Path, *, mode: str = "pair", image_id: str = "sha256:img",
                 versions_sha256: str = "a" * 64, key_leak: bool = False) -> None:
        super().__init__(daemon=True)
        self.control = Path(control)
        self.mode = mode
        self.image_id = image_id
        self.versions_sha256 = versions_sha256
        self.key_leak = key_leak
        self.done = threading.Event()

    def _write(self, state: str, **extra) -> None:
        payload = {
            "state": state,
            "container_id": "cid-test",
            "timeout": False,
            "image_id": self.image_id,
            "versions_sha256": self.versions_sha256,
            "key_leak": self.key_leak,
        }
        payload.update(extra)
        run.write_json_atomic(self.control / "state.json", payload)

    def run(self) -> None:  # noqa: D102 - thread body
        started = False
        while not self.done.is_set():
            if (self.control / "stop.json").exists():
                self._write("stopped")
                return
            if not started and (self.control / "start.json").exists():
                started = True
                self._write("ready" if self.mode == "pair" else "done")
            time.sleep(0.01)

    def stop(self) -> None:
        self.done.set()
        self.join(2)


def make_spec(tmp_path: Path, task: Path, *, mode: str = "pair") -> "run.RunSpec":
    token = tmp_path / "token"
    token.write_text(TOKEN + "\n", encoding="utf-8")
    token.chmod(0o600)
    solo = tmp_path / "solo.md"
    solo.write_text("do the thing\n", encoding="utf-8")
    return run.RunSpec(
        task_dir=task,
        condition="pair",
        rep=1,
        mode=mode,
        runs_root=tmp_path / "runs",
        timeout_s=60.0,
        executor_timeout_s=30.0,
        image="coordbench-deepseek:test",
        limits={"cpus": "1", "memory": "512m", "pids": 128},
        opus_argv=["/opt/claude-code/bin/claude.exe", "-p", "hello"],
        solo_prompt=solo if mode == "solo" else None,
        token_file=token if mode == "pair" else None,
        poll_interval=0.01,
    )


def orchestrator(tmp_path: Path, spec, *, stop_wait_s: float = 5.0):
    fake = FakeOpus(tmp_path)
    instance = run.Orchestrator(
        spec,
        opus=fake,
        stop_wait_s=stop_wait_s,
        bwrap_version=lambda: "bubblewrap 0.12.0",
    )
    return instance, fake


def stop_state(control: Path, **extra) -> None:
    payload = {"state": "stopped", "container_id": "cid-test", "timeout": False}
    payload.update(extra)
    run.write_json_atomic(Path(control) / "state.json", payload)


# ------------------------------------------------------------------ run_id/layout


def test_run_id_and_collision_refused(tmp_path, task_dir):
    assert layout_lib.run_id_for("d1_rental-L4-low-T1-s3", "pair", 2) == \
        "d1_rental-L4-low-T1-s3__pair__r2"

    layout = layout_lib.Layout(tmp_path / "runs", "run1")
    layout.create()
    assert layout.work.is_dir() and layout.control.is_dir()
    for name in ("outbox", "inbox", "sent", "failed"):
        assert (layout.bus / name).is_dir()

    with pytest.raises(layout_lib.LayoutError):
        layout.create()


def test_refuses_an_archived_run(tmp_path):
    archive = tmp_path / "runs" / "archive" / "run1"
    archive.mkdir(parents=True)
    with pytest.raises(layout_lib.LayoutError):
        layout_lib.Layout(tmp_path / "runs", "run1").create()


# ------------------------------------------------------------------- work repo


def test_work_has_repo_and_spec_only_under_one_fixed_commit(tmp_path, task_dir):
    work = tmp_path / "work"
    info = work_lib.build(task_dir, work)

    expected_repo = {
        path.relative_to(task_dir / "repo").as_posix()
        for path in (task_dir / "repo").rglob("*") if path.is_file()
    }
    actual = {path.relative_to(work).as_posix() for path in work.rglob("*") if path.is_file()}
    actual = {path for path in actual if not path.startswith(".git/")}
    assert actual == expected_repo | {"spec.md"}
    assert not (work / "hidden").exists()
    assert not (work / "meta.json").exists()
    assert not (work / "spec_previous.md").exists()

    commits = git("rev-list", "--count", "HEAD", cwd=work).strip()
    assert commits == "1"
    # Compare epochs: git versions print %aI/%cI as either "+00:00" or "Z", so
    # the human-readable ISO form is not stable across versions.
    fields = git("log", "-1", "--format=%an|%ae|%cn|%ce|%at|%ct|%s", cwd=work).strip()
    assert fields == (
        "CoordBench|coordbench@localhost|CoordBench|coordbench@localhost|"
        "946684800|946684800|task"
    )
    assert info["task_type"] == 1
    assert info["commit"] == git("rev-parse", "HEAD", cwd=work).strip()


def test_work_keeps_type2_git_and_commits_task_on_top(tmp_path, task_dir):
    start = tmp_path / "start"
    shutil.copytree(task_dir / "repo", start)
    work_lib.build(task_dir, start)
    # make a small type-2 shaped task from the type-1 repository
    task2 = tmp_path / "task2"
    (task2).mkdir()
    shutil.copytree(start, task2 / "repo", symlinks=True)
    (task2 / "spec.md").write_text("# t2\n")
    (task2 / "spec_previous.md").write_text("# previous\n")
    work = tmp_path / "work2"
    info = work_lib.build(task2, work)

    assert info["task_type"] == 2
    assert (work / "spec_previous.md").is_file()
    assert git("rev-list", "--count", "HEAD", cwd=work).strip() == "2"
    assert git("log", "-1", "--format=%s", cwd=work).strip() == "task"
    assert git("log", "-1", "--format=%an", cwd=work).strip() == "CoordBench"


# ----------------------------------------------------------- start / full flow


def test_start_json_always_carries_both_timeouts(tmp_path, task_dir):
    spec = make_spec(tmp_path, task_dir)
    instance, _fake = orchestrator(tmp_path, spec)
    instance.prepare()

    start = json.loads((instance.control / "start.json").read_text())
    assert start["timeout_s"] == 60.0
    assert start["executor_timeout_s"] == 30.0
    assert start["mode"] == "pair"
    assert start["image"] == "coordbench-deepseek:test"
    assert start["run_id"] == spec.run_id
    assert "solo_prompt_file" not in start


def test_solo_start_copies_the_prompt_into_control(tmp_path, task_dir):
    spec = make_spec(tmp_path, task_dir, mode="solo")
    instance, _fake = orchestrator(tmp_path, spec)
    instance.prepare()
    start = json.loads((instance.control / "start.json").read_text())
    assert start["solo_prompt_file"] == "control/solo_prompt.md"
    assert (instance.control / "solo_prompt.md").read_text() == "do the thing\n"


def test_full_run_archives_and_removes_live(tmp_path, task_dir):
    spec = make_spec(tmp_path, task_dir)
    instance, fake = orchestrator(tmp_path, spec)
    instance.prepare()

    stub = HostStub(instance.control)
    stub.start()
    try:
        instance.execute()
    finally:
        stub.stop()
    instance.finalise()

    assert not instance.layout.live.exists()
    archive = instance.layout.archive
    assert (archive / "COMPLETE").is_file()

    # §1.8: work tarball with .git, logs, manifest, checksums
    import tarfile

    with tarfile.open(archive / "work.tar.gz") as tarball:
        names = tarball.getnames()
    assert "work/.git/HEAD" in names
    assert "work/spec.md" in names
    assert any(name.startswith("work/.git/refs/") or name == "work/.git/packed-refs" for name in names)

    assert (archive / "logs" / "opus" / "session.jsonl").is_file()
    manifest = json.loads((archive / "manifest.json").read_text())
    expected = {
        "run_id", "task_id", "task_meta_sha256", "condition", "rep", "mode",
        "claude_code_version", "bwrap_version", "image", "egress", "started_at",
        "ended_at", "duration_s", "timeout_s", "executor_timeout_s", "exit_codes",
        "timeouts", "secret_scan", "state",
        "plan_level", "plan_k", "plan_s", "plan_fallback", "plan_sha256",
    }
    assert set(manifest) == expected
    assert manifest["plan_level"] is None
    assert manifest["plan_k"] is None
    assert manifest["plan_s"] is None
    assert manifest["plan_fallback"] is None
    assert manifest["plan_sha256"] is None
    assert manifest["run_id"] == spec.run_id
    assert manifest["task_id"] == task_dir.name
    assert manifest["task_meta_sha256"] == sha256(task_dir / "meta.json")
    assert manifest["mode"] == "pair"
    assert manifest["rep"] == 1
    assert manifest["condition"] == "pair"
    assert manifest["claude_code_version"] == "2.1.325"
    assert manifest["bwrap_version"] == "bubblewrap 0.12.0"
    assert manifest["image"]["tag"] == "coordbench-deepseek:test"
    assert manifest["image"]["id"] == "sha256:img"
    assert manifest["image"]["versions_txt_sha256"] == "a" * 64
    assert manifest["exit_codes"] == {"opus": 0}
    assert manifest["timeouts"] == {"opus": False, "run": False}
    assert manifest["secret_scan"]["status"] == "clean"
    assert manifest["state"]["final"] == "stopped"
    for name in ("opus", "deepseek"):
        assert manifest["egress"][name]["sha256"] == sha256(
            SANDBOX / name / "egress.txt"
        )

    sums = (archive / "SHA256SUMS").read_text().splitlines()
    listed = {line.split("  ", 1)[1]: line.split("  ", 1)[0] for line in sums}
    assert listed["manifest.json"] == sha256(archive / "manifest.json")
    assert listed["work.tar.gz"] == sha256(archive / "work.tar.gz")
    assert "logs/opus/session.jsonl" in listed
    assert set(listed) == {
        path.relative_to(archive).as_posix()
        for path in archive.rglob("*")
        if path.is_file() and path.name not in ("SHA256SUMS", "COMPLETE")
    }

    # the Opus command was run exactly as the file said, from the run's live dir
    assert fake.calls[0]["command"] == ["/opt/claude-code/bin/claude.exe", "-p", "hello"]
    assert fake.calls[0]["run_dir"] == instance.layout.live
    assert fake.calls[0]["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == TOKEN


def test_solo_run_needs_no_opus_and_archives(tmp_path, task_dir):
    spec = make_spec(tmp_path, task_dir, mode="solo")
    instance, fake = orchestrator(tmp_path, spec)
    instance.prepare()

    stub = HostStub(instance.control, mode="solo")
    stub.start()
    try:
        instance.execute()
    finally:
        stub.stop()
    instance.finalise()

    assert fake.calls == []
    assert (instance.layout.archive / "COMPLETE").is_file()
    manifest = json.loads((instance.layout.archive / "manifest.json").read_text())
    assert manifest["mode"] == "solo"
    assert manifest["exit_codes"] == {"opus": None}
    assert manifest["secret_scan"]["status"] == "not_scanned"


# ------------------------------------------------------------- secret scanning


def test_secret_scan_finds_file_git_blob_and_log_then_redacts_logs(tmp_path):
    work = tmp_path / "work"
    logs = tmp_path / "logs"
    logs.mkdir()
    work.mkdir()
    git("init", "-q", cwd=work)
    (work / "clean.txt").write_text("nothing here\n")
    (work / "planted.txt").write_text(f"value: {TOKEN}\n")
    git("add", "-A", cwd=work)
    git(
        "-c", "user.name=t", "-c", "user.email=t@localhost",
        "commit", "-q", "--no-verify", "-m", "planted", cwd=work,
    )
    # an unreachable blob: only `git cat-file --batch-all-objects` sees it
    blob = subprocess.run(
        ["git", "hash-object", "-w", "--stdin"], cwd=str(work),
        input=f"blob-only {TOKEN}\n", capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert blob

    (logs / "hostd.log").write_text(f"line with {TOKEN} inside\nother line\n")
    (logs / "clean.log").write_text("no secret\n")

    result = secrets.scan({"work": work, "logs": logs}, TOKEN, git_repos=[work])
    assert result["leak"] is True
    assert "work/planted.txt" in result["hits"]
    assert "logs/hostd.log" in result["hits"]
    assert result["git_hits"] == [str(work)]

    redacted = secrets.redact({"logs": logs}, TOKEN)
    assert redacted == ["logs/hostd.log"]
    text = (logs / "hostd.log").read_text()
    assert TOKEN not in text
    assert "<REDACTED>" in text
    # work files are evidence and are not rewritten
    assert TOKEN in (work / "planted.txt").read_text()
    # no hit means no leak
    assert secrets.scan({"logs": logs}, TOKEN)["leak"] is False


def test_run_marks_secret_leak_and_still_archives_work(tmp_path, task_dir):
    spec = make_spec(tmp_path, task_dir)
    instance, _fake = orchestrator(tmp_path, spec)
    instance.prepare()

    (instance.layout.work / "leak.txt").write_text(f"token {TOKEN}\n", encoding="utf-8")
    work_lib.commit(instance.layout.work, "leak")
    subprocess.run(
        ["git", "hash-object", "-w", "--stdin"], cwd=str(instance.layout.work),
        input=f"blob {TOKEN}\n", capture_output=True, text=True, check=True,
    )
    (instance.layout.logs / "hostd.log").write_text(f"log {TOKEN}\n", encoding="utf-8")
    stop_state(instance.control, key_leak=False)

    instance.finalise()

    manifest = json.loads((instance.layout.archive / "manifest.json").read_text())
    assert manifest["secret_scan"]["status"] == "secret_leak"
    scan = manifest["secret_scan"]["token"]
    assert scan["leak"] is True
    assert "work/leak.txt" in scan["hits"]
    assert scan["git_hits"] == [str(instance.layout.work)]
    assert scan["redacted"] == ["logs/hostd.log"]
    assert TOKEN not in (instance.layout.archive / "logs" / "hostd.log").read_text()
    assert "<REDACTED>" in (instance.layout.archive / "logs" / "hostd.log").read_text()
    # the work tarball is still produced with the planted file
    import tarfile

    with tarfile.open(instance.layout.archive / "work.tar.gz") as tarball:
        assert "work/leak.txt" in tarball.getnames()


# -------------------------------------------------- finalisation on exceptions


def test_finalisation_runs_after_an_error(tmp_path, task_dir):
    spec = make_spec(tmp_path, task_dir)
    instance, fake = orchestrator(tmp_path, spec)
    fake.fail = RuntimeError("boom")
    instance.prepare()

    stub = HostStub(instance.control)
    stub.start()
    try:
        with pytest.raises(RuntimeError, match="boom"):
            instance.execute()
    finally:
        instance.error = "RuntimeError: boom"
        try:
            instance.finalise()
        finally:
            stub.stop()

    assert not instance.layout.live.exists()
    assert instance.layout.archive_ready()
    manifest = json.loads((instance.layout.archive / "manifest.json").read_text())
    assert manifest["error"] == "RuntimeError: boom"
    assert manifest["state"]["final"] == "stopped"


def test_archive_complete_is_written_last(tmp_path):
    layout = layout_lib.Layout(tmp_path / "runs", "run1")
    layout.create()
    (layout.work / "file.txt").write_text("work\n")
    (layout.logs / "hostd.log").write_text("log\n")

    result = archive_lib.archive_run(layout, {"run_id": "run1"})
    assert result["written"][-1] == archive_lib.COMPLETE
    assert (layout.archive / "COMPLETE").is_file()

    # a failure while writing the manifest leaves no COMPLETE behind
    other = layout_lib.Layout(tmp_path / "runs", "run2")
    other.create()
    (other.work / "file.txt").write_text("work\n")
    original = archive_lib.manifest_lib.write

    def broken(*args, **kwargs):
        raise OSError("disk full")

    archive_lib.manifest_lib.write = broken
    try:
        with pytest.raises(OSError):
            archive_lib.archive_run(other, {"run_id": "run2"})
    finally:
        archive_lib.manifest_lib.write = original
    assert not (other.archive / "COMPLETE").exists()


# --------------------------------------------------- hostd additions (§2a, b, c)


def test_hostd_executor_stub_runs_the_script_with_prompt_in_env(tmp_path):
    run_dir = make_run(tmp_path)
    # a host file: hostd copies it into the run's /ds when the container starts
    stub = tmp_path / "executor_stub.sh"
    stub.write_text(
        "#!/bin/sh\n"
        "printf '%s' \"$CB_PROMPT\" > prompt-copy.txt\n"
        "printf 'fixed\\n' > answer.txt\n"
        "git add -A && git -c user.name=stub -c user.email=stub@localhost "
        "commit -q --no-verify -m stub\n",
        encoding="utf-8",
    )
    stub.chmod(0o755)
    fake = FakeContainer()
    service = daemon(tmp_path, fake, executor_stub=str(stub), key_scanner=None)

    from test_sandbox_bus import cb, only_reply, parse_ids

    parse_ids(cb(run_dir, "send", "--body", "write answer.txt").stdout)
    tick(service)

    reply, directory = only_reply(run_dir)
    assert reply["body"].strip() == "(no report text)"
    assert (directory / "patch.diff").read_text().strip()
    assert fake.opencode_calls == []
    clone = run_dir / "ds" / reply["thread_id"]
    assert (clone / "answer.txt").read_text() == "fixed\n"
    assert "write answer.txt" in (clone / "prompt-copy.txt").read_text()
    assert os.access(run_dir / "ds" / "executor_stub.sh", os.X_OK)
    assert (run_dir / "logs" / "raw" / f"{reply['parent_id']}.jsonl").exists()


def test_hostd_key_scan_records_leak_and_redacts_logs(tmp_path):
    run_dir = make_run(tmp_path)
    fake = FakeContainer()
    service = daemon(tmp_path, fake, key_scanner=lambda: KEY)
    service.tick()
    assert state_of(run_dir)["state"] == "ready"

    (run_dir / "work" / "leak.txt").write_text(f"key {KEY}\n", encoding="utf-8")
    (run_dir / "logs" / "hostd.log").write_text(f"key {KEY}\n", encoding="utf-8")
    (run_dir / "control" / "stop.json").write_text("{}\n")
    tick(service, rounds=2)

    state = state_of(run_dir)
    assert state["state"] == "stopped"
    assert state["key_leak"] is True
    assert KEY not in (run_dir / "logs" / "hostd.log").read_text()
    assert "<REDACTED>" in (run_dir / "logs" / "hostd.log").read_text()


def test_hostd_grades_an_archived_run_once(tmp_path):
    fake = FakeContainer()
    calls: list[Path] = []
    archive = tmp_path / "archive" / "run1"
    archive.mkdir(parents=True)
    (archive / "COMPLETE").write_text("done\n")
    grade_script = tmp_path / "grade.py"
    grade_script.write_text("# placeholder\n")

    def grade_runner(archive_dir: Path) -> dict:
        calls.append(Path(archive_dir))
        return {"exit_code": 0, "stdout": "", "stderr": ""}

    service = hostd.Hostd(
        tmp_path, 2, 0.0, container=fake, inline=True,
        grade_script=grade_script, grade_runner=grade_runner, key_scanner=None,
    )
    tick(service, rounds=1)
    assert calls == [archive]
    tick(service, rounds=1)
    assert calls == [archive]


def test_install_cage_installs_the_bus_client_and_checks_the_cage():
    text = INSTALL_CAGE.read_text(encoding="utf-8")
    assert os.access(INSTALL_CAGE, os.X_OK)
    assert "install -d -o root -g root -m 755 /opt/bus" in text
    assert "install -o root -g root -m 755" in text
    assert "bus/cb.py" in text
    assert "/opt/bus/cb" in text
    assert "pip install" not in text
    assert "apt-get install -y" not in text
    assert "command -v bwrap" in text
    assert "id exp" in text
    assert "bin/claude.exe" in text
    assert "egress.sh" in text and "--check" in text
    proc = subprocess.run(["bash", "-n", str(INSTALL_CAGE)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
