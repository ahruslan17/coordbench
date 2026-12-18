"""E25: the ticket context — one spec slice per subtask.

No model, docker or network. The plan levels come from ``plan coarsen`` of a
hand-made fine plan; a scripted host daemon answers the bus and snapshots
``work/`` at every turn, so the slice bookkeeping is observed for real.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SANDBOX))
sys.path.insert(0, str(SANDBOX / "conditions"))
sys.path.insert(0, str(SANDBOX / "bus"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from analysis import metrics as metrics_lib  # noqa: E402
import batch as batch_lib  # noqa: E402
import make_runs as make_runs_lib  # noqa: E402
import pipeline as pipeline_lib  # noqa: E402
import plan_tools  # noqa: E402
from test_pipeline import (  # noqa: E402
    level_plans,
    manifest_of,
    new_file_patch,
    payload_of,
    pipeline_spec,
    run,
    task_dir,
)
from test_harness import coarsen_levels, make_fine_plan  # noqa: E402
from test_pipeline_review import (  # noqa: E402
    APPROVE,
    ScriptedHostd,
    changes,
    git,
)

STUB_SPEC = """# Tool
Intro line.

## Global rules
Be nice.

## Requirements

### Requirement 1: alpha
alpha body

### Requirement 2: beta
beta body

### Requirement 3: gamma
gamma body
more gamma

