"""E21: pipeline review mode M2 with a scripted host daemon.

No model, docker or network. A small thread plays hostd: developer turns return
canned patches, reviewer turns return canned JSON verdicts and fix turns return
the developer's next cumulative patch. The real send / wait / apply path runs.
"""

from __future__ import annotations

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

sys.path.insert(0, str(SANDBOX))
sys.path.insert(0, str(SANDBOX / "conditions"))
sys.path.insert(0, str(SANDBOX / "bus"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pipeline as pipeline_lib  # noqa: E402
from test_pipeline import (  # noqa: E402
    level_plans,
    manifest_of,
    new_file_patch,
    payload_of,
    pipeline_spec,
    run,
    task_dir,
)
from test_sandbox_bus import (  # noqa: E402
    FakeContainer,
    daemon,
    make_run,
    parse_ids,
    tick,
)

APPROVE = '```json\n{"verdict": "approve", "defects": []}\n```'


def changes(requirement: int | None, file: str, problem: str) -> str:
    defect = {"file": file, "problem": problem}
    if requirement is not None:
        defect["requirement"] = requirement
    return "```json\n" + json.dumps({"verdict": "changes", "defects": [defect]}) + "\n```"


def git(*args: str, cwd: Path) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(cwd), capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, f"git {args}: {proc.stderr}"
    return proc.stdout


class ScriptedHostd(threading.Thread):
    """Answers developer, reviewer and fix turns from three separate scripts."""

    def __init__(
        self,
        control: Path,
        bus: Path,
        *,
        developer_patches: list[str],
        reviewer_bodies: list[str],
        fix_patches: list[str],
        developer_body: str = "done",
    ) -> None:
        super().__init__(daemon=True)
        self.control = Path(control)
        self.bus = Path(bus)
        self.developer_patches = list(developer_patches)
        self.reviewer_bodies = list(reviewer_bodies)
        self.fix_patches = list(fix_patches)
        self.developer_body = developer_body
        self.requests: list[dict] = []
        self.done = threading.Event()

    def _write_state(self, state: str) -> None:
        run.write_json_atomic(
            self.control / "state.json",
            {"state": state, "container_id": "cid-test", "timeout": False},
        )

    def _reply(self, message: dict, body: str, patch: str, tokens: dict) -> None:
        index = len(self.requests)
        reply_id = f"m_reply_{index}"
        reply_dir = self.bus / "inbox" / reply_id
        run.write_json_atomic(
            reply_dir / "message.json",
            {
                "id": reply_id,
                "thread_id": message.get("thread_id"),
                "parent_id": message.get("id"),
                "kind": "result",
                "body": body,
                "meta": {
                    "usage": tokens,
                    "files_changed": [f"A\tstep_{index}.txt"] if patch else [],
                    "checks": {"ran": False},
                },
                "created_at": "2026-01-01T00:00:00Z",
            },
        )
        (reply_dir / "patch.diff").write_text(patch, encoding="utf-8")

    def _answer(self, path: Path) -> None:
        message = json.loads(path.read_text(encoding="utf-8"))
        target = self.bus / "sent" / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(target))
        self.requests.append(message)
        role = (message.get("meta") or {}).get("role")
        if role == "reviewer":
            body = (
                self.reviewer_bodies.pop(0)
                if self.reviewer_bodies
                else APPROVE
            )
            self._reply(message, body, "", {"input": 3, "output": 2})
        elif message.get("kind") == "verdict":
            patch = self.fix_patches.pop(0) if self.fix_patches else ""
            self._reply(message, "fixed", patch, {"input": 4, "output": 2})
        else:
            patch = (
                self.developer_patches.pop(0) if self.developer_patches else ""
            )
            self._reply(message, self.developer_body, patch, {"input": 5, "output": 2})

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


def run_reviewed(
    tmp_path: Path,
    task_dir: Path,
    condition: str,
    *,
    developer_patches: list[str],
    reviewer_bodies: list[str],
    fix_patches: list[str] | None = None,
    developer_body: str = "done",
    plans_root: Path | None = None,
):
    spec = pipeline_spec(
        tmp_path,
        task_dir,
        condition,
        plans_root if plans_root is not None else tmp_path / "plans",
    )
    instance = run.Orchestrator(
        spec, bwrap_version=lambda: "bubblewrap 0.12.0", stop_wait_s=5.0
    )
    instance.prepare()
    live_work = instance.layout.work
    base = git("rev-parse", "HEAD", cwd=live_work).strip()
    hostd = ScriptedHostd(
        instance.control,
        instance.layout.bus,
        developer_patches=developer_patches,
        reviewer_bodies=reviewer_bodies,
        fix_patches=list(fix_patches or []),
        developer_body=developer_body,
    )
    hostd.start()
    try:
        instance.execute()
    finally:
        hostd.stop()
    snapshot = tmp_path / "work_snapshot"
    shutil.copytree(live_work, snapshot, symlinks=True)
    instance.finalise()
    return instance, hostd, base, snapshot


def kinds(payload: dict) -> list[str]:
    return [step["kind"] for step in payload["steps"]]


def steps_of(payload: dict, kind: str) -> list[dict]:
    return [step for step in payload["steps"] if step["kind"] == kind]


# ------------------------------------------------------------------- conditions


def test_m2_condition_is_accepted():
    parsed = pipeline_lib.parse_condition("G3-M2")
    assert (parsed.generation, parsed.review_mode) == ("G3", "M2")
    assert parsed.condition == "G3-M2"


# ---------------------------------------------------------------- full M2 runs


def test_g0_approve_in_round_one_and_integration_is_not_reviewed(tmp_path, task_dir):
    sentinel = "DEVELOPER REPORT SENTINEL"
    instance, hostd, base, work = run_reviewed(
        tmp_path,
        task_dir,
        "G0-M2",
        developer_patches=[new_file_patch("part.txt", "v1\n"), new_file_patch("done.txt")],
        reviewer_bodies=[APPROVE],
        developer_body=sentinel,
    )

    assert len(hostd.requests) == 3
    developer, review, integration = hostd.requests
    assert "role" not in (developer.get("meta") or {})
    assert review["meta"]["role"] == "reviewer"
    assert "role" not in (integration.get("meta") or {})

    # The reviewer never sees the developer's report.
    assert sentinel not in review["body"]
    # G0 reviews the whole specification, with the diff attached.
    assert "The part: the whole specification in spec.md." in review["body"]
    assert "plan/review/solo_r1.diff" in review["body"]
    assert review["meta"]["attach"] == ["plan/review/solo_r1.diff"]
    assert integration["body"] == pipeline_lib.render_integration_body()

    payload = payload_of(instance)
    assert kinds(payload) == ["subtask", "review", "integration"]
    subtask = steps_of(payload, "subtask")[0]
    assert subtask["approved"] is True
    assert subtask["review_rounds"] == 1
    review_step = steps_of(payload, "review")[0]
    assert review_step["round"] == 1
    assert review_step["verdict"] == "approve"
    assert review_step["defects"] == []
    assert review_step["thread_id"] == review["thread_id"]
    assert payload["n_reviews"] == 1 and payload["n_fixes"] == 0
    assert manifest_of(instance)["review_mode"] == "M2"

    diff = (work / "plan" / "review" / "solo_r1.diff").read_text()
    first_apply = git("rev-list", "--reverse", f"{base}..HEAD", cwd=work)
    first_apply = first_apply.split()[0]
    expected = git(
        "diff", "--no-color", base, first_apply, "--", ".", ":(exclude)plan",
        cwd=work,
    )
    assert diff == expected


def test_changes_fix_then_approve_brings_work_to_the_developer_tree(tmp_path, task_dir):
    instance, hostd, base, work = run_reviewed(
        tmp_path,
        task_dir,
        "G0-M2",
        developer_patches=[new_file_patch("part.txt", "v1\n"), new_file_patch("done.txt")],
        reviewer_bodies=[
            changes(1, "part.txt", "must say v2"),
            APPROVE,
        ],
        fix_patches=[new_file_patch("part.txt", "v2\n")],
    )

    assert len(hostd.requests) == 5
    _, review1, fix, review2, integration = hostd.requests
    assert fix["kind"] == "verdict"
    assert fix["parent_id"] == hostd.requests[0]["id"]
    assert fix["body"] == pipeline_lib.render_fix_body(
        [{"requirement": 1, "file": "part.txt", "problem": "must say v2"}]
    )
    assert "1. [Requirement 1] part.txt: must say v2" in fix["body"]
    assert "In an earlier review of this part you reported these problems" in review2["body"]
    assert "1. [Requirement 1] part.txt: must say v2" in review2["body"]
    assert review2["meta"]["attach"] == ["plan/review/solo_r2.diff"]
    assert "role" not in (integration.get("meta") or {})

    # after the fix work/ equals the developer's final tree for the subtask
    assert (work / "part.txt").read_text() == "v2\n"
    payload = payload_of(instance)
    assert kinds(payload) == ["subtask", "review", "fix", "review", "integration"]
    subtask = steps_of(payload, "subtask")[0]
    assert subtask["approved"] is True and subtask["review_rounds"] == 2
    fix_step = steps_of(payload, "fix")[0]
    assert fix_step["round"] == 1 and fix_step["applied"] is True
    assert [step["verdict"] for step in steps_of(payload, "review")] == [
        "changes",
        "approve",
    ]
    assert payload["n_reviews"] == 2 and payload["n_fixes"] == 1

    # round 1 keeps the first attempt, round 2 the fixed tree
    review_dir = work / "plan" / "review"
    assert "+v1" in (review_dir / "solo_r1.diff").read_text()
    assert "+v2" in (review_dir / "solo_r2.diff").read_text()
    # The fix patch is cumulative from the thread base, so applying it resets
    # work/ to that base first: the fixed tree is the first commit after it.
    fixes = git("rev-list", "--reverse", f"{base}..HEAD", cwd=work).split()
    fixed_commit = fixes[0]
    expected = git(
        "diff", "--no-color", base, fixed_commit, "--", ".", ":(exclude)plan",
        cwd=work,
    )
    assert (review_dir / "solo_r2.diff").read_text() == expected


def test_two_rounds_then_fix_two_without_a_third_review(tmp_path, task_dir):
    instance, hostd, _, work = run_reviewed(
        tmp_path,
        task_dir,
        "G0-M2",
        developer_patches=[new_file_patch("part.txt", "v1\n"), new_file_patch("done.txt")],
        reviewer_bodies=[
            changes(1, "part.txt", "first problem"),
            changes(2, "part.txt", "second problem"),
        ],
        fix_patches=[
            new_file_patch("part.txt", "v2\n"),
            new_file_patch("part.txt", "v3\n"),
        ],
    )

    # dev, review 1, fix 1, review 2, fix 2, integration: no third review
    assert len(hostd.requests) == 6
    assert [request["meta"].get("role") for request in hostd.requests] == [
        None,
        "reviewer",
        None,
        "reviewer",
        None,
        None,
    ]
    assert "1. [Requirement 2] part.txt: second problem" in hostd.requests[4]["body"]
    assert (work / "part.txt").read_text() == "v3\n"

    payload = payload_of(instance)
    assert kinds(payload) == [
        "subtask", "review", "fix", "review", "fix", "integration",
    ]
    subtask = steps_of(payload, "subtask")[0]
    assert subtask["approved"] is False
    assert subtask["review_rounds"] == 2
    assert len(steps_of(payload, "review")) == 2
    fixes = steps_of(payload, "fix")
    assert [step["round"] for step in fixes] == [1, 2]
    assert all(step["applied"] for step in fixes)
    assert payload["n_reviews"] == 2 and payload["n_fixes"] == 2


def test_malformed_json_is_reasked_once_then_recorded_as_parse_error(tmp_path, task_dir):
    instance, hostd, _, work = run_reviewed(
        tmp_path,
        task_dir,
        "G0-M2",
        developer_patches=[new_file_patch("part.txt"), new_file_patch("done.txt")],
        reviewer_bodies=["I think it is fine.", "Still not JSON."],
    )

    assert len(hostd.requests) == 4  # dev, review, re-ask, integration
    review, reask = hostd.requests[1], hostd.requests[2]
    assert review["meta"]["role"] == "reviewer"
    assert reask["meta"]["role"] == "reviewer"
    assert reask["kind"] == "verdict"
    assert reask["parent_id"] == review["id"]
    assert reask["body"] == pipeline_lib.REVIEW_REASK

    payload = payload_of(instance)
    review_step = steps_of(payload, "review")[0]
    assert review_step["verdict"] == "parse_error"
    # a parse error is treated as an approve and recorded
    assert steps_of(payload, "subtask")[0]["approved"] is True


def test_malformed_json_reasked_then_valid_is_approved(tmp_path, task_dir):
    instance, hostd, _, work = run_reviewed(
        tmp_path,
        task_dir,
        "G0-M2",
        developer_patches=[new_file_patch("part.txt"), new_file_patch("done.txt")],
        reviewer_bodies=["nope", APPROVE],
    )

    assert len(hostd.requests) == 4
    payload = payload_of(instance)
    assert steps_of(payload, "review")[0]["verdict"] == "approve"
    assert steps_of(payload, "subtask")[0]["approved"] is True


def test_review_attachments_include_the_subtask_files_and_the_diff(tmp_path, task_dir):
    plans_root = level_plans(tmp_path, task_dir)
    plan_dir = plans_root / task_dir.name / "s4"
    subtasks = pipeline_lib.plan_tools.load_subtasks(plan_dir)
    first = subtasks[0]

    patches = [new_file_patch(f"s4_{index}.txt") for index in range(len(subtasks) + 1)]
    instance, hostd, _, work = run_reviewed(
        tmp_path,
        task_dir,
        "G3-M2",
        developer_patches=patches,
        reviewer_bodies=[APPROVE] * len(subtasks),
        plans_root=plans_root,
    )

    reviews = [request for request in hostd.requests if request["meta"].get("role") == "reviewer"]
    assert len(reviews) == len(subtasks)
    expected_attachments = [
        f"plan/graph/{first['id']}.json",
        *[f"plan/{path}" for path in pipeline_lib.plan_tools.contract_files(
            plan_dir, first["id"]
        )],
        f"plan/review/{first['id']}_r1.diff",
    ]
    assert reviews[0]["meta"]["attach"] == expected_attachments
    assert f"plan/review/{first['id']}_r1.diff" in reviews[0]["body"]
    # one diff per subtask, each named after it
    names = {path.name for path in (work / "plan" / "review").glob("*.diff")}
    assert names == {f"{item['id']}_r1.diff" for item in subtasks}


def test_m1_has_no_reviews_and_keeps_subtask_approved_null(tmp_path, task_dir):
    instance, hostd, _, work = run_reviewed(
        tmp_path,
        task_dir,
        "G0-M1",
        developer_patches=[new_file_patch("part.txt"), new_file_patch("done.txt")],
        reviewer_bodies=[],
    )

    assert len(hostd.requests) == 2
    assert all("role" not in (request.get("meta") or {}) for request in hostd.requests)
    payload = payload_of(instance)
    assert kinds(payload) == ["subtask", "integration"]
    subtask = steps_of(payload, "subtask")[0]
    assert subtask["approved"] is None
    assert subtask["review_rounds"] == 0
    assert payload["n_reviews"] == 0 and payload["n_fixes"] == 0
    assert manifest_of(instance)["review_mode"] == "M1"


# ------------------------------------------------------------------ hostd role


def test_hostd_uses_the_reviewer_wrapper_only_for_role_reviewer(tmp_path):
    run_dir = make_run(tmp_path, "run_review")
    fake = FakeContainer()
    service = daemon(tmp_path, fake)
    tick(service)
    assert service.runs[run_dir.name].state == "ready"

    bus = pipeline_lib.RunBus(
        run_dir / "bus",
        run_dir / "work",
        clock=time.time,
        sleep=time.sleep,
        poll_interval=0.01,
    )
    bus.send("please review this", role="reviewer")
    tick(service)
    reviewer_prompt = fake.opencode_calls[-1]["prompt"]
    assert reviewer_prompt.startswith(
        "You are a code reviewer working in the git repository in the current directory."
    )
    assert "please review this" in reviewer_prompt
    assert "You are a software developer" not in reviewer_prompt

    parse_ids(
        subprocess.run(
            [sys.executable, str(SANDBOX / "bus" / "cb.py"), "send", "--body", "develop this"],
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "CB_DIR": str(run_dir / "bus"),
                "CB_WORK": str(run_dir / "work"),
            },
            check=True,
        ).stdout
    )
    tick(service)
    developer_prompt = fake.opencode_calls[-1]["prompt"]
    assert developer_prompt.startswith(
        "You are a software developer working in the git repository in the current directory."
    )
