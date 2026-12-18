"""E14 §2–§4: harness run wiring, batch runner and audit.

No model, bwrap, docker or network: Opus is a fake module, run.py is driven
directly and the batch runner is a stub. One real task comes from
``build_task.py``; plan artefacts are made by hand by ``test_harness``.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
CONDITIONS_DIR = SANDBOX / "conditions"
BUILD_TASK = ROOT / "build_task.py"

sys.path.insert(0, str(SANDBOX))
sys.path.insert(0, str(CONDITIONS_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import batch as batch_lib  # noqa: E402
import make_runs as make_runs_lib  # noqa: E402
import audit as audit_lib  # noqa: E402
import plan_tools  # noqa: E402
from test_harness import coarsen_levels, make_fine_plan, make_plan  # noqa: E402


def _load_run_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("cb_run_e14b", SANDBOX / "run.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


run = _load_run_module()

TOKEN = "sk-ant-oat01-E14B-FAKE-TOKEN-0123456789abcdef"


# --------------------------------------------------------------------- fixtures


@pytest.fixture(scope="session")
def task_dir(tmp_path_factory) -> Path:
    """A real type-1 task (4 requirements) built by ``build_task.py``."""
    out = tmp_path_factory.mktemp("tasks_e14b")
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


def token_file(tmp_path: Path) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "token"
    path.write_text(TOKEN + "\n", encoding="utf-8")
    path.chmod(0o600)
    return path


class FakeOpus:
    """``opus_sandbox`` without bwrap, sudo or a model."""

    DEFAULT_HOSTS = ["api.anthropic.com"]
    DEFAULT_SETTINGS = {"permissions": {"defaultMode": "acceptEdits"}}

    def __init__(self, root: Path, *, plan_source: Path | None = None) -> None:
        self.HOME_ROOT = Path(root) / "home"
        self.META_ROOT = Path(root) / "meta"
        self.plan_source = plan_source
        self.calls: list[dict] = []
        self.cfg: dict | None = None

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
        (home / ".claude").mkdir(parents=True, exist_ok=True)
        (home / ".claude" / "settings.json").write_text(json.dumps(settings))
        return {"CLAUDE_CODE_OAUTH_TOKEN": Path(token_file).read_text().strip()}

    def make_config(self, run_dir, *, env, command, claude_dir, meta=None):
        self.calls.append({"run_dir": Path(run_dir), "command": list(command)})
        self.cfg = {"run_dir": Path(run_dir), "command": list(command)}
        return self.cfg

    def read_token(self, token_file) -> str:
        return Path(token_file).read_text().strip()

    def build_argv(self, cfg) -> list[str]:
        return list(cfg["command"])

    def _copy_plan(self, cfg) -> None:
        if self.plan_source is not None:
            plan_dir = Path(cfg["run_dir"]) / "work" / "plan"
            shutil.copytree(self.plan_source, plan_dir, dirs_exist_ok=True)

    def run(self, cfg, timeout_s) -> dict:
        self._copy_plan(cfg)
        return {"exit_code": 0, "timeout": False, "duration_s": 0.01}

    def run_argv(self, argv, timeout_s, *, popen=None) -> dict:
        self._copy_plan(self.cfg or {})
        proc = (popen or subprocess.Popen)(list(argv), start_new_session=True)
        proc.wait(timeout=timeout_s)
        return {"exit_code": proc.returncode, "timeout": False, "duration_s": 0.01}

    def collect(self, home_dir, logs_dir, *, meta_dir=None) -> Path:
        target = Path(logs_dir) / "opus"
        target.mkdir(parents=True, exist_ok=True)
        (target / "session.jsonl").write_text('{"type": "text"}\n', encoding="utf-8")
        shutil.rmtree(home_dir, ignore_errors=True)
        return target


def stub_stream_argv(stdout: str) -> list[str]:
    """A fake Opus command that prints ``stdout`` and one stderr line."""
    code = (
        "import sys\n"
        "sys.stdout.write(sys.argv[1])\n"
        "sys.stderr.write('fake stderr\\n')\n"
    )
    return [sys.executable, "-c", code, stdout]


def aplan_spec(
    tmp_path: Path, task: Path, *, stream: str = "", condition: str = "APLAN"
) -> "run.RunSpec":
    return run.RunSpec(
        task_dir=task,
        condition=condition,
        rep=1,
        mode="aplan",
        runs_root=tmp_path / "runs",
        timeout_s=60.0,
        executor_timeout_s=30.0,
        image="coordbench-deepseek:test",
        limits={"cpus": "1", "memory": "512m", "pids": 128},
        opus_argv=stub_stream_argv(stream),
        token_file=token_file(tmp_path),
        poll_interval=0.01,
        capture_opus=True,
    )


# ------------------------------------------------------------ APLAN / freeze


def test_aplan_runs_without_bus_and_freezes_a_valid_plan(tmp_path, task_dir):
    plan = make_plan(tmp_path / "source")
    stream = json.dumps({"type": "result", "result": "all done\nSTATUS: DONE"}) + "\n"
    spec = aplan_spec(tmp_path, task_dir, stream=stream)
    fake = FakeOpus(tmp_path, plan_source=plan)
    instance = run.Orchestrator(spec, opus=fake, bwrap_version=lambda: "bubblewrap 0.12.0")

    instance.prepare()
    # no start.json: hostd must never discover an APLAN run
    assert not (instance.layout.control / "start.json").exists()
    instance.execute()
    instance.finalise()

    assert instance.layout.archive_ready()
    assert not instance.layout.live.exists()
    assert (instance.layout.archive / "logs" / "opus" / "stream.jsonl").is_file()
    assert (instance.layout.archive / "logs" / "opus" / "stderr.txt").read_text() == "fake stderr\n"

    frozen = spec.plans_dir
    assert (frozen / "subtasks.json").is_file()
    assert (frozen / "graph.json").is_file()
    assert (frozen / "contracts" / "index.json").is_file()
    sums = (frozen / run.SHA256SUMS).read_text().splitlines()
    listed = {line.split("  ", 1)[1]: line.split("  ", 1)[0] for line in sums}
    assert "subtasks.json" in listed
    expected = hashlib.sha256((frozen / "subtasks.json").read_bytes()).hexdigest()
    assert listed["subtasks.json"] == expected
    assert instance.plan_freeze["frozen"] is True


def test_opus_stdout_and_stderr_are_written_by_the_orchestrator(tmp_path, task_dir):
    lines = [
        json.dumps({"type": "assistant", "message": {"content": []}}),
        json.dumps({"type": "result", "result": "finished\nSTATUS: DONE"}),
    ]
    stream = "\n".join(lines) + "\n"
    spec = aplan_spec(tmp_path, task_dir, stream=stream)
    fake = FakeOpus(tmp_path)
    instance = run.Orchestrator(spec, opus=fake, bwrap_version=lambda: "bubblewrap 0.12.0")
    instance.prepare()
    instance.execute()

    stream_path = instance.layout.logs / "opus" / "stream.jsonl"
    stderr_path = instance.layout.logs / "opus" / "stderr.txt"
    assert stream_path.read_text() == stream
    assert stderr_path.read_text() == "fake stderr\n"
    # the argv is exactly the stub command: no redirection, no sh -c wrapper added
    assert fake.calls[0]["command"] == spec.opus_argv
    assert "stream.jsonl" not in " ".join(spec.opus_argv)
    assert spec.opus_argv[0] != "/bin/sh"


def test_finalise_archives_the_bus_channel(tmp_path, task_dir):
    stream = json.dumps({"type": "result", "result": "STATUS: DONE"}) + "\n"
    spec = aplan_spec(tmp_path, task_dir, stream=stream)
    fake = FakeOpus(tmp_path)
    instance = run.Orchestrator(spec, opus=fake, bwrap_version=lambda: "bubblewrap 0.12.0")
    instance.prepare()
    instance.execute()

    sent = instance.layout.bus / "sent" / "m_task.json"
    sent.write_text(
        json.dumps(
            {
                "id": "m_task",
                "kind": "task",
                "thread_id": "t_1",
                "meta": {"attach": ["plan/graph/s1.json"]},
                "body": "do it",
            }
        ),
        encoding="utf-8",
    )
    reply = instance.layout.bus / "inbox" / "m_reply"
    reply.mkdir(parents=True)
    (reply / "message.json").write_text(
        json.dumps({"id": "m_reply", "kind": "result", "parent_id": "m_task"}),
        encoding="utf-8",
    )
    (reply / "patch.diff").write_text("diff --git a/x b/x\n")
    instance.finalise()

    archive = instance.layout.archive
    assert (archive / "bus" / "sent" / "m_task.json").is_file()
    assert (archive / "bus" / "inbox" / "m_reply" / "patch.diff").read_text() == \
        "diff --git a/x b/x\n"
    sums = (archive / "SHA256SUMS").read_text().splitlines()
    listed = {line.split("  ", 1)[1]: line.split("  ", 1)[0] for line in sums}
    assert "bus/sent/m_task.json" in listed
    assert "bus/inbox/m_reply/patch.diff" in listed
    assert listed["bus/sent/m_task.json"] == hashlib.sha256(
        (archive / "bus" / "sent" / "m_task.json").read_bytes()
    ).hexdigest()
    complete = (archive / "COMPLETE").read_text()
    assert "manifest.json" in complete

    document = audit_lib.audit_archive(archive)
    assert document["attach"]["source"] == "bus"
    assert document["counts"]["executor_tasks"] == 1


def test_aplan_gave_up_or_invalid_plan_is_not_frozen(tmp_path, task_dir):
    plan = make_plan(tmp_path / "source")
    stream = json.dumps({"type": "result", "result": "not done\nSTATUS: GAVE_UP"}) + "\n"
    spec = aplan_spec(tmp_path, task_dir, stream=stream)
    fake = FakeOpus(tmp_path, plan_source=plan)
    instance = run.Orchestrator(spec, opus=fake, bwrap_version=lambda: "bubblewrap 0.12.0")
    instance.prepare()
    instance.execute()
    instance.finalise()
    assert instance.plan_freeze["frozen"] is False
    assert "GAVE_UP" in instance.plan_freeze["reason"]
    assert not spec.plans_dir.exists()

    # DONE but a broken plan: validate fails, nothing is frozen
    broken = make_plan(tmp_path / "broken")
    subtasks = json.loads((broken / "subtasks.json").read_text())
    subtasks[1]["depends_on"] = ["s3"]
    (broken / "subtasks.json").write_text(json.dumps(subtasks), encoding="utf-8")
    stream = json.dumps({"type": "result", "result": "done\nSTATUS: DONE"}) + "\n"
    spec2 = aplan_spec(tmp_path / "second", task_dir, stream=stream)
    fake2 = FakeOpus(tmp_path / "second", plan_source=broken)
    instance2 = run.Orchestrator(spec2, opus=fake2, bwrap_version=lambda: "bubblewrap 0.12.0")
    instance2.prepare()
    instance2.execute()
    instance2.finalise()
    assert instance2.plan_freeze["frozen"] is False
    assert "plan validate failed" in instance2.plan_freeze["reason"]
    assert not spec2.plans_dir.exists()


# --------------------------------------------------- APLAN-FINE / granularity


def test_aplan_fine_freezes_the_fine_plan_and_coarsens_every_level(tmp_path, task_dir):
    source = make_fine_plan(tmp_path / "source", 4)
    stream = json.dumps({"type": "result", "result": "done\nSTATUS: DONE"}) + "\n"
    spec = aplan_spec(tmp_path, task_dir, stream=stream, condition="APLAN-FINE")
    fake = FakeOpus(tmp_path, plan_source=source)
    instance = run.Orchestrator(spec, opus=fake, bwrap_version=lambda: "bubblewrap 0.12.0")

    instance.prepare()
    instance.execute()
    instance.finalise()

    assert instance.plan_freeze["frozen"] is True
    plans = spec.plans_dir
    assert (plans / "fine" / "subtasks.json").is_file()
    assert (plans / "fine" / "graph.json").is_file()
    assert (plans / "fine" / "SHA256SUMS").is_file()
    # 4 subtasks: s1, s2 and all (s4 would already be one group).
    for level in ("s1", "s2", "all"):
        assert (plans / level / "subtasks.json").is_file(), level
        assert (plans / level / "SHA256SUMS").is_file(), level
        assert (plans / level / "coarsen.json").is_file(), level
    assert not (plans / "s4").exists()
    assert not (plans / "s8").exists()
    assert json.loads((plans / "s2" / "coarsen.json").read_text())["k"] == 2

    manifest = json.loads((instance.layout.archive / "manifest.json").read_text())
    assert manifest["plan_level"] == "fine"
    assert manifest["plan_status"] == "frozen"
    assert manifest["plan_k"] == 4
    assert manifest["plan_s"] == 1
    assert manifest["plan_fallback"] is False
    assert manifest["plan_sha256"] == hashlib.sha256(
        (plans / "fine" / "subtasks.json").read_bytes()
    ).hexdigest()


def test_aplan_fine_invalid_plan_is_archived_and_freezes_nothing(tmp_path, task_dir):
    source = make_fine_plan(tmp_path / "source", 4)
    subtasks = json.loads((source / "subtasks.json").read_text())
    subtasks[1]["requirements"] = [1]  # duplicate: requirement 2 is now missing
    (source / "subtasks.json").write_text(json.dumps(subtasks), encoding="utf-8")

    stream = json.dumps({"type": "result", "result": "done\nSTATUS: DONE"}) + "\n"
    spec = aplan_spec(tmp_path, task_dir, stream=stream, condition="APLAN-FINE")
    fake = FakeOpus(tmp_path, plan_source=source)
    instance = run.Orchestrator(spec, opus=fake, bwrap_version=lambda: "bubblewrap 0.12.0")

    instance.prepare()
    instance.execute()
    instance.finalise()

    assert instance.plan_freeze["frozen"] is False
    assert instance.plan_freeze["status"] == "plan_invalid"
    assert instance.plan_freeze["violations"]
    assert not spec.plans_dir.exists()
    manifest = json.loads((instance.layout.archive / "manifest.json").read_text())
    assert manifest["plan_status"] == "plan_invalid"
    assert manifest["plan_level"] == "fine"
    assert manifest["plan_violations"]


def test_a_x_level_needs_that_level_and_records_manifest_fields(tmp_path, task_dir):
    fine = make_fine_plan(tmp_path / "source", 16)
    levels = coarsen_levels(fine, tmp_path)
    plans = tmp_path / "runs" / "plans" / task_dir.name
    target = plans / "s4"
    shutil.copytree(levels / "s4", target)
    run.write_plan_sums(target)

    token = token_file(tmp_path)
    base = [
        "--task", str(task_dir), "--condition", "A-D@s4", "--rep", "1",
        "--timeout", "60", "--runs-root", str(tmp_path / "runs"),
        "--image", "coordbench-deepseek:test", "--token-file", str(token),
    ]
    spec = run.spec_from_args(run.parse_args(base))
    assert spec.mode == "pair"
    assert spec.plan_level == "s4"
    assert set(spec.plan_files) == {"subtasks.json"}
    assert "- " in (spec.prompt or "")

    instance = run.Orchestrator(
        spec, opus=FakeOpus(tmp_path), bwrap_version=lambda: "bubblewrap 0.12.0"
    )
    manifest = instance.build_manifest()
    subtasks = json.loads((target / "subtasks.json").read_text())
    assert manifest["plan_level"] == "s4"
    assert manifest["plan_k"] == len(subtasks)
    assert manifest["plan_s"] == 4
    assert manifest["plan_fallback"] is False
    assert manifest["plan_sha256"] == hashlib.sha256(
        (target / "subtasks.json").read_bytes()
    ).hexdigest()

    # a level that was not frozen is refused
    with pytest.raises(run.RunError, match="no frozen plan"):
        run.spec_from_args(run.parse_args(
            [item if item != "A-D@s4" else "A-D@s8" for item in base]
        ))


# --------------------------------------------------------------- condition CLI


def test_condition_render_is_used_and_a_x_needs_a_frozen_plan(tmp_path, task_dir):
    token = token_file(tmp_path)
    base = [
        "--task", str(task_dir), "--condition", "A-D", "--rep", "1",
        "--timeout", "60", "--runs-root", str(tmp_path / "runs"),
        "--image", "coordbench-deepseek:test", "--token-file", str(token),
    ]
    with pytest.raises(run.RunError, match="no frozen plan"):
        run.spec_from_args(run.parse_args(base))

    plan = make_plan(tmp_path / "source")
    target = tmp_path / "runs" / "plans" / task_dir.name
    target.parent.mkdir(parents=True)
    shutil.copytree(plan, target)
    run.write_plan_sums(target)
    spec = run.spec_from_args(run.parse_args(base))
    assert spec.mode == "pair"
    assert set(spec.plan_files) == {"subtasks.json"}
    assert "The work is already split into subtasks" in (spec.prompt or "")
    assert spec.capture_opus is True
    assert spec.plans_root == tmp_path / "runs" / "plans"
    # rendered argv is passed through unmodified: no shell wrapper or redirection
    assert spec.opus_argv[0] == "/opt/claude-code/bin/claude.exe"
    assert spec.opus_argv[1] == "-p"
    assert "stream.jsonl" not in spec.opus_argv

    solo = run.spec_from_args(
        run.parse_args(
            [
                "--task", str(task_dir), "--condition", "S0", "--rep", "2",
                "--timeout", "60", "--runs-root", str(tmp_path / "runs"),
                "--image", "coordbench-deepseek:test",
            ]
        )
    )
    assert solo.mode == "solo"
    assert solo.prompt and "Implement the specification in spec.md" in solo.prompt
    assert solo.opus_argv == ()


# ------------------------------------------------------------------- batch


def _archive(runs_root: Path, row: batch_lib.Row) -> None:
    archive = runs_root / "archive" / row.run_id
    archive.mkdir(parents=True)
    (archive / "COMPLETE").write_text("done\n")


def test_batch_orders_plan_first_and_skips_archived_runs(tmp_path):
    rows = batch_lib.parse_runs(
        "task_id,condition,rep\n"
        "t1,A-GC,1\n"
        "t1,S0,1\n"
        "t1,APLAN,1\n"
        "t2,S0,1\n"
    )
    ordered = batch_lib.order_rows(rows)
    assert [row.condition for row in ordered[:3]] == ["APLAN", "A-GC", "S0"]

    runs_root = tmp_path / "runs"
    _archive(runs_root, rows[1])  # t1 S0 is done already

    calls: list[str] = []

    def command_for(row: batch_lib.Row):
        return ["stub-run", row.run_id]

    def runner(argv, row):
        calls.append(row.run_id)
        _archive(runs_root, row)
        return 0

    batch = batch_lib.Batch(runs_root, runner=runner, command_for=command_for)
    result = batch.run(rows)
    assert result["ok"] is True
    assert rows[1].run_id not in calls
    assert calls == [rows[2].run_id, rows[0].run_id, rows[3].run_id]
    assert (runs_root / "batch.log").is_file()
    log = (runs_root / "batch.log").read_text()
    assert "skip: already archived" in log
    assert calls[0] == "t1__APLAN__r1"

    lines = batch.dry_run(rows)
    assert lines[0].startswith("t1__APLAN__r1")
    assert any("archived: skip" in line and "t1__S0__r1" in line for line in lines)


def test_batch_skips_a_x_when_its_plan_failed(tmp_path):
    rows = batch_lib.parse_runs("t1,A-G,1\nt1,APLAN,1\n")
    runs_root = tmp_path / "runs"
    calls: list[str] = []

    def runner(argv, row):
        calls.append(row.run_id)
        if row.condition == "APLAN":
            return 1
        _archive(runs_root, row)
        return 0

    batch = batch_lib.Batch(runs_root, runner=runner, command_for=lambda row: ["stub", row.run_id])
    result = batch.run(rows)
    assert calls == ["t1__APLAN__r1"]
    assert result["ok"] is False
    assert "t1__A-G__r1" in result["skipped"]
    assert "prerequisite failed" in (runs_root / "batch.log").read_text()


def test_make_runs_writes_plan_first_rows(tmp_path):
    tasks = tmp_path / "tasks.txt"
    tasks.write_text("# one per line\nt1\nt2\n", encoding="utf-8")
    conditions = make_runs_lib.parse_conditions("S0,APLAN,A-GC")
    assert conditions == ["APLAN", "S0", "A-GC"]
    reps = make_runs_lib.parse_reps("1-2")
    assert reps == [1, 2]
    text = make_runs_lib.render_csv(
        make_runs_lib.rows(make_runs_lib.parse_tasks(str(tasks)), conditions, reps)
    )
    lines = text.splitlines()
    assert lines[0] == "task_id,condition,rep"
    assert lines[1] == "t1,APLAN,1"
    assert lines[2] == "t1,APLAN,2"
    assert lines[3] == "t1,S0,1"
    assert lines[-1] == "t2,A-GC,2"
    assert len(lines) == 1 + 2 * 3 * 2

    out = tmp_path / "runs.csv"
    proc = subprocess.run(
        [
            sys.executable, str(SANDBOX / "make_runs.py"), "--tasks", str(tasks),
            "--conditions", "S0,APLAN,A-GC", "--reps", "1", "--out", str(out),
        ],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert out.read_text().splitlines()[1] == "t1,APLAN,1"


def test_make_runs_granularity_rows(tmp_path):
    tasks = tmp_path / "tasks.txt"
    tasks.write_text("t1\nt2\n", encoding="utf-8")

    items = make_runs_lib.granularity_rows(["t1"], "core", [1, 2])
    assert items[0] == ("t1", "APLAN-FINE", 1)
    assert items[1:5] == [
        ("t1", "A-D@s1", 1), ("t1", "A-D@s1", 2),
        ("t1", "A-GC@s1", 1), ("t1", "A-GC@s1", 2),
    ]
    assert [condition for _, condition, _ in items].count("APLAN-FINE") == 1
    assert {condition for _, condition, _ in items[1:]} == {
        "A-D@s1", "A-GC@s1", "A-D@s4", "A-GC@s4", "A-D@all", "A-GC@all"
    }

    out = tmp_path / "runs.csv"
    proc = subprocess.run(
        [
            sys.executable, str(SANDBOX / "make_runs.py"), "--tasks", str(tasks),
            "--granularity", "extension", "--reps", "1", "--out", str(out),
        ],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    lines = out.read_text().splitlines()
    assert lines[0] == "task_id,condition,rep"
    assert lines[1] == "t1,APLAN-FINE,1"
    assert [line for line in lines if line.startswith("t1,A-")] == [
        "t1,A-D@s2,1", "t1,A-GC@s2,1", "t1,A-D@s8,1", "t1,A-GC@s8,1",
    ]


def test_batch_retries_fine_plan_twice_then_skips_dependent_levels(tmp_path):
    rows = batch_lib.parse_runs(
        "t1,A-D@s1,1\nt1,APLAN-FINE,1\nt1,A-GC@all,1\n"
    )
    runs_root = tmp_path / "runs"
    calls: list[str] = []

    def runner(argv, row):
        calls.append(row.run_id)
        archive = runs_root / "archive" / row.run_id
        archive.mkdir(parents=True)
        (archive / "COMPLETE").write_text("done\n")
        if row.is_fine_plan:
            (archive / "manifest.json").write_text(
                json.dumps({"plan_status": "plan_invalid"}), encoding="utf-8"
            )
        return 0

    batch = batch_lib.Batch(runs_root, runner=runner, command_for=lambda row: ["stub", row.run_id])
    result = batch.run(rows)

    assert calls == ["t1__APLAN-FINE__r1", "t1__APLAN-FINE__r2"]
    assert result["ok"] is False
    assert "t1__A-D@s1__r1" in result["skipped"]
    assert "t1__A-GC@all__r1" in result["skipped"]
    log = (runs_root / "batch.log").read_text()
    assert "fine plan not frozen: plan_invalid" in log
    assert "skip: fine plan invalid after 2 attempt(s)" in log


def test_batch_runs_a_frozen_fine_plan_before_its_level_rows(tmp_path):
    rows = batch_lib.parse_runs("t1,A-GC@s4,1\nt1,APLAN-FINE,1\n")
    runs_root = tmp_path / "runs"
    calls: list[str] = []

    def runner(argv, row):
        calls.append(row.condition)
        archive = runs_root / "archive" / row.run_id
        archive.mkdir(parents=True)
        (archive / "COMPLETE").write_text("done\n")
        status = "frozen" if row.is_fine_plan else None
        (archive / "manifest.json").write_text(
            json.dumps({"plan_status": status}), encoding="utf-8"
        )
        return 0

    batch = batch_lib.Batch(runs_root, runner=runner, command_for=lambda row: ["stub", row.run_id])
    result = batch.run(rows)
    assert calls == ["APLAN-FINE", "A-GC@s4"]
    assert result["ok"] is True


# -------------------------------------------------------------------- audit


def _git(repo: Path, *args: str, env: dict | None = None) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(repo), capture_output=True, text=True,
        env={**os.environ, **(env or {})}, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def _commit(repo: Path, name: str, email: str, message: str) -> str:
    env = {
        "GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email,
        "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": email,
    }
    _git(repo, "add", "-A", env=env)
    _git(repo, "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify",
         "-m", message, env=env)
    return _git(repo, "rev-parse", "HEAD", env=env).strip()


def _synthetic_archive(tmp_path: Path, *, condition: str = "A-G") -> Path:
    work = tmp_path / "work"
    work.mkdir()
    _git(work, "init", "-q", "-b", "main", "--template=")
    (work / "app.py").write_text("value = 1\n")
    (work / "spec.md").write_text("### Requirement 1: x\n")
    _commit(work, "CoordBench", "coordbench@localhost", "task")

    (work / "app.py").write_text("value = 2\n")
    lead_sha = _commit(work, "lead", "lead@localhost", "rewrite app")

    (work / "plan").mkdir()
    (work / "plan" / "subtasks.json").write_text("[]\n")
    _commit(work, "lead", "lead@localhost", "plan tweak")

    (work / "lib.py").write_text("def f():\n    return 1\n")
    _commit(work, "executor", "executor@localhost", "apply m_1")

    archive = tmp_path / "archive" / "task1__A-G__r1"
    archive.mkdir(parents=True)
    with tarfile.open(archive / "work.tar.gz", "w:gz") as handle:
        handle.add(str(work), arcname="work")
    (archive / "manifest.json").write_text(json.dumps({"condition": condition, "run_id": archive.name}))
    (archive / "COMPLETE").write_text("done\n")

    commands = [
        "cd /work && cb send --body 'first task' --attach plan/graph/s1.json",
        "cb send --body 'second task' --attach plan/contracts/boundary.md",
        "cb reply m_1 --kind verdict --body 'fix this'",
    ]
    lines = [
        json.dumps(
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Bash", "input": {"command": command}}
            ]}}
        )
        for command in commands
    ]
    lines.append(json.dumps({"type": "result", "result": "finished\nSTATUS: DONE"}))
    logs = archive / "logs" / "opus"
    logs.mkdir(parents=True)
    (logs / "stream.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return archive


def test_audit_flags_lead_code_and_attach_violations(tmp_path):
    archive = _synthetic_archive(tmp_path)
    document = audit_lib.audit_archive(archive)

    assert (archive / "audit.json").is_file()
    assert json.loads((archive / "audit.json").read_text()) == document
    assert document["status"] == "DONE"
    assert document["lead_wrote_code"]["flag"] is True
    assert [item["subject"] for item in document["lead_wrote_code"]["commits"]] == [
        "rewrite app"
    ]
    assert document["lead_wrote_code"]["commits"][0]["files"] == ["app.py"]

    assert document["counts"] == {"executor_tasks": 2, "verdicts": 1, "applies": 1}
    violations = document["attach"]["violations"]
    assert len(violations) == 1
    assert violations[0]["attached"] == ["plan/contracts/boundary.md"]
    assert violations[0]["allowed"] == ["graph"]
    assert document["attach"]["source"] == "stream"
    assert document["message_source"] == "stream"
    assert document["attach"]["tasks"][0]["attach"] == ["plan/graph/s1.json"]


def test_audit_flags_a_gc_contract_of_another_group(tmp_path):
    archive = _synthetic_archive(tmp_path, condition="A-GC@s4")
    fine = make_fine_plan(tmp_path / "source", 16)
    levels = coarsen_levels(fine, tmp_path)
    plan_dir = tmp_path / "plans" / "task1" / "s4"
    shutil.copytree(levels / "s4", plan_dir)

    subtasks = plan_tools.load_subtasks(plan_dir)
    first = subtasks[0]["id"]
    own_contracts = set(plan_tools.contract_files(plan_dir, first))
    foreign = next(
        path
        for item in subtasks[1:]
        for path in plan_tools.contract_files(plan_dir, item["id"])
        if path not in own_contracts
    )

    commands = [
        "cb send --body 'first task' --attach plan/graph/"
        f"{first}.json --attach plan/{foreign}"
    ]
    lines = [
        json.dumps(
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Bash", "input": {"command": command}}
            ]}}
        )
        for command in commands
    ]
    lines.append(json.dumps({"type": "result", "result": "finished\nSTATUS: DONE"}))
    (archive / "logs" / "opus" / "stream.jsonl").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )

    document = audit_lib.audit_archive(archive)
    assert document["attach"]["plan"] == str(plan_dir)
    violations = document["attach"]["violations"]
    assert len(violations) == 1
    assert violations[0]["subtask"] == first
    assert f"plan/{foreign}" in violations[0]["attached"]
    assert "not allowed for this subtask" in violations[0]["reason"]


def test_audit_accepts_a_bus_dir_and_a_clean_run(tmp_path):
    archive = _synthetic_archive(tmp_path, condition="A-GC")
    (archive / "bus" / "sent").mkdir(parents=True)
    messages = [
        {"id": "m_a", "kind": "task", "meta": {"attach": [
            "plan/graph/s1.json", "plan/contracts/boundary.md"]}},
        {"id": "m_b", "kind": "verdict", "meta": {"attach": []}},
    ]
    for message in messages:
        (archive / "bus" / "sent" / f"{message['id']}.json").write_text(json.dumps(message))
    document = audit_lib.audit_archive(archive)
    assert document["attach"]["source"] == "bus"
    assert document["message_source"] == "bus"
    assert document["attach"]["violations"] == []
    assert document["counts"]["executor_tasks"] == 1
    assert document["counts"]["verdicts"] == 1
    assert document["lead_wrote_code"]["flag"] is True