## Appendix
not a requirement
"""


# --------------------------------------------------------------------- fixture


class SnapshotHostd(ScriptedHostd):
    """A scripted host that records ``work/`` and builds each turn's clone.

    The clone follows hostd's ``_new_clone``: ``git clone`` of ``work/`` with
    its full history, ``plan/`` removed, only the listed attachments copied in
    from ``work/`` and committed as ``context``.
    """

    def __init__(
        self,
        control: Path,
        bus: Path,
        *,
        work: Path,
        clones_root: Path | None = None,
        **kwargs,
    ) -> None:
        super().__init__(control, bus, **kwargs)
        self.work = Path(work)
        self.clones_root = Path(clones_root) if clones_root is not None else None
        self.snapshots: list[dict] = []

    def _make_clone(self, message: dict) -> Path | None:
        if self.clones_root is None:
            return None
        self.clones_root.mkdir(parents=True, exist_ok=True)
        clone = self.clones_root / str(message["id"])
        git(
            "clone", "--quiet", "--no-hardlinks", str(self.work), str(clone),
            cwd=self.clones_root,
        )
        if (clone / "plan").exists():
            shutil.rmtree(clone / "plan")
        for rel in (message.get("meta") or {}).get("attach") or []:
            source = self.work / rel
            assert source.is_file(), f"missing attachment: {rel}"
            target = clone / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        if git("status", "--porcelain", cwd=clone).strip():
            git("add", "-A", cwd=clone)
            git(
                "-c", "user.name=Executor",
                "-c", "user.email=executor@localhost",
                "-c", "commit.gpgsign=false",
                "commit", "--quiet", "--no-verify", "-m", "context",
                cwd=clone,
            )
        return clone

    def _answer(self, path: Path) -> None:
        message = json.loads(path.read_text(encoding="utf-8"))
        plan_root = self.work / "plan"
        plan_files = (
            sorted(
                f"plan/{item.relative_to(plan_root).as_posix()}"
                for item in plan_root.rglob("*")
                if item.is_file()
            )
            if plan_root.is_dir()
            else []
        )
        directory = plan_root / "spec"
        self.snapshots.append(
            {
                "message": message,
                "spec_md": (self.work / "spec.md").exists(),
                "plan_files": plan_files,
                "slices": sorted(
                    item.name for item in directory.glob("*") if item.is_file()
                )
                if directory.is_dir()
                else [],
                "clone": self._make_clone(message),
            }
        )
        super()._answer(path)


# ---------------------------------------------------------------- spec slice


def test_spec_slice_keeps_the_general_part_and_only_the_own_sections():
    sliced = pipeline_lib.spec_slice(STUB_SPEC, [1])
    assert sliced.startswith("# Tool\nIntro line.\n\n## Global rules\nBe nice.\n")
    assert "## Requirements\n\n### Requirement 1: alpha\nalpha body" in sliced
    assert "### Requirement 2:" not in sliced
    assert "## Appendix" not in sliced


def test_spec_slice_sorts_requirements_and_stops_at_the_next_heading():
    sliced = pipeline_lib.spec_slice(STUB_SPEC, [3, 1])
    assert sliced.index("### Requirement 1:") < sliced.index("### Requirement 3:")
    assert "### Requirement 2:" not in sliced

    last = pipeline_lib.spec_slice(STUB_SPEC, [3])
    assert "gamma body\nmore gamma" in last
    assert "## Appendix" not in last and "not a requirement" not in last

    # a section that runs to the end of the file keeps its last line
    headless_tail = STUB_SPEC.split("## Appendix")[0]
    assert pipeline_lib.spec_slice(headless_tail, [3]).rstrip("\n").endswith(
        "more gamma"
    )


def test_spec_slice_is_deterministic_and_rejects_bad_input():
    assert pipeline_lib.spec_slice(STUB_SPEC, [2, 1]) == pipeline_lib.spec_slice(
        STUB_SPEC, [1, 2]
    )
    with pytest.raises(pipeline_lib.PipelineError, match="no '## Requirements' heading"):
        pipeline_lib.spec_slice("# Tool\nno requirements\n", [1])
    with pytest.raises(pipeline_lib.PipelineError, match="requirement 4"):
        pipeline_lib.spec_slice(STUB_SPEC, [4])


def test_spec_slice_works_on_a_generated_task(task_dir):
    spec = (task_dir / "spec.md").read_text(encoding="utf-8")
    sliced = pipeline_lib.spec_slice(spec, [2, 4])
    assert "## Requirements" in sliced
    assert "### Requirement 2:" in sliced and "### Requirement 4:" in sliced
    assert "### Requirement 1:" not in sliced
    assert "### Requirement 3:" not in sliced
    assert sliced.splitlines()[0] == spec.splitlines()[0]


# ------------------------------------------------------------------ conditions


def test_ticket_condition_parsing():
    parsed = pipeline_lib.parse_condition("g2-m1-t")
    assert (parsed.generation, parsed.review_mode, parsed.context) == ("G2", "M1", "T")
    assert parsed.condition == "G2-M1-T"

    full = pipeline_lib.parse_condition("G3-M2")
    assert full.context == "F" and full.condition == "G3-M2"

    with pytest.raises(pipeline_lib.PipelineError, match="ticket context"):
        pipeline_lib.parse_condition("G0-M1-T")
    with pytest.raises(pipeline_lib.PipelineError, match="ticket context"):
        pipeline_lib.parse_condition("G1-M2-T")


def test_batch_accepts_the_ticket_suffix(tmp_path):
    assert batch_lib.pipeline_match("g2-m1-t") is not None
    batch_lib.validate_condition("G2-M1-T")

    row = batch_lib.Row("t1", "G2-M1-T", 1)
    assert row.is_pipeline and row.pipeline_level == "G2" and row.needs_fine_plan

    argv = batch_lib.runner_command(
        batch_lib.Row("t1", "G4-M2-T", 1),
        runs_root=tmp_path / "runs",
        tasks_root=tmp_path / "tasks",
        plans_root=None,
    )
    assert argv[argv.index("--mode") + 1] == "pipeline"
    assert argv[argv.index("--condition") + 1] == "G4-M2-T"

    rows = batch_lib.parse_runs(
        "t1,G2-M1-T,1\nt1,APLAN-FINE,1\nt1,G0-M1-T,1\n"
    )
    order = [line.split()[0] for line in batch_lib.Batch(tmp_path).dry_run(rows)]
    assert order.index("t1__G2-M1-T__r1") > order.index("t1__APLAN-FINE__r1")
    # the level dependency of the suffix is unchanged: G0 never waits
    assert "t1__G0-M1-T__r1" in order


# ------------------------------------------------------------------ make runs


def test_make_runs_context_t_and_full_rows():
    ticket = make_runs_lib.v2_rows(["t1"], "core", [1], context="T")
    assert ticket[0] == ("t1", "APLAN-FINE", 1)
    assert [condition for _, condition, _ in ticket[1:]] == [
        "G0-M1", "G0-M2", "G1-M1", "G1-M2",
        "G2-M1-T", "G2-M2-T", "G3-M1-T", "G3-M2-T",
        "G4-M1-T", "G4-M2-T", "G5-M1-T", "G5-M2-T",
    ]
    assert len(ticket) == 13  # one plan row + 4 references + 8 ticket rows

    both = make_runs_lib.v2_rows(["t1"], "core", [1], context="F,T")
    conditions = [condition for _, condition, _ in both]
    assert len(conditions) == 1 + 12 + 8
    assert conditions[13:] == [
        "G2-M1-T", "G2-M2-T", "G3-M1-T", "G3-M2-T",
        "G4-M1-T", "G4-M2-T", "G5-M1-T", "G5-M2-T",
    ]

    explicit_full = make_runs_lib.v2_rows(["t1"], "core", [1], context="F")
    assert explicit_full == make_runs_lib.v2_rows(["t1"], "core", [1])
    assert [condition for _, condition, _ in explicit_full[1:]] == [
        f"G{level}-{mode}"
        for level in range(6)
        for mode in ("M1", "M2")
    ]

    without_plans = make_runs_lib.v2_rows(
        ["t1"], "core", [1], context="T", plan_rows=False
    )
    assert all(condition != "APLAN-FINE" for _, condition, _ in without_plans)
    assert len(without_plans) == 12

    with pytest.raises(make_runs_lib.MakeRunsError, match="unknown context"):
        make_runs_lib.parse_contexts("F,X")


def test_make_runs_cli_context_and_no_plan_rows(tmp_path):
    tasks = tmp_path / "tasks.txt"
    tasks.write_text("t1\n", encoding="utf-8")
    out = tmp_path / "runs.csv"
    proc = subprocess.run(
        [
            sys.executable, str(SANDBOX / "make_runs.py"), "--tasks", str(tasks),
            "--v2", "core", "--context", "T", "--no-plan-rows", "--reps", "1",
            "--out", str(out),
        ],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    lines = out.read_text().splitlines()
    assert lines[0] == "task_id,condition,rep"
    assert "APLAN-FINE" not in out.read_text()
    assert lines[1] == "t1,G0-M1,1"
    assert lines[-1] == "t1,G5-M2-T,1"
    assert len(lines) == 1 + 12

    bad = subprocess.run(
        [
            sys.executable, str(SANDBOX / "make_runs.py"), "--tasks", str(tasks),
            "--conditions", "S0", "--context", "T", "--out", str(out),
        ],
        capture_output=True, text=True, check=False,
    )
    assert bad.returncode == 2
    assert "--context and --no-plan-rows need --v2" in bad.stderr


# ------------------------------------------------------------------ full runs


def run_ticket(
    tmp_path: Path,
    task_dir: Path,
    plans_root: Path,
    condition: str,
    *,
    developer_patches: list[str],
    reviewer_bodies: list[str],
    fix_patches: list[str] | None = None,
):
    spec = pipeline_spec(tmp_path, task_dir, condition, plans_root)
    instance = run.Orchestrator(
        spec, bwrap_version=lambda: "bubblewrap 0.12.0", stop_wait_s=5.0
    )
    instance.prepare()
    hostd = SnapshotHostd(
        instance.control,
        instance.layout.bus,
        work=instance.layout.work,
        clones_root=tmp_path / "clones",
        developer_patches=developer_patches,
        reviewer_bodies=reviewer_bodies,
        fix_patches=list(fix_patches or []),
    )
    hostd.start()
    try:
        instance.execute()
    finally:
        hostd.stop()
    snapshot = tmp_path / "work_snapshot"
    shutil.copytree(instance.layout.work, snapshot, symlinks=True)
    instance.finalise()
    return instance, hostd, snapshot


def slice_attachment(message: dict) -> str | None:
    for path in message["meta"].get("attach") or []:
        if path.startswith("plan/spec/"):
            return path
    return None


# ----------------------------------------------------- stub task and history


STUB_REQUIREMENTS = 8


def stub_spec() -> str:
    parts = [
        "# Stub project",
        "",
        "General introduction line.",
        "",
        "## Global rules",
        "",
        "GLOBAL-RULE-MARKER applies everywhere.",
        "",
        "## Requirements",
        "",
    ]
    for number in range(1, STUB_REQUIREMENTS + 1):
        parts += [
            f"### Requirement {number}: Stub part {number}",
            f"REQ-{number}-BODY unique text of requirement {number}.",
            "",
        ]
    return "\n".join(parts) + "\n"


def stub_task(root: Path) -> Path:
    task = root / "stub-L8-T1"
    (task / "repo" / "pkg").mkdir(parents=True)
    (task / "repo" / "pkg" / "__init__.py").write_text(
        '"""Stub package."""\n', encoding="utf-8"
    )
    (task / "spec.md").write_text(stub_spec(), encoding="utf-8")
    return task


def stub_plans(tmp_path: Path, task_dir: Path) -> Path:
    """An ``s4`` plan of 8 requirements: two subtasks of four requirements each."""
    fine = make_fine_plan(tmp_path / "source", STUB_REQUIREMENTS)
    built = coarsen_levels(fine, tmp_path)
    plans_root = tmp_path / "plans"
    target = plans_root / task_dir.name / "s4"
    shutil.copytree(built / "s4", target)
    run.write_plan_sums(target)
    return plans_root


def requirement_lines(spec_text: str) -> dict[int, list[str]]:
    """Non-empty lines of each ``### Requirement N:`` section."""
    sections: dict[int, list[str]] = {}
    current: int | None = None
    for line in spec_text.splitlines():
        if line.startswith("### Requirement "):
            current = int(line.split()[2].rstrip(":"))
            sections[current] = [line]
        elif line.startswith("## "):
            current = None
        elif current is not None and line.strip():
            sections[current].append(line)
    return sections


