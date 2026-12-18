#!/usr/bin/env python3
"""E12.4: run orchestrator, side that runs in the cage as user ``cage``.

    python sandbox/run.py --task tasks_out/<task_id> --condition <name> --rep <k> \\
        --mode pair|solo --opus-cmd-file <json argv> | --solo-prompt-file <f> \\
        --timeout 7200 --runs-root /home/ruslan/personal/coordbench-runs

One call drives one run: it builds ``live/<run_id>/work`` from the task, writes
``control/start.json``, waits for the host daemon (``sandbox/bus/hostd.py``) to
start the DeepSeek container, runs the Opus sandbox, writes ``control/stop.json``,
collects the Opus logs, scans for the Claude token, archives the run and deletes
``live/<run_id>/``. Steps from the stop request on also run after an error or
Ctrl-C (try/finally in ``main``); a crash before ``COMPLETE`` leaves the live
directory in place.

No model is called here: the Opus command comes from ``--opus-cmd-file`` and the
executor side is the host daemon's business.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

HERE = Path(__file__).resolve().parent
for _path in (HERE, HERE / "opus", HERE / "conditions"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import opus_sandbox  # noqa: E402
import pipeline as pipeline_lib  # noqa: E402
import plan_tools  # noqa: E402
import render as render_lib  # noqa: E402
from probe import probe as probe_lib  # noqa: E402
from probe import runner as probe_runner  # noqa: E402
from runlib import archive as archive_lib  # noqa: E402
from runlib import layout as layout_lib  # noqa: E402
from runlib import manifest as manifest_lib  # noqa: E402
from runlib import secrets  # noqa: E402
from runlib import work as work_lib  # noqa: E402

START = "start.json"
STOP = "stop.json"
STATE = "state.json"
SOLO_PROMPT = "solo_prompt.md"
DEFAULT_EXECUTOR_TIMEOUT_S = 1800.0
STOP_WAIT_S = 300.0
QUEUE_LOG_S = 60.0
ERROR_STATES = ("failed", "lost")

PLANS_DIRNAME = "plans"
PLAN_DIRNAME = "plan"
TICKET_PLAN_DIRNAME = "plan_source"
SHA256SUMS = "SHA256SUMS"
APLAN_MODE = "aplan"
PIPELINE_MODE = "pipeline"
PIPELINE_JSON = pipeline_lib.PIPELINE_JSON
APLAN_FINE = "APLAN-FINE"
FINE_LEVEL = "fine"
OPUS_STREAM = "stream.jsonl"
OPUS_STDERR = "stderr.txt"
STATUS_RE = re.compile(r"STATUS:\s*(DONE|GAVE_UP)")

PROBE_SOURCE = HERE / "probe" / "probe.py"
PROBE_FILE = "probe.py"
PROBE_OPUS_PATH = "/opt/bus/probe.py"
PROBE_TINY_TASK = "Tiny task: create probe-answer.txt with the word ok in it."
PROBE_WAIT_S = 900.0


class RunError(RuntimeError):
    """A run cannot continue (bad input, failed host side, failed egress check)."""


# ------------------------------------------------------------------------ utils


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(dict(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp, path)


def parse_opus_cmd_file(path: Path) -> list[str]:
    """Read the Opus argv from JSON: either a list or ``{"argv": [...]}``."""
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RunError(f"cannot read --opus-cmd-file {path}: {exc}") from exc
    argv = payload.get("argv") if isinstance(payload, dict) else payload
    if not isinstance(argv, list) or not argv or not all(isinstance(item, str) for item in argv):
        raise RunError("--opus-cmd-file must contain a non-empty JSON list of strings")
    return list(argv)


def last_status(path: Path) -> str | None:
    """The final ``STATUS: DONE|GAVE_UP`` of the stream log (E14 §2)."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    matches = STATUS_RE.findall(text)
    return matches[-1] if matches else None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_plan_sums(directory: Path) -> Path:
    """``SHA256SUMS`` for a frozen plan, the same shape as an archive."""
    directory = Path(directory)
    names = sorted(
        path.relative_to(directory).as_posix()
        for path in directory.rglob("*")
        if path.is_file() and path.name != SHA256SUMS
    )
    lines = [f"{sha256_file(directory / name)}  {name}" for name in names]
    path = directory / SHA256SUMS
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def probe_opus_argv() -> list[str]:
    """``--probe`` Opus command: run the probe, then one tiny bus task (§3)."""
    cb = "/opt/bus/cb"
    script = (
        f"python3 {PROBE_OPUS_PATH}\n"
        "probe_rc=$?\n"
        f"msg=$({cb} send --body {shlex.quote(PROBE_TINY_TASK)})\n"
        "id=$(printf '%s\\n' \"$msg\" | sed -n 's/^id: //p')\n"
        "thread=$(printf '%s\\n' \"$msg\" | sed -n 's/^thread: //p')\n"
        "printf 'sent %s on %s\\n' \"$id\" \"$thread\"\n"
        f"{cb} wait \"$id\" --timeout {PROBE_WAIT_S:g}\n"
        "wait_rc=$?\n"
        "if [ \"$probe_rc\" -ne 0 ] || [ \"$wait_rc\" -ne 0 ]; then exit 1; fi\n"
        "exit 0\n"
    )
    return ["/bin/sh", "-c", script]


# ------------------------------------------------------------------------- spec


