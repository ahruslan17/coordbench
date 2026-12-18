"""E20: pipeline mode (design v2, M1) with a fake host daemon.

No model, docker or network: one real task comes from ``build_task.py`` and the
frozen levels are made by ``plan coarsen`` from a hand-made fine plan. A small
thread plays hostd: it answers every bus request with a canned patch, so the
whole send / wait / apply / integration path runs for real.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
CONDITIONS_DIR = SANDBOX / "conditions"
BUILD_TASK = ROOT / "build_task.py"

sys.path.insert(0, str(SANDBOX))
sys.path.insert(0, str(CONDITIONS_DIR))
sys.path.insert(0, str(SANDBOX / "bus"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pipeline as pipeline_lib  # noqa: E402
import plan_tools  # noqa: E402
from test_harness import coarsen_levels, make_fine_plan  # noqa: E402

FORBIDDEN = (
    "coordbench", "benchmark", "experiment", "hidden", "ruslan", "agentbus",
    "granularity", "plan level", "level",
)


def _load_run_module():
    spec = importlib.util.spec_from_file_location("cb_run_e20", SANDBOX / "run.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


run = _load_run_module()


# --------------------------------------------------------------------- fixtures


@pytest.fixture(scope="session")
def task_dir(tmp_path_factory) -> Path:
    """A real type-1 task built by ``build_task.py`` (4 requirements)."""
    out = tmp_path_factory.mktemp("tasks_e20")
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


def level_plans(tmp_path: Path, task_dir: Path, levels=("all", "s4", "s1")) -> Path:
    """Coarsen a hand-made fine plan and freeze the requested levels."""
    fine = make_fine_plan(tmp_path / "source", 8)
    built = coarsen_levels(fine, tmp_path)
    plans_root = tmp_path / "plans"
    target = plans_root / task_dir.name
    for level in levels:
        source = built / level
        assert source.is_dir(), level
        shutil.copytree(source, target / level)
        run.write_plan_sums(target / level)
    return plans_root


# ------------------------------------------------------------------ fake hostd


def new_file_patch(name: str, text: str = "ok\n") -> str:
    lines = text.rstrip("\n").split("\n")
    body = "".join(f"+{line}\n" for line in lines)
    return (
        f"diff --git a/{name} b/{name}\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        f"+++ b/{name}\n"
        f"@@ -0,0 +1,{len(lines)} @@\n"
        f"{body}"
    )


BROKEN_PATCH = (
    "diff --git a/missing.txt b/missing.txt\n"
    "--- a/missing.txt\n"
    "+++ b/missing.txt\n"
    "@@ -1 +1 @@\n"
    "-old\n"
    "+new\n"
)


class FakeHostd(threading.Thread):
    """Writes ``state.json`` and answers each bus request with a canned patch."""

    def __init__(
        self,
        control: Path,
        bus: Path,
        *,
        patches: list[str] | None = None,
        delay: float = 0.0,
    ) -> None:
        super().__init__(daemon=True)
        self.control = Path(control)
        self.bus = Path(bus)
        self.patches = list(patches or [])
        self.delay = float(delay)
        self.requests: list[dict] = []
        self.done = threading.Event()

    def _write_state(self, state: str) -> None:
        run.write_json_atomic(
            self.control / "state.json",
            {"state": state, "container_id": "cid-test", "timeout": False},
        )

    def _stopped(self) -> bool:
        return self.done.is_set() or (self.control / "stop.json").exists()

    def _pause(self) -> bool:
        """Sleep ``delay`` but wake early on stop; True when a reply is due."""
        deadline = time.monotonic() + self.delay
        while time.monotonic() < deadline:
            if self._stopped():
                return False
            time.sleep(0.01)
        return not self._stopped()

    def _answer(self, path: Path) -> None:
        message = json.loads(path.read_text(encoding="utf-8"))
        target = self.bus / "sent" / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(target))
        if not self._pause():
            return
        index = len(self.requests)
        self.requests.append(message)
        patch = self.patches[index] if index < len(self.patches) else ""
        reply_id = f"m_reply_{index}"
        reply_dir = self.bus / "inbox" / reply_id
        payload = {
            "id": reply_id,
            "thread_id": message.get("thread_id"),
            "parent_id": message.get("id"),
            "kind": "result",
            "body": f"done {index}",
            "meta": {
                "usage": {"input": 10, "output": 5},
                "files_changed": [f"A\tstep_{index}.txt"] if patch else [],
                "checks": {"ran": False},
            },
        }
        run.write_json_atomic(reply_dir / "message.json", payload)
        (reply_dir / "patch.diff").write_text(patch, encoding="utf-8")

    def run(self) -> None:  # noqa: D102 - thread body
        started = False
        while not self.done.is_set():
            if (self.control / "stop.json").exists():
                self._write_state("stopped")
                return
            if not started and (self.control / "start.json").exists():
                started = True
                self._write_state("ready")
            for path in sorted((self.bus / "outbox").glob("*.json")):
                self._answer(path)
            time.sleep(0.005)

    def stop(self) -> None:
        self.done.set()
        self.join(5)


# -------------------------------------------------------------------- helpers


def pipeline_spec(
    tmp_path: Path,
    task_dir: Path,
    condition: str,
    plans_root: Path,
    *,
    timeout_s: float = 60.0,
) -> "run.RunSpec":
    return run.spec_from_args(
        run.parse_args(
            [
                "--task", str(task_dir),
                "--condition", condition,
                "--rep", "1",
                "--mode", "pipeline",
                "--timeout", f"{timeout_s:g}",
                "--executor-timeout", "30",
                "--runs-root", str(tmp_path / "runs"),
                "--plans-root", str(plans_root),
                "--image", "coordbench-deepseek:test",
                "--poll-interval", "0.01",
            ]
        )
    )


def run_pipeline(
    tmp_path: Path,
    task_dir: Path,
    plans_root: Path,
    condition: str,
    patches: list[str],
    *,
    timeout_s: float = 60.0,
    delay: float = 0.0,
):
    spec = pipeline_spec(tmp_path, task_dir, condition, plans_root, timeout_s=timeout_s)
    instance = run.Orchestrator(spec, bwrap_version=lambda: "bubblewrap 0.12.0", stop_wait_s=5.0)
    instance.prepare()
    hostd = FakeHostd(instance.control, instance.layout.bus, patches=patches, delay=delay)
    hostd.start()
    try:
        instance.execute()
    finally:
        hostd.stop()
    instance.finalise()
    return instance, hostd


def payload_of(instance) -> dict:
    return json.loads((instance.layout.archive / pipeline_lib.PIPELINE_JSON).read_text())


def manifest_of(instance) -> dict:
    return json.loads((instance.layout.archive / "manifest.json").read_text())


def assert_no_forbidden(bodies: list[str]) -> None:
    for body in bodies:
        lowered = body.lower()
        for word in FORBIDDEN:
            assert word not in lowered, f"forbidden word {word!r} in body:\n{body}"


# ------------------------------------------------------------------ conditions


def test_condition_parsing_accepts_m2_and_rejects_unknown_values():
    parsed = pipeline_lib.parse_condition("g3-m1")
    assert (parsed.generation, parsed.review_mode) == ("G3", "M1")
    assert parsed.condition == "G3-M1"

    reviewed = pipeline_lib.parse_condition("G3-M2")
    assert (reviewed.generation, reviewed.review_mode) == ("G3", "M2")
    assert reviewed.condition == "G3-M2"

    with pytest.raises(pipeline_lib.PipelineError, match="unknown pipeline condition"):
        pipeline_lib.parse_condition("G9-M1")
    with pytest.raises(pipeline_lib.PipelineError, match="unknown review mode"):
        pipeline_lib.parse_condition("G3-M3")

    base = [
        "--task", "/tmp", "--condition", "G3-M2", "--rep", "1",
        "--mode", "pipeline", "--timeout", "60", "--runs-root", "/tmp/runs",
        "--image", "coordbench-deepseek:test",
    ]
    # M2 now resolves the condition; it fails here only because /tmp has no plan.
    with pytest.raises(run.RunError, match="no frozen plan"):
        run.spec_from_args(run.parse_args(base))
    with pytest.raises(run.RunError, match="unknown pipeline condition"):
        run.spec_from_args(run.parse_args(
            [item if item != "G3-M2" else "G9-M1" for item in base]
        ))


def test_resolve_plan_refuses_missing_level_and_flags_a_duplicate(tmp_path, task_dir):
    plans_root = level_plans(tmp_path, task_dir)
    plans = plans_root / task_dir.name

    resolved = pipeline_lib.resolve_plan(task_dir.name, plans_root, "G5")
    assert resolved.level == "s1"
    assert resolved.k == 8
    assert resolved.scale == 1
    assert resolved.sha256 == hashlib.sha256(
        (plans / "s1" / run.SHA256SUMS).read_bytes()
    ).hexdigest()

    # A level that cannot collapse into `all` (s2 of an L = 8 plan) is refused.
    with pytest.raises(pipeline_lib.PipelineError, match="no frozen plan"):
        pipeline_lib.resolve_plan(task_dir.name, plans_root, "G4")

    # L = 8: s8 collapses to the single group of `all`; the level lies inside `all`.
    assert not (plans / "s8").exists()
    collapsed = pipeline_lib.resolve_plan(task_dir.name, plans_root, "G2")
    assert collapsed.level == "s8"
    assert collapsed.k == 1
    assert collapsed.plan_dir == plans / "all"
    assert collapsed.duplicate_of == "all"

    # A frozen s8 identical to `all` is accepted as well and flagged as a duplicate.
    shutil.copytree(plans / "all", plans / "s8")
    run.write_plan_sums(plans / "s8")
    duplicate = pipeline_lib.resolve_plan(task_dir.name, plans_root, "G2")
    assert duplicate.level == "s8"
    assert duplicate.plan_dir == plans / "s8"
    assert duplicate.duplicate_of == "all"


# ------------------------------------------------------------------- full runs


def test_g0_sends_solo_verbatim_and_has_no_plan(tmp_path, task_dir):
    plans_root = tmp_path / "plans"
    spec = pipeline_spec(tmp_path, task_dir, "G0-M1", plans_root)
    assert spec.mode == "pipeline"
    assert spec.pipeline_plan.plan_dir is None
    assert spec.plan_files == {}

    instance = run.Orchestrator(spec, bwrap_version=lambda: "bubblewrap 0.12.0", stop_wait_s=5.0)
    instance.prepare()
    assert not (instance.layout.work / "plan").exists()

    hostd = FakeHostd(
        instance.control, instance.layout.bus,
        patches=[new_file_patch("solo.txt"), new_file_patch("integration.txt")],
    )
    hostd.start()
    try:
        instance.execute()
        assert not (instance.layout.work / "plan").exists()
    finally:
        hostd.stop()
    instance.finalise()

    assert len(hostd.requests) == 2  # solo turn + integration
    assert hostd.requests[0]["meta"]["attach"] == []
    assert hostd.requests[0]["body"] == pipeline_lib.render_solo_body()
    assert hostd.requests[1]["body"] == pipeline_lib.render_integration_body()

    payload = payload_of(instance)
    assert [step["kind"] for step in payload["steps"]] == ["subtask", "integration"]
    assert payload["level"] == "G0" and payload["plan_level"] is None
    manifest = manifest_of(instance)
    assert manifest["mode"] == "pipeline"
    assert manifest["review_mode"] == "M1"
    assert manifest["plan_level"] is None
    assert manifest["n_steps"] == 2 and manifest["n_applied"] == 2
    assert manifest["timeout"] is False
    assert_no_forbidden([request["body"] for request in hostd.requests])


def test_collapsed_level_runs_and_records_the_duplicate(tmp_path, task_dir):
    plans_root = level_plans(tmp_path, task_dir)
    patches = [new_file_patch("collapsed_0.txt"), new_file_patch("collapsed_1.txt")]
    instance, hostd = run_pipeline(tmp_path, task_dir, plans_root, "G2-M1", patches)

    assert len(hostd.requests) == 2  # one subtask + integration
    assert hostd.requests[0]["meta"]["attach"][0] == "plan/graph/all_1.json"
    manifest = manifest_of(instance)
    assert manifest["plan_level"] == "s8"
    assert manifest["plan_k"] == 1
    assert manifest["plan_s"] == 8
    assert manifest["plan_duplicate_of"] == "all"
    assert manifest["n_steps"] == 2
    assert manifest["plan_sha256"] == hashlib.sha256(
        (plans_root / task_dir.name / "all" / "subtasks.json").read_bytes()
    ).hexdigest()


@pytest.mark.parametrize("condition,level", [("G1-M1", "all"), ("G3-M1", "s4"), ("G5-M1", "s1")])
def test_dispatch_order_attachments_and_threads_per_level(tmp_path, task_dir, condition, level):
    plans_root = level_plans(tmp_path, task_dir)
    plan_dir = plans_root / task_dir.name / level
    subtasks = plan_tools.load_subtasks(plan_dir)

    patches = [new_file_patch(f"{level}_{index}.txt") for index in range(len(subtasks) + 1)]
    instance, hostd = run_pipeline(tmp_path, task_dir, plans_root, condition, patches)

    assert len(hostd.requests) == len(subtasks) + 1
    threads = {request["thread_id"] for request in hostd.requests}
    assert len(threads) == len(subtasks) + 1

    for request, item in zip(hostd.requests, subtasks):
        expected = [f"plan/graph/{item['id']}.json"]
        expected += [f"plan/{path}" for path in plan_tools.contract_files(plan_dir, item["id"])]
        assert request["meta"]["attach"] == expected
        # the plan order is the dispatch order
        assert f"plan/graph/{item['id']}.json" == request["meta"]["attach"][0]
        assert item["text"] in request["body"]

    assert hostd.requests[-1]["meta"]["attach"] == []
    assert hostd.requests[-1]["body"] == pipeline_lib.render_integration_body()

    payload = payload_of(instance)
    assert payload["level"] == condition.split("-")[0]
    assert payload["plan_level"] == level
    assert payload["plan_sha256"] == hashlib.sha256(
        (plan_dir / run.SHA256SUMS).read_bytes()
    ).hexdigest()
    assert [step["kind"] for step in payload["steps"]] == ["subtask"] * len(subtasks) + ["integration"]
    assert all(step["applied"] for step in payload["steps"])

    manifest = manifest_of(instance)
    assert manifest["condition"] == condition
    assert manifest["plan_level"] == level
    assert manifest["plan_k"] == len(subtasks)
    assert manifest["plan_s"] == {"all": 8, "s4": 4, "s1": 1}[level]
    assert manifest["plan_fallback"] is False
    assert manifest["n_steps"] == len(subtasks) + 1
    assert manifest["n_applied"] == len(subtasks) + 1
    assert manifest["plan_duplicate_of"] is None
    assert manifest["timeout"] is False
    sums = (instance.layout.archive / "SHA256SUMS").read_text().splitlines()
    listed = {line.split("  ", 1)[1] for line in sums}
    assert pipeline_lib.PIPELINE_JSON in listed
    assert "manifest.json" in listed
    assert_no_forbidden([request["body"] for request in hostd.requests])


def test_non_applying_patch_is_recorded_and_the_run_continues(tmp_path, task_dir):
    plans_root = level_plans(tmp_path, task_dir)
    plan_dir = plans_root / task_dir.name / "s4"
    subtasks = plan_tools.load_subtasks(plan_dir)
    assert len(subtasks) >= 2

    patches = [
        new_file_patch("first.txt"),
        BROKEN_PATCH,
        new_file_patch("integration.txt"),
    ]
    instance, hostd = run_pipeline(tmp_path, task_dir, plans_root, "G3-M1", patches)

    # the integration step is always sent, even after the failed patch
    assert len(hostd.requests) == len(subtasks) + 1
    assert hostd.requests[-1]["body"] == pipeline_lib.render_integration_body()

    steps = payload_of(instance)["steps"]
    assert steps[0]["applied"] is True
    assert steps[1]["applied"] is False
    assert steps[1]["reply_kind"] == "result"
    assert steps[1]["apply_error"] and "does not apply cleanly" in steps[1]["apply_error"]
    assert steps[2]["applied"] is True
    manifest = manifest_of(instance)
    assert manifest["n_steps"] == len(subtasks) + 1
    assert manifest["n_applied"] == len(subtasks)  # one subtask patch failed


def test_empty_patch_is_recorded_without_an_apply(tmp_path, task_dir):
    plans_root = level_plans(tmp_path, task_dir, levels=("s1",))
    subtasks = plan_tools.load_subtasks(plans_root / task_dir.name / "s1")
    patches = [""] * len(subtasks) + [new_file_patch("done.txt")]
    instance, hostd = run_pipeline(tmp_path, task_dir, plans_root, "G5-M1", patches)

    steps = payload_of(instance)["steps"]
    assert all(step["empty_patch"] for step in steps[:-1])
    assert all(step["applied"] is False for step in steps[:-1])
    assert steps[-1]["applied"] is True
    assert len(hostd.requests) == len(subtasks) + 1


def test_emergency_timeout_stops_dispatching_and_still_archives(tmp_path, task_dir):
    plans_root = level_plans(tmp_path, task_dir, levels=("s1",))
    instance, hostd = run_pipeline(
        tmp_path, task_dir, plans_root, "G5-M1", [], timeout_s=0.05, delay=0.3
    )

    # the emergency limit fired while waiting for the first reply: no integration
    assert len(hostd.requests) == 0
    payload = payload_of(instance)
    assert payload["timeout"] is True
    assert len(payload["steps"]) == 1
    assert payload["steps"][0]["reply_kind"] == "timeout"
    assert "emergency wall clock" in payload["steps"][0]["apply_error"]

    assert instance.layout.archive_ready()
    manifest = manifest_of(instance)
    assert manifest["timeout"] is True
    assert manifest["n_steps"] == 1
    assert manifest["n_applied"] == 0