def git_history_text(repo: Path) -> str:
    """``git log --all -p`` plus the contents of every ``rev-list --all`` object."""
    log_p = git("log", "--all", "-p", "--no-color", cwd=repo)
    objects = git("rev-list", "--all", "--objects", cwd=repo)
    shas: list[str] = []
    for line in objects.splitlines():
        sha = line.split()[0]
        if sha not in shas:
            shas.append(sha)
    batch = subprocess.run(
        ["git", "cat-file", "--batch"],
        cwd=str(repo),
        input="\n".join(shas) + "\n",
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    assert batch.returncode == 0, batch.stderr
    return "\n".join([log_p, objects, batch.stdout])


def test_ticket_context_history_and_clones_have_no_spec_or_plan(tmp_path):
    task = stub_task(tmp_path)
    plans_root = stub_plans(tmp_path, task)
    plan_dir = plans_root / task.name / "s4"
    subtasks = plan_tools.load_subtasks(plan_dir)
    assert len(subtasks) == 2
    assert subtasks[0]["requirements"] == [1, 2, 3, 4]
    assert subtasks[1]["requirements"] == [5, 6, 7, 8]

    patches = [new_file_patch(f"ticket_{index}.txt") for index in range(len(subtasks) + 1)]
    instance, hostd, work = run_ticket(
        tmp_path,
        task,
        plans_root,
        "G3-M2-T",
        developer_patches=patches,
        reviewer_bodies=[
            changes(1, "ticket_0.txt", "needs a second pass"),
            *[APPROVE] * len(subtasks),
        ],
        fix_patches=[new_file_patch("ticket_0.txt", "v2\n")],
    )

    spec_text = (task / "spec.md").read_text(encoding="utf-8")
    sections = requirement_lines(spec_text)
    assert set(sections) == set(range(1, STUB_REQUIREMENTS + 1))

    # spec.md never reaches work/ (and therefore no clone)
    assert not (work / "spec.md").exists()
    tracked = git("ls-tree", "-r", "--name-only", "HEAD", cwd=work).splitlines()
    assert not any(path == "spec.md" or path.startswith("plan/") for path in tracked)
    staged_paths = git("ls-files", cwd=work).splitlines()
    assert not any(path == "spec.md" or path.startswith("plan/") for path in staged_paths)
    assert all(snapshot["spec_md"] is False for snapshot in hostd.snapshots)

    # T history starts at one root commit of the code; plan/ is ignored.
    roots = git("rev-list", "--max-parents=0", "--all", cwd=work).splitlines()
    assert len(roots) == 1
    root_tree = git("ls-tree", "-r", "--name-only", roots[0], cwd=work).splitlines()
    assert not any(path == "spec.md" or path.startswith("plan/") for path in root_tree)
    assert "pkg/__init__.py" in root_tree
    exclude = (work / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert "/plan/" in exclude and "/spec.md" in exclude
    assert git("status", "--porcelain", cwd=work).strip() == ""

    # work after the run: no spec.md, no plan/subtasks.json, no requirement text
    work_text = git_history_text(work)
    assert "spec.md" not in work_text
    assert "plan/subtasks.json" not in work_text
    for number, lines in sections.items():
        for line in lines:
            assert line not in work_text, f"requirement {number} leaked into work/: {line!r}"
    assert "remove spec" not in git("log", "--format=%s", cwd=work).splitlines()

    # every turn's clone: full history and objects free of the true spec and of
    # every requirement section outside its own slice
    subtasks_by_id = {item["id"]: item for item in subtasks}
    assert len(hostd.snapshots) == len(hostd.requests)
    for snapshot in hostd.snapshots:
        message = snapshot["message"]
        assert snapshot["plan_files"] == sorted(message["meta"].get("attach") or [])
        assert "plan/subtasks.json" not in snapshot["plan_files"]
        clone = snapshot["clone"]
        assert clone is not None and clone.is_dir()
        clone_text = git_history_text(clone)
        assert "spec.md" not in clone_text, message["id"]
        assert "plan/subtasks.json" not in clone_text, message["id"]
        name = slice_attachment(message)
        own = (
            set(subtasks_by_id[name.split("/")[-1][:-3]]["requirements"])
            if name is not None
            else set()
        )
        for number, lines in sections.items():
            if number in own:
                continue
            for line in lines:
                assert line not in clone_text, (
                    f"requirement {number} leaked into the clone of {message['id']}: {line!r}"
                )
        # the own slice itself is what carries the allowed requirement text
        if name is not None:
            own_slice = (clone / "plan" / "spec" / f"{name.split('/')[-1]}").read_text(
                encoding="utf-8"
            )
            for number in own:
                assert f"REQ-{number}-BODY" in own_slice

    developers = [
        message for message in hostd.snapshots if slice_attachment(message["message"])
    ]
    # developers + one extra review round for the first subtask, plus its fix
    assert len(developers) == 2 * len(subtasks) + 2
    assert slice_attachment(hostd.snapshots[-1]["message"]) is None

    # at every turn exactly this subtask's slice exists under plan/spec/
    for snapshot in hostd.snapshots:
        name = slice_attachment(snapshot["message"])
        if name is None:
            assert snapshot["slices"] == []
        else:
            assert snapshot["slices"] == [name.split("/")[-1]]

    # developer bodies and attachments: F attachments plus the named slice
    dev_requests = [
        message
        for message in hostd.requests
        if message["kind"] == "task"
        and "role" not in (message.get("meta") or {})
        and slice_attachment(message)
    ]
    assert len(dev_requests) == len(subtasks)
    for request, item in zip(dev_requests, subtasks):
        attached = pipeline_lib.subtask_attachments(plan_dir, item["id"])
        assert request["body"] == pipeline_lib.render_subtask_ticket_body(
            item["text"], attached, item["id"]
        )
        assert request["meta"]["attach"] == [
            f"plan/{path}" for path in attached
        ] + [f"plan/spec/{item['id']}.md"]
        assert "plan/spec/{}.md".format(item["id"]) in request["body"]
        assert "## Global rules" not in request["body"]

    # reviewer round 1 of subtask 1
    reviews = [
        message
        for message in hostd.requests
        if (message.get("meta") or {}).get("role") == "reviewer"
    ]
    first = subtasks[0]
    attached = pipeline_lib.subtask_attachments(plan_dir, first["id"])
    diff_name = f"{first['id']}_r1.diff"
    assert reviews[0]["body"] == pipeline_lib.render_review_ticket_body(
        first["text"],
        [*attached, f"review/{diff_name}"],
        diff_name,
        first["id"],
    )
    assert "Check the change against these sections of the specification:" in reviews[0]["body"]
    assert reviews[0]["meta"]["attach"] == [
        f"plan/{path}" for path in [*attached, f"review/{diff_name}"]
    ] + [f"plan/spec/{first['id']}.md"]

    # the fix turn of subtask 1 also names its slice
    fixes = [message for message in hostd.requests if message["kind"] == "verdict"]
    assert len(fixes) == 1
    assert fixes[0]["meta"]["attach"] == [f"plan/spec/{first['id']}.md"]

    integration = hostd.requests[-1]
    assert integration["body"] == pipeline_lib.render_integration_ticket_body()
    assert integration["meta"]["attach"] == []

    # records: context and per-step slice fields
    payload = payload_of(instance)
    assert payload["condition"] == "G3-M2-T" and payload["context"] == "T"
    for step in payload["steps"]:
        if step["kind"] == "integration":
            assert step["spec_slice"] is None and step["spec_slice_bytes"] is None
            continue
        assert step["spec_slice"] == f"spec/{step['subtask_id']}.md"
        assert step["spec_slice_bytes"] and step["spec_slice_bytes"] > 0
        if step["kind"] == "subtask":
            expected = pipeline_lib.spec_slice(spec_text, step["requirements"])
            assert step["spec_slice_bytes"] == len(expected.encode("utf-8"))

    manifest = manifest_of(instance)
    assert manifest["context"] == "T"
    assert manifest["review_mode"] == "M2"
    assert not (work / "spec.md").exists()
    assert not list((work / "plan" / "spec").glob("*"))

    # after the integration turn the full plan is back in work/ and archived
    expected_review = {
        f"plan/review/{subtasks[0]['id']}_r1.diff",
        f"plan/review/{subtasks[0]['id']}_r2.diff",
        f"plan/review/{subtasks[1]['id']}_r1.diff",
    }
    expected_plan = {f"plan/{name}" for name in instance.spec.plan_files} | expected_review
    restored = {
        f"plan/{item.relative_to(work / 'plan').as_posix()}"
        for item in (work / "plan").rglob("*")
        if item.is_file()
    }
    assert restored == expected_plan
    archive = instance.layout.archive
    with tarfile.open(archive / "work.tar.gz", "r:gz") as tar:
        archived = sorted(
            member.name[len("work/"):]
            for member in tar.getmembers()
            if member.isfile() and member.name.startswith("work/plan/")
        )
        subtasks_member = tar.extractfile("work/plan/subtasks.json")
        assert subtasks_member is not None
        subtasks_bytes = subtasks_member.read()
    assert archived == sorted(expected_plan)
    assert subtasks_bytes == (plan_dir / "subtasks.json").read_bytes()

    # analysis/metrics.py reads plan/subtasks.json from the archived work tree
    verify_work = tmp_path / "analysis_work"
    (verify_work / "plan").mkdir(parents=True)
    (verify_work / "plan" / "subtasks.json").write_bytes(subtasks_bytes)
    loaded = metrics_lib.load_plan(verify_work)
    assert [item["id"] for item in loaded] == [item["id"] for item in subtasks]
    assert [item["text"] for item in loaded] == [item["text"] for item in subtasks]


def test_full_context_bodies_are_unchanged(tmp_path, task_dir):
    plans_root = level_plans(tmp_path, task_dir)
    plan_dir = plans_root / task_dir.name / "s4"
    subtasks = plan_tools.load_subtasks(plan_dir)

    patches = [new_file_patch(f"full_{index}.txt") for index in range(len(subtasks) + 1)]
    instance, hostd, work = run_ticket(
        tmp_path,
        task_dir,
        plans_root,
        "G3-M2",
        developer_patches=patches,
        reviewer_bodies=[APPROVE] * len(subtasks),
    )

    assert (work / "spec.md").is_file()
    developers = [
        message
        for message in hostd.requests
        if message["kind"] == "task"
        and "role" not in (message.get("meta") or {})
    ][:-1]
    for request, item in zip(developers, subtasks):
        attached = pipeline_lib.subtask_attachments(plan_dir, item["id"])
        assert request["body"] == pipeline_lib.render_subtask_body(item["text"], attached)
        assert "The full specification of this project is in spec.md." in request["body"]

    reviews = [
        message
        for message in hostd.requests
        if (message.get("meta") or {}).get("role") == "reviewer"
    ]
    first = subtasks[0]
    attached = pipeline_lib.subtask_attachments(plan_dir, first["id"])
    diff_name = f"{first['id']}_r1.diff"
    assert reviews[0]["body"] == pipeline_lib.render_review_body(
        first["text"], [*attached, f"review/{diff_name}"], diff_name
    )
    assert "specification in spec.md" in reviews[0]["body"]
    assert hostd.requests[-1]["body"] == pipeline_lib.render_integration_body()

    payload = payload_of(instance)
    assert payload["context"] == "F"
    assert all(step["spec_slice"] is None for step in payload["steps"])
    assert manifest_of(instance)["context"] == "F"

    # F keeps its current commits: spec.md and plan/ are tracked history
    head_tree = git("ls-tree", "-r", "--name-only", "HEAD", cwd=work).splitlines()
    assert "spec.md" in head_tree
    assert "plan/subtasks.json" in head_tree
    subjects = list(reversed(git("log", "--format=%s", cwd=work).splitlines()))
    assert subjects[:2] == ["task", "plan"]
    assert "remove spec" not in subjects
    assert git("show", "HEAD:spec.md", cwd=work) == (task_dir / "spec.md").read_text(
        encoding="utf-8"
    )
    assert "## Requirements" in git("log", "--all", "-p", "--no-color", cwd=work)