@dataclass
class RunSpec:
    """Everything one run needs; converted to ``control/start.json`` plus hooks."""

    task_dir: Path
    condition: str
    rep: int
    mode: str
    runs_root: Path
    timeout_s: float
    executor_timeout_s: float = DEFAULT_EXECUTOR_TIMEOUT_S
    image: str = ""
    limits: Mapping[str, Any] = field(
        default_factory=lambda: {"cpus": "2", "memory": "2g", "pids": 512}
    )
    opus_argv: Sequence[str] = ()
    solo_prompt: Path | None = None
    token_file: Path | None = None
    claude_dir: str = opus_sandbox.DEFAULT_CLAUDE_DIR
    poll_interval: float = 2.0
    probe: bool = False
    # E14 §2: rendered conditions (prompt from sandbox/conditions/render.py)
    prompt: str | None = None
    plan_files: Mapping[str, bytes] = field(default_factory=dict)
    plans_root: Path | None = None
    capture_opus: bool = False
    # E20: pipeline mode, condition and the frozen plan it dispatches
    pipeline: pipeline_lib.PipelineCondition | None = None
    pipeline_plan: pipeline_lib.PlanLevel | None = None

    @property
    def task_id(self) -> str:
        return Path(self.task_dir).name

    @property
    def run_id(self) -> str:
        return layout_lib.run_id_for(self.task_id, self.condition, self.rep)

    @property
    def plans_dir(self) -> Path:
        root = Path(self.plans_root) if self.plans_root else Path(self.runs_root) / PLANS_DIRNAME
        return root / self.task_id

    @property
    def plan_level(self) -> str | None:
        return render_lib.condition_level(self.condition)

    @property
    def is_aplan_fine(self) -> bool:
        return render_lib.condition_base(self.condition) == APLAN_FINE

    def validate(self) -> None:
        if self.mode not in ("pair", "solo", APLAN_MODE, PIPELINE_MODE):
            raise RunError(
                f"--mode must be pair, solo, aplan or pipeline, got {self.mode!r}"
            )
        if float(self.timeout_s) <= 0:
            raise RunError("--timeout must be positive")
        if float(self.executor_timeout_s) <= 0:
            raise RunError("--executor-timeout must be positive")
        if not Path(self.task_dir).is_dir():
            raise RunError(f"task directory does not exist: {self.task_dir}")
        if self.mode == PIPELINE_MODE:
            if self.pipeline is None or self.pipeline_plan is None:
                raise RunError(
                    "--mode pipeline needs --condition <G>-<M> with G in "
                    + ", ".join(pipeline_lib.GENERATIONS)
                )
            return
        if self.probe:
            if self.mode != "pair":
                raise RunError("--probe runs a full pair run; --mode must be pair")
            if not self.opus_argv:
                raise RunError("--probe needs the probe Opus command (set by probe_opus_argv)")
        if self.mode in ("pair", APLAN_MODE):
            if not self.opus_argv:
                raise RunError("--opus-cmd-file is required in pair mode")
            if not self.token_file:
                raise RunError("--token-file is required in pair mode")
        else:
            if self.prompt is None:
                if not self.solo_prompt or not Path(self.solo_prompt).is_file():
                    raise RunError("--solo-prompt-file is required in solo mode")


# ------------------------------------------------------------------ orchestrator


