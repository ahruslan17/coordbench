"""E12.3: per-run bus channel (client §1, host daemon §2, prompt §3).

Unit tests use a fake container module: git really runs, but on the host paths
the container would have mounted at /ds and /work. No docker and no model is
called. One integration test (``pytest -m docker``) runs the real container with
``exec_opencode`` replaced by a stub script that edits a file and commits.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BUS = ROOT / "sandbox" / "bus"
CB = BUS / "cb.py"
HOSTD = BUS / "hostd.py"
DEEPSEEK = ROOT / "sandbox" / "deepseek"
BUILD_SH = DEEPSEEK / "build.sh"
VERSIONS = DEEPSEEK / "image" / "VERSIONS.txt"

sys.path.insert(0, str(BUS))
import hostd  # also puts sandbox/deepseek on sys.path

FAKE_KEY = "oc_sk_e12_3_fake_key_must_not_leak_0123456789"
FORBIDDEN = ("coordbench", "benchmark", "experiment", "ruslan", "agentbus", "hidden")


# --------------------------------------------------------------------------- git


def git(*args: str, cwd: Path) -> str:
    proc = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"git {args}: {proc.stderr}"
    return proc.stdout


def git_head(path: Path) -> str:
    return git("rev-parse", "HEAD", cwd=path).strip()


# ------------------------------------------------------------------------ fakes


class FakeContainer:
    """Maps /ds and /work of one container id to the host run directory.

    Git and Python then run for real on the host paths, so clone filtering,
    commits and patches behave exactly as they would through `docker exec`.
    """

    def __init__(self) -> None:
        self.runs: dict[str, Path] = {}
        self.starts: list[dict] = []
        self.stops: list[dict] = []
        self.exec_cmds: list[dict] = []
        self.opencode_calls: list[dict] = []
        self.exec_hook = None
        self.opencode_hook = None
        self.start_error: Exception | None = None
        self.opencode_timeout = False
        self.opencode_text = "done"

    # -- lifecycle ---------------------------------------------------------
    def start(self, run_dir, image, cpus=None, memory=None, pids=None):
        if self.start_error is not None:
            raise self.start_error
        run_dir = Path(run_dir)
        cid = f"cid-{run_dir.name}"
        self.runs[cid] = run_dir
        self.starts.append(
            {"run_dir": run_dir, "image": image, "cpus": cpus, "memory": memory, "pids": pids}
        )
        return cid

    def stop(self, cid, logs_dir, **_kwargs):
        self.stops.append({"cid": cid, "logs_dir": Path(logs_dir)})
        self.runs.pop(cid, None)
        return {"container_id": cid, "logs_dir": str(logs_dir), "copied": True,
                "removed": True, "errors": []}

    # -- exec --------------------------------------------------------------
    def _host_path(self, run_dir: Path, value: str) -> Path:
        for prefix, name in (("/ds", "ds"), ("/work", "work")):
            if value == prefix:
                return run_dir / name
            if value.startswith(prefix + "/"):
                return run_dir / name / value[len(prefix) + 1:]
        return Path(value)

    def exec_cmd(self, cid, cwd, argv, timeout_s=600, env=None):
        run_dir = self.runs.get(cid)
        if run_dir is None:
            raise RuntimeError(f"no such container: {cid}")
        argv = list(argv)
        self.exec_cmds.append({"cid": cid, "cwd": cwd, "argv": argv, "env": dict(env or {})})
        if self.exec_hook is not None:
            override = self.exec_hook(cwd, argv)
            if override is not None:
                return override
        translated = [
            str(self._host_path(run_dir, token))
            if token.startswith(("/ds", "/work"))
            else token
            for token in argv
        ]
        proc = subprocess.run(
            translated, cwd=str(self._host_path(run_dir, cwd)),
            capture_output=True, text=True, timeout=timeout_s or 600, check=False,
            env={**os.environ, **(env or {})},
        )
        return {"exit_code": proc.returncode, "stdout": proc.stdout,
                "stderr": proc.stderr, "timeout": False}

    def exec_opencode(self, cid, cwd, prompt, session_id=None, timeout_s=600, raw_log=None, **_kw):
        run_dir = self.runs.get(cid)
        if run_dir is None:
            raise RuntimeError(f"no such container: {cid}")
        host_cwd = self._host_path(run_dir, cwd)
        self.opencode_calls.append(
            {"cid": cid, "cwd": cwd, "host_cwd": host_cwd, "prompt": prompt,
             "session_id": session_id, "timeout_s": timeout_s, "raw_log": raw_log}
        )
        if self.opencode_hook is not None:
            self.opencode_hook(host_cwd, prompt, session_id)
        session = session_id or f"ses_{len(self.opencode_calls):026d}"
        if raw_log:
            raw_log = Path(raw_log)
            raw_log.parent.mkdir(parents=True, exist_ok=True)
            raw_log.write_text(
                json.dumps({"type": "text", "sessionID": session,
                            "part": {"text": self.opencode_text, "time": {"end": 1}}}) + "\n"
            )
        return {
            "text": self.opencode_text,
            "errors": [],
            "session_id": session,
            "steps": [],
            "usage": {"input": 10, "output": 5, "reasoning": 0, "cache_read": 0,
                      "cache_write": 0, "cost": 0.0},
            "timeout": self.opencode_timeout,
            "exit_code": 124 if self.opencode_timeout else 0,
            "raw_log": str(raw_log or ""),
            "duration_s": 0.01,
        }


# --------------------------------------------------------------------- fixtures


def make_run(tmp_path: Path, run_id: str = "run1", *, mode: str = "pair",
             timeout_s: float | None = None, solo_prompt: str | None = None,
             executor_timeout_s: float | None = None,
             with_plan: bool = True,
             image: str = "coordbench-deepseek:test") -> Path:
    """A live run directory as the orchestrator would create it."""
    run_dir = tmp_path / "live" / run_id
    for name in ("work", "bus", "ds", "logs", "control"):
        (run_dir / name).mkdir(parents=True, exist_ok=True)
    for name in ("outbox", "inbox", "sent", "failed"):
        (run_dir / "bus" / name).mkdir()

    work = run_dir / "work"
    (work / "README.md").write_text("# run\n")
    (work / "app.txt").write_text("base\n")
    if with_plan:
        (work / "plan").mkdir()
        (work / "plan" / "graph.json").write_text('{"nodes": []}\n')
        (work / "plan" / "contract.md").write_text("contract\n")
    (work / "test_smoke.py").write_text("def test_ok():\n    assert True\n")
    git("init", "-q", cwd=work)
    git("config", "user.name", "task", cwd=work)
    git("config", "user.email", "task@localhost", cwd=work)
    git("add", "-A", cwd=work)
    git("commit", "-q", "-m", "task", cwd=work)

    spec = {
        "run_id": run_id,
        "mode": mode,
        "image": image,
        "limits": {"cpus": 1, "memory": "512m", "pids": 128},
    }
    if timeout_s is not None:
        spec["timeout_s"] = timeout_s
    if executor_timeout_s is not None:
        spec["executor_timeout_s"] = executor_timeout_s
    if solo_prompt is not None:
        (run_dir / "solo_prompt.md").write_text(solo_prompt)
        spec["solo_prompt_file"] = "solo_prompt.md"
    (run_dir / "control" / "start.json").write_text(json.dumps(spec))
    return run_dir


def daemon(tmp_path: Path, fake: FakeContainer, max_runs: int = 2, **kwargs) -> hostd.Hostd:
    return hostd.Hostd(tmp_path, max_runs, 0.0, container=fake, inline=True, **kwargs)


def tick(daemon_obj: hostd.Hostd, rounds: int = 3) -> None:
    for _ in range(rounds):
        daemon_obj.tick()


def state_of(run_dir: Path) -> dict:
    return json.loads((run_dir / "control" / "state.json").read_text())


def cb(run_dir: Path, *args: str, check: bool = True, timeout: float = 60) -> subprocess.CompletedProcess:
    env = {**os.environ, "CB_DIR": str(run_dir / "bus"), "CB_WORK": str(run_dir / "work")}
    proc = subprocess.run(
        [sys.executable, str(CB), *args], capture_output=True, text=True, env=env,
        timeout=timeout, check=False,
    )
    if check:
        assert proc.returncode == 0, f"cb {' '.join(args)}\n{proc.stdout}\n{proc.stderr}"
    return proc


def parse_ids(stdout: str) -> dict[str, str]:
    values = dict(re.findall(r"^(id|thread): (\S+)$", stdout, re.MULTILINE))
    assert set(values) == {"id", "thread"}, stdout
    return values


def replies(run_dir: Path) -> list[dict]:
    found = []
    for path in sorted((run_dir / "bus" / "inbox").glob("*/message.json")):
        found.append(json.loads(path.read_text()))
    return found


def only_reply(run_dir: Path) -> tuple[dict, Path]:
    found = replies(run_dir)
    assert len(found) == 1, found
    return found[0], run_dir / "bus" / "inbox" / found[0]["id"]


# ------------------------------------------------------------------ unit tests


def test_send_is_processed_and_reply_has_patch(tmp_path):
    run_dir = make_run(tmp_path)
    fake = FakeContainer()
    fake.opencode_hook = lambda cwd, prompt, session: (cwd / "answer.txt").write_text("fixed\n")
    fake.opencode_text = "Added answer.txt."
    service = daemon(tmp_path, fake)

    service.tick()
    assert state_of(run_dir)["state"] == "ready"
    assert len(fake.starts) == 1

    sent = parse_ids(cb(run_dir, "send", "--body", "Add answer.txt",
                       "--acceptance", "answer.txt exists", "--scope", "answer.txt").stdout)

    tick(service)
    reply, directory = only_reply(run_dir)

    assert reply["parent_id"] == sent["id"]
    assert reply["thread_id"] == sent["thread"]
    assert reply["kind"] == "result"
    assert reply["body"] == "Added answer.txt."
    assert reply["meta"]["timeout"] is False
    assert reply["meta"]["files_changed"] == ["A\tanswer.txt"]
    assert reply["meta"]["usage"]["input"] == 10
    patch = (directory / "patch.diff").read_text()
    assert "answer.txt" in patch and "+fixed" in patch

    # the request moved to sent/, the outbox is empty
    assert list((run_dir / "bus" / "outbox").glob("*")) == []
    assert (run_dir / "bus" / "sent" / f"{sent['id']}.json").exists()

    # the clone dropped plan/ entirely (nothing was attached)
    assert not (run_dir / "ds" / sent["thread"] / "plan").exists()
    assert "Add answer.txt" in fake.opencode_calls[0]["prompt"]
    assert "- answer.txt exists" in fake.opencode_calls[0]["prompt"]

    # logs: raw event stream for the message id plus one usage record
    assert (run_dir / "logs" / "raw" / f"{sent['id']}.jsonl").exists()
    usage = [json.loads(line) for line in
             (run_dir / "logs" / "usage.jsonl").read_text().splitlines()]
    assert usage == [usage[0]]
    assert usage[0]["role"] == "executor"
    assert usage[0]["message_id"] == sent["id"]
    assert usage[0]["thread_id"] == sent["thread"]

    shown = cb(run_dir, "show", reply["id"]).stdout
    assert "Added answer.txt." in shown
    assert "A\tanswer.txt" in shown
    assert "checks: not run" in shown


def test_verdict_reuses_clone_and_session(tmp_path):
    run_dir = make_run(tmp_path)
    fake = FakeContainer()
    fake.opencode_hook = lambda cwd, prompt, session: (cwd / "answer.txt").write_text("fixed\n")
    service = daemon(tmp_path, fake)

    sent = parse_ids(cb(run_dir, "send", "--body", "Add answer.txt").stdout)
    tick(service)
    reply, _ = only_reply(run_dir)

    cb(run_dir, "reply", reply["id"], "--kind", "verdict", "--body", "please change it")
    tick(service)

    assert len(fake.opencode_calls) == 2
    first, second = fake.opencode_calls
    assert second["cwd"] == first["cwd"]
    assert second["session_id"] == "ses_00000000000000000000000001"
    assert second["session_id"] == first["session_id"] or second["session_id"] is not None
    assert replies(run_dir)[0]["thread_id"] == sent["thread"]
    assert "please change it" in second["prompt"]
    assert len(replies(run_dir)) == 2


def test_runs_do_not_see_each_others_messages(tmp_path):
    run_a = make_run(tmp_path, "run_a")
    run_b = make_run(tmp_path, "run_b")
    fake = FakeContainer()
    service = daemon(tmp_path, fake)

    sent_a = parse_ids(cb(run_a, "send", "--body", "task for A").stdout)
    sent_b = parse_ids(cb(run_b, "send", "--body", "task for B").stdout)
    tick(service)

    reply_a, _ = only_reply(run_a)
    reply_b, _ = only_reply(run_b)
    assert reply_a["parent_id"] == sent_a["id"]
    assert reply_b["parent_id"] == sent_b["id"]
    assert sent_a["thread"] not in {reply_b["thread_id"], reply_b["parent_id"]}
    assert len(fake.starts) == 2

    prompts = [call["prompt"] for call in fake.opencode_calls]
    assert len(prompts) == 2
    assert sum("task for A" in prompt for prompt in prompts) == 1
    assert sum("task for B" in prompt for prompt in prompts) == 1


def test_checks_result_is_attached(tmp_path):
    run_dir = make_run(tmp_path)
    fake = FakeContainer()

    def hook(cwd, argv):
        if "pytest" in argv:
            return {"exit_code": 3, "stdout": "1 failed\n", "stderr": "", "timeout": False}
        return None

    fake.exec_hook = hook
    service = daemon(tmp_path, fake)

    sent = parse_ids(cb(run_dir, "send", "--body", "check it", "--checks").stdout)
    tick(service)
    reply, _ = only_reply(run_dir)

    checks = reply["meta"]["checks"]
    assert checks["ran"] is True
    assert checks["exit_code"] == 3
    assert checks["passed"] is False
    assert checks["timeout"] is False
    assert "1 failed" in checks["output"]
    assert any("pytest" in cmd["argv"] for cmd in fake.exec_cmds)

    shown = cb(run_dir, "show", reply["id"]).stdout
    assert "checks: failed (exit 3)" in shown
    assert (run_dir / "bus" / "sent" / f"{sent['id']}.json").exists()


def test_failed_message_goes_to_failed_with_error(tmp_path):
    run_dir = make_run(tmp_path)
    fake = FakeContainer()

    def boom(*_args, **_kwargs):
        raise RuntimeError("container exploded")

    fake.exec_opencode = boom
    service = daemon(tmp_path, fake)

    sent = parse_ids(cb(run_dir, "send", "--body", "will fail").stdout)
    tick(service)

    failed = run_dir / "bus" / "failed"
    assert (failed / f"{sent['id']}.json").exists()
    error = (failed / f"{sent['id']}.error").read_text()
    assert "container exploded" in error
    found = replies(run_dir)
    assert len(found) == 1
    assert found[0]["kind"] == "failed"
    assert found[0]["parent_id"] == sent["id"]
    assert "container exploded" in found[0]["body"]
    assert list((run_dir / "bus" / "sent").glob("*")) == []


def test_context_step_without_plan_or_attachments(tmp_path):
    """No plan/ in the repository and nothing attached: base = clone HEAD."""
    run_dir = make_run(tmp_path, with_plan=False)
    fake = FakeContainer()
    service = daemon(tmp_path, fake)

    sent = parse_ids(cb(run_dir, "send", "--body", "bare task").stdout)
    tick(service)

    reply, _ = only_reply(run_dir)
    assert reply["kind"] == "result"
    assert reply["parent_id"] == sent["id"]
    assert reply["meta"]["files_changed"] == []
    assert list((run_dir / "bus" / "failed").glob("*")) == []

    thread = json.loads(
        (run_dir / "control" / "threads" / f"{sent['thread']}.json").read_text()
    )
    work = run_dir / "work"
    assert thread["base"] == git_head(work)
    clone = run_dir / "ds" / sent["thread"]
    assert not (clone / "plan").exists()
    subjects = git("log", "--format=%s", cwd=clone)
    assert "context" not in subjects.splitlines()


def test_failed_request_is_reported_to_the_lead(tmp_path):
    """A failure writes a `kind: failed` reply, not only bus/failed/."""
    run_dir = make_run(tmp_path, with_plan=False)
    fake = FakeContainer()

    def boom(*_args, **_kwargs):
        raise RuntimeError("container exploded")

    fake.exec_opencode = boom
    service = daemon(tmp_path, fake)

    sent = parse_ids(cb(run_dir, "send", "--body", "will fail").stdout)
    tick(service)

    failed = run_dir / "bus" / "failed"
    assert (failed / f"{sent['id']}.json").exists()
    assert "container exploded" in (failed / f"{sent['id']}.error").read_text()

    reply, directory = only_reply(run_dir)
    assert reply["kind"] == "failed"
    assert reply["parent_id"] == sent["id"]
    assert reply["thread_id"] == sent["thread"]
    assert "container exploded" in reply["body"]
    summary, detail = reply["body"].split("\n\n", 1)
    assert summary == "RuntimeError: container exploded"
    assert len(detail) <= 2000
    assert not (directory / "patch.diff").exists()

    waited = cb(run_dir, "wait", sent["id"], "--timeout", "2", check=False)
    assert waited.returncode == 2
    assert "kind: failed" in waited.stdout
    assert "container exploded" in waited.stdout

    shown = cb(run_dir, "show", reply["id"]).stdout
    assert "kind: failed" in shown
    assert "container exploded" in shown
    assert reply["id"] in cb(run_dir, "inbox").stdout


def test_max_runs_queues_the_third_run(tmp_path):
    runs = [make_run(tmp_path, f"run{i}") for i in (1, 2, 3)]
    fake = FakeContainer()
    service = daemon(tmp_path, fake, max_runs=2)

    service.tick()
    states = [state_of(run)["state"] for run in runs]
    assert states == ["ready", "ready", "queued"]
    assert len(fake.starts) == 2

    (runs[0] / "control" / "stop.json").write_text("{}")
    tick(service)
    assert state_of(runs[0])["state"] == "stopped"
    assert state_of(runs[2])["state"] == "ready"
    assert len(fake.starts) == 3


def test_stop_finishes_the_run_and_removes_the_container(tmp_path):
    run_dir = make_run(tmp_path)
    fake = FakeContainer()
    service = daemon(tmp_path, fake)
    service.tick()

    (run_dir / "control" / "stop.json").write_text("{}")
    tick(service)

    state = state_of(run_dir)
    assert state["state"] == "stopped"
    assert state["timeout"] is False
    assert fake.stops and fake.stops[0]["logs_dir"] == run_dir / "logs"
    assert fake.runs == {}


def test_timeout_stops_the_run_with_the_flag(tmp_path):
    run_dir = make_run(tmp_path, timeout_s=10)
    fake = FakeContainer()
    now = [1000.0]
    service = daemon(tmp_path, fake, clock=lambda: now[0])

    service.tick()
    assert state_of(run_dir)["state"] == "ready"

    now[0] += 11
    tick(service)
    state = state_of(run_dir)
    assert state["state"] == "stopped"
    assert state["timeout"] is True
    assert fake.stops


def test_restart_reattaches_or_marks_lost(tmp_path):
    run_dir = make_run(tmp_path)
    fake = FakeContainer()
    daemon(tmp_path, fake).tick()
    assert state_of(run_dir)["state"] == "ready"

    # a second daemon instance adopts the ready run without starting a new container
    service = daemon(tmp_path, fake)
    tick(service)
    assert state_of(run_dir)["state"] == "ready"
    assert len(fake.starts) == 1

    parse_ids(cb(run_dir, "send", "--body", "after restart").stdout)
    tick(service)
    assert len(replies(run_dir)) == 1

    # container gone -> lost, nothing restarted
    cid = state_of(run_dir)["container_id"]
    fake.runs.pop(cid)
    third = daemon(tmp_path, fake)
    tick(third)
    assert state_of(run_dir)["state"] == "lost"
    assert len(fake.starts) == 1


def test_solo_mode_runs_once_and_fast_forwards_work(tmp_path):
    run_dir = make_run(tmp_path, mode="solo", solo_prompt="do the thing")
    fake = FakeContainer()
    fake.opencode_hook = lambda cwd, prompt, session: (cwd / "solo.txt").write_text("solo\n")
    service = daemon(tmp_path, fake)

    tick(service)
    assert state_of(run_dir)["state"] == "done"
    assert fake.opencode_calls[0]["prompt"] == "do the thing"
    assert fake.opencode_calls[0]["cwd"] == "/ds/solo"
    assert (run_dir / "work" / "solo.txt").read_text() == "solo\n"
    assert "solo.txt" in git("show", "--stat", "HEAD", cwd=run_dir / "work")
    assert list((run_dir / "bus" / "outbox").glob("*")) == []

    tick(service)
    assert len(fake.opencode_calls) == 1


def test_clone_keeps_only_the_attached_plan_files(tmp_path):
    run_dir = make_run(tmp_path)
    fake = FakeContainer()
    seen: dict[str, bool] = {}

    def hook(cwd, prompt, session):
        seen["attached"] = (cwd / "plan" / "graph.json").exists()
        seen["other"] = (cwd / "plan" / "contract.md").exists()
        seen["plan_dir"] = (cwd / "plan").exists()

    fake.opencode_hook = hook
    service = daemon(tmp_path, fake)

    parse_ids(cb(run_dir, "send", "--body", "use the graph",
                 "--attach", "plan/graph.json").stdout)
    tick(service)
    assert seen == {"attached": True, "other": False, "plan_dir": True}

    _reply, directory = only_reply(run_dir)
    patch = (directory / "patch.diff").read_text()
    assert "plan/" not in patch  # nothing committed churn in plan/

    outside = cb(run_dir, "send", "--body", "x", "--attach", "README.md", check=False)
    assert outside.returncode == 1
    assert "outside plan/" in outside.stderr
    assert len(list((run_dir / "bus" / "outbox").glob("*"))) == 0


def test_client_inbox_read_and_wait(tmp_path):
    run_dir = make_run(tmp_path)
    fake = FakeContainer()
    service = daemon(tmp_path, fake)

    sent = parse_ids(cb(run_dir, "send", "--body", "hello").stdout)
    waiting = cb(run_dir, "wait", sent["id"], "--timeout", "0.2", check=False)
    assert waiting.returncode == 2
    assert "timeout" in waiting.stdout

    tick(service)
    reply, _ = only_reply(run_dir)
    assert reply["id"] in cb(run_dir, "inbox").stdout
    assert sent["id"] not in cb(run_dir, "inbox").stdout

    waited = cb(run_dir, "wait", sent["id"], "--timeout", "5")
    assert "report:" in waited.stdout

    cb(run_dir, "read", reply["id"])
    assert cb(run_dir, "inbox").stdout == ""


def test_apply_skips_plan_and_commits_as_executor(tmp_path):
    run_dir = make_run(tmp_path, "run_apply")
    fake = FakeContainer()

    def hook(cwd, prompt, session):
        (cwd / "app.txt").write_text("changed\n")
        (cwd / "plan" / "graph.json").write_text('{"nodes": [1]}\n')

    fake.opencode_hook = hook
    service = daemon(tmp_path, fake)

    parse_ids(cb(run_dir, "send", "--body", "change app",
                 "--attach", "plan/graph.json").stdout)
    tick(service)
    reply, directory = only_reply(run_dir)
    patch = (directory / "patch.diff").read_text()
    assert "app.txt" in patch and "plan/graph.json" in patch

    work = run_dir / "work"
    before = git_head(work)
    applied = cb(run_dir, "apply", reply["id"])

    assert "applied" in applied.stdout
    assert (work / "app.txt").read_text() == "changed\n"
    assert (work / "plan" / "graph.json").read_text() == '{"nodes": []}\n'
    assert git("status", "--porcelain", cwd=work).strip() == ""

    log = git("log", "-1", "--format=%an|%ae|%cn|%ce|%s", cwd=work).strip()
    assert log == "executor|executor@localhost|executor|executor@localhost|apply " + reply["id"]
    assert git_head(work) != before

    # applying the same patch again must fail cleanly and leave work unchanged
    head = git_head(work)
    again = cb(run_dir, "apply", reply["id"], check=False)
    assert again.returncode == 1
    assert "does not apply cleanly" in again.stderr
    assert git_head(work) == head
    assert git("status", "--porcelain", cwd=work).strip() == ""
    assert cb(run_dir, "patch", reply["id"]).stdout == patch


def test_client_output_and_prompt_stay_neutral(tmp_path):
    run_dir = make_run(tmp_path)
    fake = FakeContainer()
    service = daemon(tmp_path, fake)

    sent_out = cb(run_dir, "send", "--body", "neutral task", "--acceptance", "ok").stdout
    sent = parse_ids(sent_out)
    tick(service)
    reply, _ = only_reply(run_dir)
    outputs = [
        sent_out,
        cb(run_dir, "show", reply["id"]).stdout,
        cb(run_dir, "inbox").stdout,
        cb(run_dir, "patch", reply["id"]).stdout,
        cb(run_dir, "wait", sent["id"], "--timeout", "5").stdout,
    ]
    blob = "\n".join(outputs) + fake.opencode_calls[0]["prompt"]
    for word in FORBIDDEN:
        assert word not in blob.lower(), word

    template = (BUS / "executor_prompt.md").read_text()
    assert "{body}" in template and "{acceptance}" in template and "{scope}" in template
    for word in FORBIDDEN:
        assert word not in template.lower(), word


def test_prompt_renders_empty_acceptance_and_scope(tmp_path):
    run_dir = make_run(tmp_path)
    fake = FakeContainer()
    service = daemon(tmp_path, fake)

    parse_ids(cb(run_dir, "send", "--body", "bare task").stdout)
    tick(service)
    prompt = fake.opencode_calls[0]["prompt"]
    assert prompt.count("- (none given)") == 2
    assert "Task:\nbare task\n" in prompt
    assert "Commit your changes to the current branch." in prompt


def test_bus_dir_holds_only_the_four_message_folders(tmp_path):
    """bus/ is writable by the lead: thread state must not live there."""
    run_dir = make_run(tmp_path)
    fake = FakeContainer()
    service = daemon(tmp_path, fake)

    sent = parse_ids(cb(run_dir, "send", "--body", "state must stay hidden").stdout)
    tick(service)
    reply, _ = only_reply(run_dir)
    cb(run_dir, "reply", reply["id"], "--kind", "verdict", "--body", "again")
    tick(service)
    cb(run_dir, "read", reply["id"])

    assert sorted(path.name for path in (run_dir / "bus").iterdir()) == [
        "failed", "inbox", "outbox", "sent",
    ]

    thread_file = run_dir / "control" / "threads" / f"{sent['thread']}.json"
    thread = json.loads(thread_file.read_text())
    assert thread["base"] and thread["session_id"]
    assert sorted(path.name for path in (run_dir / "control").iterdir()) == [
        "start.json", "state.json", "threads",
    ]


def test_executor_timeout_comes_from_start_json(tmp_path):
    explicit = make_run(tmp_path, "run_explicit", executor_timeout_s=7, timeout_s=11)
    from_run = make_run(tmp_path, "run_from_timeout", timeout_s=11)
    from_flag = make_run(tmp_path, "run_from_flag")
    fake = FakeContainer()
    service = daemon(tmp_path, fake, max_runs=4, executor_timeout_s=13)

    for run_dir in (explicit, from_run, from_flag):
        parse_ids(cb(run_dir, "send", "--body", f"timing for {run_dir.name}").stdout)

    tick(service)
    by_run = {
        Path(call["host_cwd"]).parent.parent.name: call["timeout_s"]
        for call in fake.opencode_calls
    }
    assert by_run == {
        "run_explicit": 7.0,
        "run_from_timeout": 11.0,
        "run_from_flag": 13.0,
    }

    # a value that is not a number fails the message instead of guessing
    broken = make_run(tmp_path, "run_broken", executor_timeout_s=1)
    spec = json.loads((broken / "control" / "start.json").read_text())
    spec["executor_timeout_s"] = "soon"
    (broken / "control" / "start.json").write_text(json.dumps(spec))
    sent = parse_ids(cb(broken, "send", "--body", "bad limit").stdout)
    tick(service)
    assert (broken / "bus" / "failed" / f"{sent['id']}.json").exists()
    assert "executor_timeout_s is not a number" in (
        broken / "bus" / "failed" / f"{sent['id']}.error"
    ).read_text()


def test_solo_timeout_uses_the_run_timeout(tmp_path):
    run_dir = make_run(tmp_path, "run_solo", mode="solo", solo_prompt="go",
                       executor_timeout_s=7, timeout_s=11)
    fake = FakeContainer()
    service = daemon(tmp_path, fake, max_runs=1, executor_timeout_s=13)

    tick(service)
    assert state_of(run_dir)["state"] == "done"
    assert fake.opencode_calls[0]["timeout_s"] == 11.0

    make_run(tmp_path, "run_solo_flag", mode="solo", solo_prompt="go")
    service.tick()
    assert fake.opencode_calls[-1]["timeout_s"] == 13.0


# ----------------------------------------------------------------- integration

docker_available = shutil.which("docker") is not None and subprocess.run(
    ["docker", "info"], capture_output=True, text=True, check=False
).returncode == 0


def docker(fn):
    fn = pytest.mark.docker(fn)
    return pytest.mark.skipif(not docker_available, reason="docker is not available")(fn)


def _docker(*args, check=True, timeout=600):
    proc = subprocess.run(["docker", *args], capture_output=True, text=True,
                          timeout=timeout, check=False)
    if check:
        assert proc.returncode == 0, f"docker {args}\n{proc.stdout}\n{proc.stderr}"
    return proc


@pytest.fixture(scope="session")
def image_tag() -> str:
    if not docker_available:
        pytest.skip("docker is not available")
    proc = subprocess.run([str(BUILD_SH)], capture_output=True, text=True,
                          timeout=3600, check=False)
    assert proc.returncode == 0, proc.stderr
    for line in VERSIONS.read_text().splitlines():
        if line.startswith("image_tag:"):
            return line.split(":", 1)[1].strip()
    pytest.fail("image_tag missing from VERSIONS.txt")


STUB = """import pathlib, subprocess