class Orchestrator:
    """The whole run; every external step is a hook so tests need no bwrap/docker."""

    def __init__(
        self,
        spec: RunSpec,
        *,
        opus: Any = None,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
        log: Callable[[str], None] | None = None,
        bwrap_version: Callable[[], str | None] | None = None,
        stop_wait_s: float = STOP_WAIT_S,
    ) -> None:
        self.spec = spec
        self.run_id = spec.run_id
        self.layout = layout_lib.Layout(Path(spec.runs_root), self.run_id)
        self.opus = opus or opus_sandbox
        self.clock = clock
        self.sleep = sleep
        self.log = log or (lambda text: print(f"run {self.run_id}: {text}", file=sys.stderr))
        self.bwrap_version = bwrap_version or manifest_lib.bwrap_version
        self.stop_wait_s = float(stop_wait_s)

        self.started_at: str | None = None
        self.ended_at: str | None = None
        self.work_info: dict[str, Any] = {}
        self.exit_codes: dict[str, int | None] = {"opus": None}
        self.timeouts: dict[str, bool] = {"opus": False, "run": False}
        self.state: dict[str, Any] = {}
        self.error: str | None = None
        self.secret_scan: dict[str, Any] = {}
        # probe.json payloads of a `--probe` run, collected before the archive
        self.probe_checks: dict[str, Any] = {}
        # E14 §2: outcome of freezing an APLAN run's work/plan/
        self.plan_freeze: dict[str, Any] = {}
        # E20: the payload of a pipeline run's pipeline.json
        self.pipeline_state: dict[str, Any] = {}
        # E25: full plan kept outside work/ in the ticket context
        self.plan_source: Path | None = None

        self._home: Path | None = None
        self._meta: Path | None = None
        self._home_prepared = False
        self._stop_written = False
        self._started_epoch: float | None = None

    # ------------------------------------------------------------------ files

    @property
    def control(self) -> Path:
        return self.layout.control

    def state_payload(self) -> dict[str, Any]:
        return read_json(self.control / STATE)

    def write_start(self) -> None:
        start: dict[str, Any] = {
            "run_id": self.run_id,
            "task_id": self.spec.task_id,
            "condition": self.spec.condition,
            "rep": int(self.spec.rep),
            # The pipeline orchestrator plays the lead's part: hostd must serve
            # the bus exactly as for an Opus-led pair run.
            "mode": "pair" if self.spec.mode == PIPELINE_MODE else self.spec.mode,
            "image": self.spec.image,
            "limits": dict(self.spec.limits),
            "timeout_s": float(self.spec.timeout_s),
            "executor_timeout_s": float(self.spec.executor_timeout_s),
        }
        if self.spec.mode == "solo":
            target = self.control / SOLO_PROMPT
            target.parent.mkdir(parents=True, exist_ok=True)
            if self.spec.prompt is not None:
                target.write_text(self.spec.prompt + "\n", encoding="utf-8")
            else:
                shutil.copy2(str(self.spec.solo_prompt), str(target))
            start["solo_prompt_file"] = f"control/{SOLO_PROMPT}"
        write_json_atomic(self.control / START, start)

    def write_plan_files(self) -> None:
        """Place the frozen plan files under ``work/plan/`` (E14 §2, mode A)."""
        if not self.spec.plan_files:
            return
        plan_dir = self.layout.work / PLAN_DIRNAME
        for name, content in self.spec.plan_files.items():
            path = plan_dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        if self.spec.mode == PIPELINE_MODE and self.spec.pipeline_plan is not None:
            # E20 §3.1: every subtask's graph fragment must be attachable.
            for item in plan_tools.load_subtasks(plan_dir):
                plan_tools.write_fragment(plan_dir, item["id"])
        work_lib.commit(self.layout.work, "plan")
        self.log(f"placed {len(self.spec.plan_files)} plan file(s) under work/{PLAN_DIRNAME}/")

    def prepare_ticket_history(self) -> None:
        """E25: the ticket context keeps the full plan outside ``work/``.

        The full frozen plan (with every graph fragment) is saved under the
        run's ``control/`` directory; ``work/`` is rebuilt as one root commit of
        the code and its ``plan/`` directory is emptied. The pipeline stages
        only the current turn's attachments into ``work/plan/``.
        """
        if self.spec.mode != PIPELINE_MODE or self.spec.pipeline is None:
            return
        if self.spec.pipeline.context != "T":
            return
        work_plan = self.layout.work / PLAN_DIRNAME
        source = self.control / TICKET_PLAN_DIRNAME
        if source.exists():
            shutil.rmtree(source)
        if work_plan.is_dir():
            shutil.copytree(work_plan, source)
        commit = work_lib.rebuild_code_only(self.layout.work)
        if work_plan.is_dir():
            shutil.rmtree(work_plan)
        self.work_info["commit"] = commit
        self.plan_source = source
        self.log(
            "rebuilt work/ without spec.md or plan/ in history; "
            f"full plan kept in control/{TICKET_PLAN_DIRNAME} (ticket context)"
        )

    def write_stop(self) -> None:
        if self._stop_written:
            return
        write_json_atomic(
            self.control / STOP,
            {"run_id": self.run_id, "requested_at": now_iso()},
        )
        self._stop_written = True
        self.log("stop requested")

    # ------------------------------------------------------------------ steps

    def prepare(self) -> None:
        """§1.1–§1.4: layout, work repository, plan files, start.json."""
        self.layout.create()
        if self.spec.probe:
            # The executor stub runs /ds/probe.py: the same file as the Opus side.
            shutil.copy2(str(PROBE_SOURCE), str(self.layout.ds / PROBE_FILE))
        self._started_epoch = self.clock()
        self.started_at = now_iso()
        self.work_info = work_lib.build(self.spec.task_dir, self.layout.work)
        self.write_plan_files()
        self.prepare_ticket_history()
        if self.spec.mode != APLAN_MODE:
            # APLAN has no bus and no DeepSeek container: no start.json means
            # hostd never discovers (and never starts a container for) this run.
            self.write_start()
        self.log(
            f"prepared work ({self.work_info['task_type']} type, "
            f"commit {self.work_info['commit'][:12]})"
        )

    def execute(self) -> None:
        """§1.4–§1.6: wait for the host side, run Opus, ask for a stop."""
        if self.spec.mode == APLAN_MODE:
            self.run_opus()
            return
        target = ("ready",) if self.spec.mode in ("pair", PIPELINE_MODE) else ("done",)
        state = self.wait_for(target, None, "start")
        if state is None:
            raise RunError("host daemon never reached " + "/".join(target))
        if self.spec.mode == "pair":
            self.run_opus()
        if self.spec.mode == PIPELINE_MODE:
            self.run_pipeline()
        self.write_stop()
        self.wait_stopped()

    def run_pipeline(self) -> None:
        """E20 §3: dispatch the frozen plan on the bus, then the integration turn."""
        if self.spec.pipeline is None or self.spec.pipeline_plan is None:
            raise RunError("pipeline mode is missing its condition or plan")
        driver = pipeline_lib.Pipeline(
            condition=self.spec.pipeline,
            plan=self.spec.pipeline_plan,
            run_dir=self.layout.live,
            bus=self.layout.bus,
            work=self.layout.work,
            timeout_s=float(self.spec.timeout_s),
            executor_timeout_s=float(self.spec.executor_timeout_s),
            clock=self.clock,
            sleep=self.sleep,
            poll_interval=float(self.spec.poll_interval),
            spec_text=self.pipeline_spec_text(),
            plan_source=self.plan_source,
            log=self.log,
        )
        self.pipeline_state = driver.run()
        if self.pipeline_state.get("timeout"):
            self.timeouts["run"] = True

    def pipeline_spec_text(self) -> str | None:
        """The task's spec.md for the ticket context (E25 §3.1)."""
        if self.spec.pipeline is None or self.spec.pipeline.context != "T":
            return None
        path = Path(self.spec.task_dir) / work_lib.SPEC
        try:
            return path.read_text(encoding="utf-8")
        except OSError as exc:
            raise RunError(f"cannot read {path} for the ticket context: {exc}") from exc

    def run_opus(self) -> None:
        """§1.5: one Claude Code command inside the E12.1 sandbox."""
        if not self.opus.egress_check_ok():
            raise RunError("egress.sh --check failed; refusing to start the Opus sandbox")
        meta = Path(getattr(self.opus, "META_ROOT", opus_sandbox.META_ROOT)) / self.run_id
        home = Path(getattr(self.opus, "HOME_ROOT", opus_sandbox.HOME_ROOT)) / self.run_id
        if home.exists():
            # a crash of an earlier process may leave an exp-owned HOME behind
            subprocess.run(["sudo", "-n", "rm", "-rf", str(home)], check=False)
        hosts = self.opus.hosts_for(
            list(getattr(self.opus, "DEFAULT_HOSTS", opus_sandbox.DEFAULT_HOSTS))
        )
        self.opus.write_run_files(meta, hosts_text=hosts)
        env = self.opus.prepare_home(
            home,
            str(self.spec.token_file),
            dict(getattr(self.opus, "DEFAULT_SETTINGS", opus_sandbox.DEFAULT_SETTINGS)),
        )
        self._home, self._meta, self._home_prepared = home, meta, True
        cfg = self.opus.make_config(
            self.layout.live,
            env=env,
            command=list(self.spec.opus_argv),
            claude_dir=self.spec.claude_dir,
            meta=meta,
        )
        self.log("starting the Opus sandbox")
        if self.spec.capture_opus:
            result = self.run_opus_captured(cfg)
        else:
            result = self.opus.run(cfg, float(self.spec.timeout_s))
        self.exit_codes["opus"] = result.get("exit_code")
        self.timeouts["opus"] = bool(result.get("timeout"))
        self.log(
            f"Opus exited {result.get('exit_code')} "
            f"(timeout={self.timeouts['opus']}, {result.get('duration_s')}s)"
        )

    def run_opus_captured(self, cfg: Any) -> dict[str, Any]:
        """Run Opus with stdout/stderr written by the orchestrator, outside the bubble."""
        target = self.layout.logs / "opus"
        target.mkdir(parents=True, exist_ok=True)
        stream_path = target / OPUS_STREAM
        stderr_path = target / OPUS_STDERR
        with stream_path.open("wb") as stream, stderr_path.open("wb") as stderr:

            def popen(command: Sequence[str], **kwargs: Any) -> subprocess.Popen:
                return subprocess.Popen(command, stdout=stream, stderr=stderr, **kwargs)

            argv = self.opus.build_argv(cfg)
            return self.opus.run_argv(argv, float(self.spec.timeout_s), popen=popen)

    # ------------------------------------------------------------- host state

    def wait_for(self, states: Sequence[str], limit: float | None, what: str) -> str | None:
        """Poll ``control/state.json``; ``None`` means the limit expired first."""
        started = self.clock()
        last_log = started
        while True:
            payload = self.state_payload()
            state = str(payload.get("state") or "")
            if state in ERROR_STATES:
                self.state = payload
                detail = payload.get("error") or state
                raise RunError(f"host side reports {state}: {detail}")
            if state in states:
                self.state = payload
                return state
            now = self.clock()
            if limit is not None and now - started > limit:
                self.state = payload
                self.log(f"no {what} after {limit:g}s (state={state or 'none'})")
                return None
            if limit is None and now - last_log >= QUEUE_LOG_S:
                last_log = now
                self.log(f"waiting for {what}: state={state or 'none'} ({now - started:.0f}s)")
            self.sleep(float(self.spec.poll_interval))

    def wait_stopped(self) -> bool:
        if self._stop_written:
            state = str(self.state_payload().get("state") or "")
            if state == "stopped":
                self.state = self.state_payload()
                return True
        if self.wait_for(("stopped",), self.stop_wait_s, "stop") is None:
            self.timeouts["run"] = True
            return False
        return True

    def _ensure_stopped(self) -> None:
        """Best-effort stop used by ``finalise`` after an error or Ctrl-C."""
        if self.spec.mode == APLAN_MODE:
            return
        try:
            self.write_stop()
        except OSError as exc:
            self.log(f"cannot write stop.json: {exc}")
            return
        state = str(self.state_payload().get("state") or "")
        if state in ("stopped", "failed", "lost", "new", "queued", ""):
            return
        if self.timeouts["run"]:
            return
        if state in ("ready", "done"):
            self.wait_stopped()

    # ------------------------------------------------------------ finalisation

    def collect_logs(self) -> None:
        if not self._home_prepared or self._home is None:
            return
        self.opus.collect(self._home, self.layout.logs, meta_dir=self._meta)
        self._home_prepared = False
        self.log("collected the Opus session logs")

    def scan_secrets(self) -> dict[str, Any]:
        """§1.7: the Claude token in ``work/`` (files + git objects) and ``logs/``."""
        state = self.state_payload()
        key_leak = state.get("key_leak")
        token_file = self.spec.token_file
        if not token_file:
            self.secret_scan = {"token": {"scanned": False}, "key_leak": key_leak}
            return self.secret_scan
        token = self.opus.read_token(str(token_file))
        result = secrets.scan(
            {"work": self.layout.work, "logs": self.layout.logs, "bus": self.layout.bus},
            token,
            git_repos=[self.layout.work],
        )
        redacted = secrets.redact(
            {"logs": self.layout.logs, "bus": self.layout.bus}, token
        )
        self.secret_scan = {
            "token": {
                "scanned": True,
                "leak": bool(result["leak"]),
                "hits": list(result["hits"]),
                "git_hits": list(result["git_hits"]),
                "redacted": redacted,
            },
            "key_leak": key_leak,
        }
        if result["leak"]:
            self.log(f"secret leak detected: {len(result['hits'])} file(s), "
                     f"{len(result['git_hits'])} repository(ies)")
        return self.secret_scan

    def plan_manifest_fields(self) -> dict[str, Any]:
        """Granularity fields of the plan this run uses (E17 §2, read by E15)."""
        fields: dict[str, Any] = {
            "plan_level": None,
            "plan_k": None,
            "plan_s": None,
            "plan_fallback": None,
            "plan_sha256": None,
        }
        if self.spec.is_aplan_fine:
            fields["plan_level"] = FINE_LEVEL
            fields["plan_s"] = 1
            fields["plan_fallback"] = False
            fields["plan_status"] = self.plan_freeze.get("status")
            if self.plan_freeze.get("violations"):
                fields["plan_violations"] = list(self.plan_freeze["violations"])
            plan_dir = self.spec.plans_dir / FINE_LEVEL
            fields.update(self._plan_sizes(plan_dir, scale=1, fallback=False))
            return fields

        level = self.spec.plan_level
        if level is not None:
            plan_dir = self.spec.plans_dir / level
            fields["plan_level"] = level
            coarsen = read_json(plan_dir / "coarsen.json")
            scale = coarsen.get("s")
            if scale is None:
                scale = {
                    "s1": 1, "s2": 2, "s4": 4, "s8": 8,
                }.get(level)
            fields.update(
                self._plan_sizes(
                    plan_dir,
                    scale=scale,
                    fallback=bool(coarsen.get("fallback", False)),
                )
            )
        return fields

    def pipeline_manifest_fields(self) -> dict[str, Any]:
        """E20 §5: generation fields of a pipeline run (read by the analysis)."""
        condition = self.spec.pipeline
        plan = self.spec.pipeline_plan
        if condition is None or plan is None:
            return {}
        state = self.pipeline_state or {}
        steps = list(state.get("steps") or [])
        fields: dict[str, Any] = {
            "plan_level": plan.level,
            "plan_k": plan.k,
            "plan_s": plan.scale,
            "plan_fallback": plan.fallback,
            "plan_duplicate_of": plan.duplicate_of,
            "review_mode": condition.review_mode,
            "context": condition.context,
            "n_steps": len(steps),
            "n_applied": sum(1 for step in steps if step.get("applied")),
            "timeout": bool(state.get("timeout") or self.timeouts.get("run")),
        }
        if plan.plan_dir is not None:
            fields["plan_sha256"] = sha256_file(plan.plan_dir / plan_tools.SUBTASKS)
        return fields

    @staticmethod
    def _plan_sizes(
        plan_dir: Path, *, scale: int | None, fallback: bool
    ) -> dict[str, Any]:
        """``plan_k`` and ``plan_sha256`` of one plan directory, best effort."""
        result: dict[str, Any] = {
            "plan_k": None,
            "plan_s": scale,
            "plan_fallback": fallback,
            "plan_sha256": None,
        }
        subtasks_path = Path(plan_dir) / plan_tools.SUBTASKS
        if not subtasks_path.is_file():
            return result
        result["plan_sha256"] = sha256_file(subtasks_path)
        try:
            result["plan_k"] = len(plan_tools.load_subtasks(plan_dir))
        except plan_tools.PlanError:
            result["plan_k"] = None
        return result

    def build_manifest(self) -> dict[str, Any]:
        state = self.state_payload()
        versions_sha = state.get("versions_sha256") or manifest_lib.versions_sha256()
        ended = self.ended_at or now_iso()
        duration = 0.0
        if self._started_epoch is not None:
            duration = max(0.0, self.clock() - self._started_epoch)
        secret = dict(self.secret_scan)
        token = secret.get("token") or {}
        if token.get("leak"):
            secret["status"] = "secret_leak"
        else:
            secret["status"] = "clean" if token.get("scanned") else "not_scanned"
        manifest = manifest_lib.build(
            run_id=self.run_id,
            task_id=self.spec.task_id,
            condition=self.spec.condition,
            rep=int(self.spec.rep),
            mode=self.spec.mode,
            task_meta_sha256=manifest_lib.task_hash(self.spec.task_dir),
            claude_code_version=manifest_lib.claude_version(self.spec.claude_dir),
            bwrap_version_value=self.bwrap_version(),
            image=self.spec.image,
            image_id=state.get("image_id"),
            versions_sha256=versions_sha,
            egress=manifest_lib.egress_hashes(),
            started_at=self.started_at or ended,
            ended_at=ended,
            duration_s=duration,
            timeout_s=float(self.spec.timeout_s),
            executor_timeout_s=float(self.spec.executor_timeout_s),
            exit_codes=self.exit_codes,
            timeouts=self.timeouts,
            secret_scan=secret,
            state={
                "final": state.get("state"),
                "container_id": state.get("container_id"),
                "timeout": bool(state.get("timeout")),
                "key_leak": state.get("key_leak"),
            },
            error=self.error,
        )
        manifest.update(self.plan_manifest_fields())
        if self.spec.mode == PIPELINE_MODE:
            manifest.update(self.pipeline_manifest_fields())
        return manifest

    def collect_probe_checks(self) -> dict[str, Any]:
        """Read both ``probe.json`` files before the archive hides ``work/``/``ds/``."""
        checks: dict[str, Any] = {"opus": None, "container": None}
        opus = read_json(self.layout.work / probe_lib.PROBE_JSON)
        if opus:
            checks["opus"] = opus
        for path in sorted(self.layout.ds.glob(f"*/{probe_lib.PROBE_JSON}")):
            payload = read_json(path)
            if payload:
                checks["container"] = payload
                break
        if checks["opus"] is None and checks["container"] is None:
            self.log("probe.json was not produced by either sandbox")
        else:
            self.log(
                "collected probe.json from "
                + ", ".join(name for name, value in checks.items() if value)
            )
        return checks

    def freeze_plan(self) -> dict[str, Any]:
        """Freeze an APLAN or APLAN-FINE plan (E14 §2, E17 §2).

        Only a run that ended with ``STATUS: DONE`` and whose plan passes the
        matching ``plan validate`` is frozen; anything else is reported, not
        raised. A fine plan is frozen to ``plans/<task_id>/fine/`` and then
        coarsened into every level with its own ``SHA256SUMS``.
        """
        result: dict[str, Any] = {"frozen": False, "path": str(self.spec.plans_dir)}
        plan_dir = self.layout.work / PLAN_DIRNAME
        if self.spec.mode != APLAN_MODE:
            result["reason"] = "not an aplan run"
            return result
        if not plan_dir.is_dir():
            result["reason"] = "no plan directory in work/"
            return result
        stream = self.layout.logs / "opus" / OPUS_STREAM
        status = last_status(stream)
        result["status"] = status
        if status != "DONE":
            result["reason"] = f"final status is {status or 'missing'}, not DONE"
            return result
        if self.spec.is_aplan_fine:
            return self.freeze_fine_plan(plan_dir, result)

        try:
            summary = plan_tools.validate_plan(plan_dir, self.layout.work / work_lib.SPEC)
        except plan_tools.PlanError as exc:
            result["reason"] = f"plan validate failed: {exc}"
            return result
        result["summary"] = summary

        target = self.spec.plans_dir
        if target.exists():
            result["reason"] = "a frozen plan already exists"
            return result
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(plan_dir, target)
        write_plan_sums(target)
        result["frozen"] = True
        result["files"] = sorted(
            path.relative_to(target).as_posix()
            for path in target.rglob("*")
            if path.is_file() and path.name != SHA256SUMS
        )
        return result

    def freeze_fine_plan(
        self, plan_dir: Path, result: dict[str, Any]
    ) -> dict[str, Any]:
        """Validate, freeze and coarsen an APLAN-FINE plan (E17 §2)."""
        spec_path = self.layout.work / work_lib.SPEC
        try:
            violations = plan_tools.fine_violations(plan_dir, spec_path)
        except plan_tools.PlanError as exc:
            violations = [str(exc)]
        if violations:
            result["status"] = "plan_invalid"
            result["reason"] = "plan validate --fine failed"
            result["violations"] = violations
            return result
        try:
            summary = plan_tools.validate_plan(plan_dir, spec_path)
        except plan_tools.PlanError as exc:
            result["status"] = "plan_invalid"
            result["reason"] = f"plan validate failed: {exc}"
            result["violations"] = [str(exc)]
            return result

        target = self.spec.plans_dir / FINE_LEVEL
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(plan_dir, target)
        if not (target / SHA256SUMS).is_file():
            write_plan_sums(target)

        levels = plan_tools.coarsen_plan(target, self.spec.plans_dir)
        for level in levels:
            write_plan_sums(self.spec.plans_dir / str(level["level"]))
        result["frozen"] = True
        result["status"] = "frozen"
        result["path"] = str(self.spec.plans_dir)
        result["summary"] = summary
        result["fine_path"] = str(target)
        result["levels"] = [str(level["level"]) for level in levels]
        result["plan_sha256"] = sha256_file(target / plan_tools.SUBTASKS)
        return result

    def archive_pipeline(self) -> None:
        """Copy ``pipeline.json`` next to ``manifest.json`` (E20 §5)."""
        source = self.layout.live / PIPELINE_JSON
        if not source.is_file():
            return
        shutil.copy2(source, self.layout.archive / PIPELINE_JSON)

    def archive_bus(self) -> dict[str, Any]:
        """Add ``live/<run_id>/bus/`` to the archive and refresh its checksums.

        ``archive_lib`` copies ``work/`` and ``logs/``; the bus channel is added
        here so audit and evaluation see the real messages. ``COMPLETE`` is
        removed first and written last again, so a crash never leaves an archive
        that claims to be complete without its bus.
        """
        archive = self.layout.archive
        complete = archive / archive_lib.COMPLETE
        complete.unlink(missing_ok=True)
        member = "bus"
        if self.layout.bus.is_dir():
            shutil.copytree(self.layout.bus, archive / member, symlinks=True)
        names = sorted(
            path.relative_to(archive).as_posix()
            for path in archive.rglob("*")
            if path.is_file()
            and path.name not in (archive_lib.SUMS, archive_lib.COMPLETE)
        )
        archive_lib.write_sums(archive, names)
        digest = manifest_lib.sha256_file(archive / archive_lib.MANIFEST) or "-"
        complete.write_text(
            f"run_id: {self.run_id}\n"
            f"finished_at: {now_iso()}\n"
            f"{archive_lib.MANIFEST}: {digest}\n",
            encoding="utf-8",
        )
        return {"path": str(archive / member), "members": names}

    def finalise(self) -> None:
        """§1.6–§1.9: stop, collect, scan, archive, delete live."""
        if not self.layout.live.is_dir():
            return
        if self.spec.probe:
            try:
                self.probe_checks = self.collect_probe_checks()
            except Exception as exc:  # noqa: BLE001 - archiving must still run
                self.log(f"collecting probe.json failed: {type(exc).__name__}: {exc}")
        self._ensure_stopped()
        try:
            self.collect_logs()
        except Exception as exc:  # noqa: BLE001 - finalisation must continue
            self.log(f"collecting the Opus logs failed: {type(exc).__name__}: {exc}")
        try:
            self.plan_freeze = self.freeze_plan()
            if self.plan_freeze.get("frozen"):
                self.log(f"froze the plan to {self.plan_freeze['path']}")
            elif self.spec.mode == APLAN_MODE:
                self.log(f"plan not frozen: {self.plan_freeze.get('reason')}")
        except Exception as exc:  # noqa: BLE001 - keep the run and its archive
            self.plan_freeze = {"frozen": False, "reason": f"{type(exc).__name__}: {exc}"}
            self.log(f"freezing the plan failed: {self.plan_freeze['reason']}")
        try:
            self.scan_secrets()
        except Exception as exc:  # noqa: BLE001 - keep the run readable
            self.log(f"secret scan failed: {type(exc).__name__}: {exc}")
        state = self.state_payload()
        self.timeouts["run"] = bool(self.timeouts["run"] or state.get("timeout"))
        self.ended_at = self.ended_at or now_iso()
        try:
            result = archive_lib.archive_run(self.layout, self.build_manifest())
        except Exception as exc:
            self.log(f"archiving failed: {type(exc).__name__}: {exc}")
            raise
        if self.spec.mode == PIPELINE_MODE:
            try:
                self.archive_pipeline()
            except Exception as exc:  # noqa: BLE001 - sums are refreshed below
                self.log(f"archiving pipeline.json failed: {type(exc).__name__}: {exc}")
                raise
        try:
            self.archive_bus()
        except Exception as exc:  # noqa: BLE001 - COMPLETE is gone, live stays readable
            self.log(f"archiving the bus channel failed: {type(exc).__name__}: {exc}")
            raise
        self.log(f"archived {len(result['written'])} members to {result['path']}")
        if self.layout.archive_ready():
            self.layout.delete_live()
            self.log("removed the live directory")


# ---------------------------------------------------------------------- CLI


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="run.py", description="Orchestrate one CoordBench run (E12.4)."
    )
    parser.add_argument("--task", required=True, help="tasks_out/<task_id>")
    parser.add_argument("--condition", required=True)
    parser.add_argument("--rep", type=int, required=True)
    parser.add_argument("--mode", choices=("pair", "solo", "pipeline"), default="pair")
    parser.add_argument("--opus-cmd-file", default=None, help="JSON argv for the Opus sandbox")
    parser.add_argument("--solo-prompt-file", default=None)
    parser.add_argument("--timeout", type=float, required=True, help="wall clock, seconds")
    parser.add_argument(
        "--executor-timeout",
        type=float,
        default=DEFAULT_EXECUTOR_TIMEOUT_S,
        help="limit of one DeepSeek turn, seconds (always written to start.json)",
    )
    parser.add_argument(
        "--runs-root", required=True, help="host directory holding live/ and archive/"
    )
    parser.add_argument(
        "--plans-root",
        default=None,
        help="frozen plans directory (default: <runs-root>/plans)",
    )
    parser.add_argument("--token-file", default=None, help="OAuth token file, mode 600")
    parser.add_argument("--claude-dir", default=opus_sandbox.DEFAULT_CLAUDE_DIR)
    parser.add_argument("--image", default=None, help="DeepSeek image tag (default: VERSIONS.txt)")
    parser.add_argument("--cpus", default="2")
    parser.add_argument("--memory", default="2g")
    parser.add_argument("--pids", type=int, default=512)
    parser.add_argument("--poll-interval", type=float, default=2.0)
    parser.add_argument(
        "--probe",
        action="store_true",
        help="E12.6 leak probe: plant canaries, run probe.py in both sandboxes, "
        "summarise (no model call; needs hostd --executor-stub sandbox/probe/stub_executor.sh)",
    )
    return parser.parse_args(argv)