path = pathlib.Path("answer.txt")
text = path.read_text() if path.exists() else ""
path.write_text(text + "stub edit\\n")


def run(*args):
    return subprocess.run(["git", *args], check=True)


run("add", "-A")
if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode != 0:
    run("-c", "user.name=executor", "-c", "user.email=executor@localhost",
        "commit", "-q", "-m", "stub edit")
print("stub turn done")
"""

WRITE = "import sys;open(sys.argv[1],'w',encoding='utf-8').write(sys.argv[2])"


@docker
def test_docker_pair_message_flow(tmp_path, monkeypatch, image_tag):
    """Real container, stub executor turn: no model is called anywhere."""
    import container
    import egress

    monkeypatch.setenv(container.KEY_ENV, FAKE_KEY)
    run_dir = make_run(tmp_path / "flow", "run_int", image=image_tag)
    service_mod = container
    calls: list[dict] = []

    def stub_exec_opencode(cid, cwd, prompt, session_id=None, timeout_s=600, raw_log=None, **_kw):
        assert (run_dir / "ds" / Path(cwd).name / "plan").exists() is False
        container.exec_cmd(cid, cwd, ["python", "-c", WRITE, "/tmp/stub_exec.py", STUB])
        result = container.exec_cmd(cid, cwd, ["python", "/tmp/stub_exec.py"], timeout_s=120)
        assert result["exit_code"] == 0, result
        calls.append({"cwd": cwd, "session_id": session_id, "prompt": prompt})
        session = session_id or "ses_stub0000000000000000001"
        raw = Path(raw_log)
        raw.parent.mkdir(parents=True, exist_ok=True)
        raw.write_text(json.dumps({"type": "text", "sessionID": session,
                                   "part": {"text": "stub report", "time": {"end": 1}}}) + "\n")
        return {"text": "stub report", "errors": [], "session_id": session,
                "steps": [], "usage": {"input": 7, "output": 3, "reasoning": 0,
                                       "cache_read": 0, "cache_write": 0, "cost": 0.0},
                "timeout": False, "exit_code": 0, "raw_log": str(raw), "duration_s": 0.2}

    monkeypatch.setattr(service_mod, "exec_opencode", stub_exec_opencode)
    ipt = egress.make_iptables(egress.helper_image())
    daemon_obj = hostd.Hostd(tmp_path / "flow", 1, 0.0,
                             container=service_mod, inline=True)
    try:
        daemon_obj.tick()
        assert state_of(run_dir)["state"] == "ready"
        cid = state_of(run_dir)["container_id"]
        assert _docker("inspect", "--format", "{{.State.Running}}", cid).stdout.strip() == "true"

        sent = parse_ids(
            cb(run_dir, "send", "--body", "Add answer.txt",
               "--acceptance", "answer.txt exists", "--checks").stdout
        )
        tick(daemon_obj)

        reply, directory = only_reply(run_dir)
        assert reply["parent_id"] == sent["id"]
        assert reply["meta"]["files_changed"] == ["A\tanswer.txt"]
        assert reply["meta"]["checks"]["ran"] is True
        assert reply["meta"]["checks"]["passed"] is True
        assert (directory / "patch.diff").exists()
        assert (run_dir / "logs" / "raw" / f"{sent['id']}.jsonl").exists()
        assert (run_dir / "logs" / "usage.jsonl").read_text().count("\n") == 1
        assert (run_dir / "bus" / "sent" / f"{sent['id']}.json").exists()

        # verdict continues the same clone and the same session
        cb(run_dir, "reply", reply["id"], "--kind", "verdict", "--body", "looks good, extend it")
        tick(daemon_obj)
        assert len(calls) == 2
        assert calls[1]["cwd"] == calls[0]["cwd"]
        assert calls[1]["session_id"] == reply["meta"]["session_id"]

        applied = cb(run_dir, "apply", reply["id"])
        assert "applied" in applied.stdout
        assert (run_dir / "work" / "answer.txt").read_text() == "stub edit\n"

        (run_dir / "control" / "stop.json").write_text("{}")
        tick(daemon_obj)
        assert state_of(run_dir)["state"] == "stopped"
        assert _docker("ps", "-a", "--filter", f"name={container.container_name(run_dir)}",
                       "--format", "{{.ID}}").stdout.strip() == ""
    finally:
        cid = state_of(run_dir).get("container_id") if (run_dir / "control" / "state.json").exists() else None
        if cid:
            container.stop(cid, run_dir / "logs")
        egress.remove_rules(ipt)
        assert FAKE_KEY not in json.dumps(state_of(run_dir))