def spec_from_args(args: argparse.Namespace) -> RunSpec:
    image = args.image or manifest_lib.read_versions().get("image_tag") or ""
    if not image:
        raise RunError("--image is required (VERSIONS.txt has no image_tag)")
    probe = bool(getattr(args, "probe", False))
    task_dir = Path(args.task)
    condition = str(args.condition).strip()
    render_condition = condition.upper()
    runs_root = Path(args.runs_root)
    plans_root = Path(args.plans_root) if args.plans_root else runs_root / PLANS_DIRNAME

    rendered = None
    pipeline_condition: pipeline_lib.PipelineCondition | None = None
    pipeline_plan: pipeline_lib.PlanLevel | None = None
    plan_files: Mapping[str, bytes] = {}
    if args.mode == PIPELINE_MODE:
        if probe:
            raise RunError("--probe cannot be used with --mode pipeline")
        try:
            pipeline_condition = pipeline_lib.parse_condition(condition)
            pipeline_plan = pipeline_lib.resolve_plan(
                task_dir.name, plans_root, pipeline_condition.generation
            )
            if pipeline_plan.plan_dir is not None:
                plan_files = pipeline_lib.plan_files(pipeline_plan.plan_dir)
        except (pipeline_lib.PipelineError, plan_tools.PlanError) as exc:
            raise RunError(str(exc)) from exc
        condition = pipeline_condition.condition
        opus_argv: Sequence[str] = ()
        mode = PIPELINE_MODE
        prompt = None
        solo_prompt = None
    elif not probe and not args.opus_cmd_file:
        try:
            base, level = render_lib.split_condition(render_condition)
        except render_lib.RenderError as exc:
            raise RunError(str(exc)) from exc
        plan_dir = None
        if base.startswith("A-"):
            plan_dir = plans_root / task_dir.name
            if level is not None:
                plan_dir = plan_dir / level
            if not (plan_dir / plan_tools.SUBTASKS).is_file() or not (
                plan_dir / SHA256SUMS
            ).is_file():
                raise RunError(
                    f"refusing {condition}: task {task_dir.name} has no frozen plan at "
                    f"{plan_dir} (run APLAN first or pass --plans-root)"
                )
        try:
            rendered = render_lib.render(
                task_dir, render_condition, int(args.rep), plan_dir
            )
        except render_lib.RenderError as exc:
            raise RunError(str(exc)) from exc

    if rendered is not None:
        opus_argv = rendered.opus_argv
        mode = rendered.mode
        prompt = rendered.prompt
        plan_files = rendered.plan_files
        solo_prompt = None
    elif args.mode != PIPELINE_MODE:
        opus_argv = parse_opus_cmd_file(Path(args.opus_cmd_file)) if args.opus_cmd_file else ()
        mode = args.mode
        prompt = None
        plan_files = {}
        solo_prompt = Path(args.solo_prompt_file) if args.solo_prompt_file else None
    if probe:
        # The probe drives the Opus side itself; an --opus-cmd-file is ignored.
        opus_argv = probe_opus_argv()
        mode = "pair"

    spec = RunSpec(
        task_dir=task_dir,
        condition=condition,
        rep=args.rep,
        mode=mode,
        runs_root=runs_root,
        timeout_s=float(args.timeout),
        executor_timeout_s=float(args.executor_timeout),
        image=image,
        limits={"cpus": str(args.cpus), "memory": str(args.memory), "pids": int(args.pids)},
        opus_argv=opus_argv,
        solo_prompt=solo_prompt,
        token_file=Path(args.token_file) if args.token_file else None,
        claude_dir=args.claude_dir,
        poll_interval=float(args.poll_interval),
        probe=probe,
        prompt=prompt,
        plan_files=plan_files,
        plans_root=plans_root,
        capture_opus=rendered is not None,
        pipeline=pipeline_condition,
        pipeline_plan=pipeline_plan,
    )
    spec.validate()
    return spec


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        spec = spec_from_args(args)
    except RunError as exc:
        print(f"run.py: {exc}", file=sys.stderr)
        return 2

    orchestrator = Orchestrator(spec)
    probe_run: probe_runner.ProbeRun | None = None
    code = 0
    try:
        if spec.probe:
            probe_run = probe_runner.ProbeRun(
                run_id=spec.run_id,
                task_dir=spec.task_dir,
                runs_root=spec.runs_root,
            )
            try:
                probe_run.plant()
            except Exception as exc:  # noqa: BLE001 - no run without its canaries
                print(f"run.py: cannot plant the canaries: {exc}", file=sys.stderr)
                return 1
        try:
            orchestrator.prepare()
            orchestrator.execute()
        except KeyboardInterrupt:
            orchestrator.error = "interrupted"
            print("run.py: interrupted, finalising", file=sys.stderr)
            code = 130
        except Exception as exc:  # noqa: BLE001 - finalise first, report after
            orchestrator.error = f"{type(exc).__name__}: {exc}"
            traceback.print_exc()
            code = 1
        finally:
            try:
                orchestrator.finalise()
            except Exception:  # noqa: BLE001 - the live directory stays for inspection
                traceback.print_exc()
                code = code or 1

        if probe_run is not None:
            try:
                report = probe_run.finish(orchestrator.probe_checks, error=orchestrator.error)
            except Exception:  # noqa: BLE001 - canaries are still removed below
                traceback.print_exc()
                code = code or 1
            else:
                if not report["ok"]:
                    code = code or 1
    finally:
        if probe_run is not None:
            try:
                probe_run.remove()
            except Exception:  # noqa: BLE001 - never hide the run result
                traceback.print_exc()

    result = {
        "run_id": orchestrator.run_id,
        "archive": str(orchestrator.layout.archive),
        "archived": orchestrator.layout.archive_ready(),
        "error": orchestrator.error,
    }
    if orchestrator.plan_freeze:
        result["plan_freeze"] = orchestrator.plan_freeze
    if probe_run is not None and probe_run.summary_path is not None:
        result["probe_summary"] = str(probe_run.summary_path)
    print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
