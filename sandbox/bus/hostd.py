#!/usr/bin/env python3
"""E12.3 §2: one host daemon serving the bus channel of every live run.

    python sandbox/bus/hostd.py --runs-root <runs-root> --max-runs 2

The daemon only looks under ``<runs-root>/live/``:

    live/<run_id>/control/{start,stop,state}.json
    live/<run_id>/work/                 the run's repository
    live/<run_id>/ds/<thread_id>/       DeepSeek's clone per bus thread
    live/<run_id>/bus/{outbox,inbox,sent,failed,state}/
    live/<run_id>/logs/{raw,usage.jsonl,hostd.log}

For a run in mode ``pair`` every request in ``bus/outbox/`` is answered by one
OpenCode turn in the run's thread clone; the answer is written to
``bus/inbox/<reply_id>/`` (``message.json`` + ``patch.diff``). For mode ``solo``
OpenCode runs once and its clone is fast-forwarded into ``work/``.

Containers are created and used only through ``sandbox/deepseek/container.py``
(injectable, so tests run without docker or a model). Python 3.11+, standard
library only.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

BUS_SOURCE = Path(__file__).resolve().parent
SANDBOX_SOURCE = BUS_SOURCE.parent
sys.path.insert(0, str(SANDBOX_SOURCE / "deepseek"))
sys.path.insert(0, str(SANDBOX_SOURCE))
import container as default_container  # noqa: E402
from runlib import manifest as manifest_lib  # noqa: E402
from runlib import secrets as secret_scan  # noqa: E402

PROMPT_TEMPLATE = BUS_SOURCE / "executor_prompt.md"
REVIEWER_PROMPT_TEMPLATE = BUS_SOURCE / "reviewer_prompt.md"
VERSIONS_FILE = SANDBOX_SOURCE / "deepseek" / "image" / "VERSIONS.txt"
GRADE_SCRIPT = SANDBOX_SOURCE / "grade.py"

OUTBOX = "outbox"
INBOX = "inbox"
SENT = "sent"
FAILED = "failed"
THREADS = "threads"

START = "start.json"
STOP = "stop.json"
STATE = "state.json"

STATE_NEW = "new"
STATE_QUEUED = "queued"
STATE_READY = "ready"
STATE_STOPPED = "stopped"
STATE_DONE = "done"
STATE_LOST = "lost"
STATE_FAILED = "failed"

ACTIVE_STATES = (STATE_READY,)
REQUEST_KINDS = ("task", "verdict", "question")
THREAD_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
EMPTY_ITEMS = "- (none given)"
FAILED_TEXT_LIMIT = 2000

# Runs the context step inside the container: drop every plan/ file from the
# clone, then put back only the attachments the message lists.
CONTEXT_SCRIPT = (
    "import json,os,shutil,sys\n"
    "clone,work,attach=sys.argv[1],sys.argv[2],json.loads(sys.argv[3])\n"
    "shutil.rmtree(os.path.join(clone,'plan'),ignore_errors=True)\n"
    "for rel in attach:\n"
    "    src=os.path.join(work,rel)\n"
    "    dst=os.path.join(clone,rel)\n"
    "    if not os.path.isfile(src):\n"
    "        sys.exit('missing attachment: '+rel)\n"
    "    parent=os.path.dirname(dst)\n"
    "    if parent:\n"
    "        os.makedirs(parent,exist_ok=True)\n"
    "    shutil.copy2(src,dst)\n"
)

EXECUTOR = ("executor", "executor@localhost")


class HostdError(RuntimeError):
    """A failure of the daemon itself (not of one message)."""


# ------------------------------------------------------------------ small utils


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def new_id(prefix: str) -> str:
    import secrets

    return f"{prefix}_{secrets.token_hex(10)}"


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp, path)


def render_items(items: Any) -> str:
    values = [str(item).strip() for item in (items or []) if str(item).strip()]
    if not values:
        return EMPTY_ITEMS
    return "\n".join(f"- {value}" for value in values)


def render_prompt(template: str, message: dict[str, Any]) -> str:
    meta = message.get("meta") or {}
    return (
        template.replace("{body}", str(message.get("body") or "").rstrip())
        .replace("{acceptance}", render_items(meta.get("acceptance")))
        .replace("{scope}", render_items(meta.get("scope_files")))
    )


@dataclass
class Run:
    """Everything the daemon keeps for one live run."""

    run_id: str
    run_dir: Path
    spec: dict[str, Any]
    order: float = 0.0
    state: str = STATE_NEW
    cid: str | None = None
    started_at: float | None = None
    timeout: bool = False
    busy: bool = False
    stop_requested: bool = False
    attached: bool = False
    last_error: str | None = None
    threads: dict[str, dict[str, Any]] = field(default_factory=dict)
    solo_session: str | None = None
    key_leak: bool | None = None
    image_id: str | None = None
    versions_sha256: str | None = None
    graded: bool | None = None
    stub_path: str | None = None
    identity: tuple[int, int] | None = None

    @property
    def mode(self) -> str:
        value = str(self.spec.get("mode") or "pair")
        return value if value in ("pair", "solo") else "pair"

    @property
    def control(self) -> Path:
        return self.run_dir / "control"

    @property
    def bus(self) -> Path:
        return self.run_dir / "bus"

    @property
    def logs(self) -> Path:
        return self.run_dir / "logs"


# --------------------------------------------------------------------- daemon


class Hostd:
    """One poll loop over all runs; `tick()` is the whole state machine (§2)."""

    def __init__(
        self,
        runs_root: Path,
        max_runs: int = 2,
        poll_interval: float = 2.0,
        *,
        container: Any = None,
        inline: bool = False,
        clock=time.time,
        template: Path = PROMPT_TEMPLATE,
        reviewer_template: Path = REVIEWER_PROMPT_TEMPLATE,
        executor_timeout_s: float | None = None,
        checks_timeout_s: float = 1800.0,
        stop_grace_s: float = 60.0,
        executor_stub: str | None = None,
        key_scanner: Any = None,
        home: Path | None = None,
        versions_file: Path = VERSIONS_FILE,
        grade_script: Path = GRADE_SCRIPT,
        grade_runner: Any = None,
        grade_timeout_s: float = 3600.0,
    ) -> None:
        self.runs_root = Path(runs_root)
        self.live_root = self.runs_root / "live"
        self.max_runs = int(max_runs)
        self.poll_interval = float(poll_interval)
        self.container = container or default_container
        self.inline = bool(inline)
        self.clock = clock
        self.template = Path(template)
        self.reviewer_template = Path(reviewer_template)
        # Emergency fallback only: runs carry their own limit in start.json.
        self.executor_timeout_s = executor_timeout_s
        self.checks_timeout_s = float(checks_timeout_s)
        self.stop_grace_s = float(stop_grace_s)
        # `--executor-stub`: run this script instead of `opencode run`, prompt in CB_PROMPT.
        # A host file (exists now) is copied into the run's /ds when the container starts;
        # anything else is treated as a path that already exists inside the container.
        self.executor_stub = executor_stub or None
        self.stub_host_file = (
            Path(self.executor_stub)
            if self.executor_stub and Path(self.executor_stub).is_file()
            else None
        )
        # Home for host config / key files (tests inject a tmp home).
        self.home = Path(home) if home is not None else None
        # Reads every configured OpenCode Go key at scan time; values are never stored.
        self.key_scanner = (
            key_scanner
            if key_scanner is not None
            else lambda: default_container.configured_api_keys(home=self.home)
        )
        self.versions_file = Path(versions_file)
        self.grade_script = Path(grade_script)
        self.grade_runner = grade_runner
        self.grade_timeout_s = float(grade_timeout_s)
        self.graded: set[str] = set()
        self.runs: dict[str, Run] = {}
        self.stopping = threading.Event()

    # ------------------------------------------------------------------ logging

    def _log(self, run: Run | None, text: str) -> None:
        line = f"{now_iso()} {run.run_id if run else '-'} {text}\n"
        if run is None:
            return
        try:
            run.logs.mkdir(parents=True, exist_ok=True)
            with (run.logs / "hostd.log").open("a", encoding="utf-8") as sink:
                sink.write(line)
        except OSError:
            pass

    def _write_state(self, run: Run) -> None:
        payload = {
            "state": run.state,
            "run_id": run.run_id,
            "mode": run.mode,
            "container_id": run.cid,
            "timeout": run.timeout,
            "started_at_epoch": run.started_at,
            "key_leak": run.key_leak,
            "image_id": run.image_id,
            "versions_sha256": run.versions_sha256,
            "graded": run.graded,
            "updated_at": now_iso(),
        }
        if run.last_error:
            payload["error"] = run.last_error
        write_json_atomic(run.control / STATE, payload)

    # --------------------------------------------------------------- discovery

    @staticmethod
    def _run_identity(run_dir: Path) -> tuple[int, int] | None:
        try:
            dir_ino = run_dir.stat().st_ino
            start_mtime_ns = (run_dir / "control" / START).stat().st_mtime_ns
        except OSError:
            return None
        return (dir_ino, start_mtime_ns)

    def _refresh(self) -> None:
        if not self.live_root.is_dir():
            return
        for run_dir in sorted(self.live_root.iterdir()):
            if not run_dir.is_dir():
                continue
            identity = self._run_identity(run_dir)
            known = self.runs.get(run_dir.name)
            if known is not None:
                if identity is None or known.identity == identity:
                    continue
                if known.state == STATE_READY and known.cid:
                    self._stop(known)
                self.runs.pop(run_dir.name, None)
            spec = read_json(run_dir / "control" / START)
            if not spec or identity is None:
                continue
            try:
                order = (run_dir / "control" / START).stat().st_mtime
            except OSError:
                order = 0.0
            run = Run(
                run_id=run_dir.name,
                run_dir=run_dir,
                spec=spec,
                order=order,
                identity=identity,
            )
            saved = read_json(run_dir / "control" / STATE)
            run.state = str(saved.get("state") or STATE_NEW)
            run.cid = saved.get("container_id") or None
            run.started_at = saved.get("started_at_epoch")
            run.timeout = bool(saved.get("timeout"))
            self.runs[run.run_id] = run
            self._log(run, f"discovered (state={run.state}, mode={run.mode})")

        for run_id in [name for name in self.runs if not (self.live_root / name).is_dir()]:
            self.runs.pop(run_id, None)

    def _reattach(self) -> None:
        """Adopt runs that were ready before a restart; bury runs that are gone."""
        for run in self.runs.values():
            if run.state != STATE_READY or run.attached:
                continue
            run.attached = True
            if self._alive(run):
                if run.started_at is None:
                    run.started_at = self.clock()
                    self._write_state(run)
                self._log(run, f"re-attached to {run.cid}")
                continue
            run.state = STATE_LOST
            run.cid = None
            run.last_error = "container is gone"
            self._write_state(run)
            self._log(run, "container is gone: state=lost")

    def _alive(self, run: Run) -> bool:
        if not run.cid:
            return False
        try:
            result = self.container.exec_cmd(run.cid, "/", ["true"], timeout_s=15)
        except Exception:  # noqa: BLE001 - any container failure means "not usable"
            return False
        return result.get("exit_code") == 0

    # ------------------------------------------------------------------- counts

    def _active_count(self) -> int:
        return sum(1 for run in self.runs.values() if run.state in ACTIVE_STATES)

    def _promote(self) -> None:
        for run in sorted(self.runs.values(), key=lambda item: (item.order, item.run_id)):
            if run.state not in (STATE_NEW, STATE_QUEUED) or run.stop_requested:
                continue
            if (run.control / STOP).exists():
                continue
            if self._active_count() >= self.max_runs:
                if run.state != STATE_QUEUED:
                    run.state = STATE_QUEUED
                    self._write_state(run)
                    self._log(run, "queued: max-runs reached")
                continue
            self._start_run(run)

    def _start_run(self, run: Run) -> None:
        limits = run.spec.get("limits") or {}
        image = str(run.spec.get("image") or "")
        try:
            cid = self.container.start(
                run.run_dir,
                image,
                cpus=limits.get("cpus", default_container.CPUS_DEFAULT),
                memory=limits.get("memory", default_container.MEMORY_DEFAULT),
                pids=limits.get("pids", default_container.PIDS_DEFAULT),
            )
        except Exception as exc:  # noqa: BLE001 - report any start failure in state
            run.state = STATE_FAILED
            run.last_error = f"{type(exc).__name__}: {exc}"
            self._write_state(run)
            self._log(run, f"container start failed: {run.last_error}")
            return
        run.cid = cid
        run.attached = True
        run.state = STATE_READY
        run.started_at = self.clock()
        run.timeout = False
        run.last_error = None
        try:
            info = read_json(run.run_dir / default_container.CONTAINER_INFO)
            run.image_id = info.get("image_id") or None
            run.versions_sha256 = manifest_lib.sha256_file(self.versions_file)
            if self.stub_host_file is not None:
                run.stub_path = self._install_stub(run)
        except Exception as exc:  # noqa: BLE001 - a half-started run must not linger
            run.state = STATE_FAILED
            run.last_error = f"{type(exc).__name__}: {exc}"
            self._write_state(run)
            self._log(run, f"preparing the run failed: {run.last_error}")
            try:
                self.container.stop(run.cid, run.logs)
            except Exception:  # noqa: BLE001 - best effort
                pass
            run.cid = None
            return
        self._write_state(run)
        self._log(run, f"started container {cid}")

    # --------------------------------------------------------------- stopping

    def _stop(self, run: Run, *, timed_out: bool = False) -> None:
        run.stop_requested = True
        waited = 0.0
        while run.busy and waited < self.stop_grace_s:
            time.sleep(0.05)
            waited += 0.05
        if run.busy:
            self._log(run, f"message still running after {self.stop_grace_s:g}s: killing it")
        if run.cid:
            try:
                self.container.stop(run.cid, run.logs)
            except Exception as exc:  # noqa: BLE001 - stop must always finish
                self._log(run, f"container stop failed: {type(exc).__name__}: {exc}")
            run.cid = None
        replaced = (
            run.identity is not None and self._run_identity(run.run_dir) != run.identity
        )
        if not replaced:
            self._scan_key(run)
        run.state = STATE_STOPPED
        run.timeout = bool(run.timeout or timed_out)
        if not replaced:
            self._write_state(run)
            self._log(run, f"stopped (timeout={run.timeout})")

    def _check_stop(self, run: Run) -> None:
        if run.stop_requested:
            return
        # A solo run is `done` once OpenCode finished, but its container is still
        # alive: a stop request must still stop it.
        if run.state in (STATE_STOPPED, STATE_LOST, STATE_FAILED):
            return
        if (run.control / STOP).exists():
            self._log(run, "stop requested")
            self._stop(run)

    def _check_timeout(self, run: Run) -> None:
        if run.state != STATE_READY or run.stop_requested or run.started_at is None:
            return
        try:
            limit = float(run.spec.get("timeout_s") or 0)
        except (TypeError, ValueError):
            return
        if limit <= 0:
            return
        if self.clock() - float(run.started_at) > limit:
            self._log(run, f"run timeout_s={limit:g} exceeded")
            self._stop(run, timed_out=True)

    # ----------------------------------------------------------------- dispatch

    def _dispatch(self, run: Run) -> None:
        if run.state != STATE_READY or run.busy or run.stop_requested:
            return
        if run.mode == "solo":
            self._dispatch_solo(run)
            return
        path = self._next_request(run)
        if path is None:
            return
        run.busy = True
        if self.inline:
            self._process(run, path)
        else:
            worker = threading.Thread(
                target=self._process, args=(run, path), name=f"hostd-{run.run_id}", daemon=True
            )
            worker.start()

    def _next_request(self, run: Run) -> Path | None:
        folder = run.bus / OUTBOX
        if not folder.is_dir():
            return None
        files = [path for path in folder.glob("*.json") if path.is_file()]
        if not files:
            return None
        files.sort(key=lambda path: (path.stat().st_mtime, path.name))
        return files[0]

    # -------------------------------------------------------------- one message

    def _process(self, run: Run, path: Path) -> None:
        message: dict[str, Any] = {}
        try:
            message = read_json(path)
            if not message.get("id"):
                raise HostdError("message has no id")
            if message.get("kind") not in REQUEST_KINDS:
                raise HostdError(f"unknown kind: {message.get('kind')!r}")
            reply = self._handle(run, message)
            self._write_reply(run, message, reply)
        except Exception as exc:  # noqa: BLE001 - one message must not kill the run
            detail = f"{type(exc).__name__}: {exc}"
            self._log(run, f"{path.name} failed: {detail}\n{traceback.format_exc()}")
            self._fail(run, path, detail, message)
        else:
            self._finish(run, path)
            self._append_usage(run, message, reply)
            self._log(run, f"{path.name} answered as {reply['id']}")
        finally:
            run.busy = False

    def _turn_key(self, run: Run) -> tuple[int, str]:
        """E30: read the key slot at the start of one executor turn."""
        slot = default_container.read_key_slot(self.runs_root)
        key = default_container.slot_api_key(slot, home=self.home)
        self._log(run, f"key slot {slot}")
        return slot, key

    def _handle(self, run: Run, message: dict[str, Any]) -> dict[str, Any]:
        thread_id = str(message.get("thread_id") or "")
        if not THREAD_ID.fullmatch(thread_id):
            raise HostdError(f"bad thread id: {thread_id!r}")
        thread = dict(run.threads.get(thread_id) or read_json(self._thread_path(run, thread_id)))
        if message.get("parent_id") is None and message.get("kind") == "task":
            thread["base"] = self._new_clone(run, message)
        if not thread.get("base"):
            raise HostdError(f"unknown thread: {thread_id}")

        clone = f"/ds/{thread_id}"
        template = self._prompt_template(message).read_text(encoding="utf-8")
        prompt = render_prompt(template, message)
        raw_log = run.logs / "raw" / f"{message['id']}.jsonl"
        key_slot: int | None = None
        if self.executor_stub:
            result = self._exec_stub(run, clone, prompt, self._executor_timeout(run), raw_log)
        else:
            key_slot, api_key = self._turn_key(run)
            result = self.container.exec_opencode(
                run.cid,
                clone,
                prompt,
                session_id=thread.get("session_id"),
                timeout_s=self._executor_timeout(run),
                raw_log=raw_log,
                api_key=api_key,
            )
        if result.get("session_id"):
            thread["session_id"] = result["session_id"]
        run.threads[thread_id] = thread
        write_json_atomic(self._thread_path(run, thread_id), thread)

        self._commit_clone(run, clone, f"reply {message['id']}")
        base = thread["base"]
        patch = self._git(run, clone, "diff", "--binary", base, "HEAD")
        changed = [
            line for line in self._git(run, clone, "diff", "--name-status", base, "HEAD").splitlines()
            if line.strip()
        ]
        diff_stat = self._git(run, clone, "diff", "--stat", base, "HEAD").strip()
        checks = self._run_checks(run, message, clone)

        errors = [str(item) for item in result.get("errors") or []]
        body = str(result.get("text") or "").strip()
        if not body:
            body = "(no report text)"
        meta = {
            "files_changed": changed,
            "diff_stat": diff_stat,
            "checks": checks,
            "timeout": bool(result.get("timeout")),
            "usage": result.get("usage") or {},
            "session_id": thread.get("session_id"),
            "errors": errors,
            "duration_s": result.get("duration_s"),
            "key_slot": key_slot,
        }
        return {"body": body, "meta": meta, "patch": patch}

    def _prompt_template(self, message: dict[str, Any]) -> Path:
        """E21: a reviewer turn gets its own wrapper; unknown roles stay developer."""
        role = str((message.get("meta") or {}).get("role") or "")
        return self.reviewer_template if role == "reviewer" else self.template

    # -------------------------------------------------------------- stub turn

    def _install_stub(self, run: Run) -> str:
        """Copy the host stub script into the run's ``/ds``; return its container path."""
        assert self.stub_host_file is not None
        name = self.stub_host_file.name
        target = f"/ds/{name}"
        content = base64.b64encode(self.stub_host_file.read_bytes()).decode("ascii")
        code = (
            "import base64,os,sys;"
            "path=sys.argv[1];"
            "open(path,'wb').write(base64.b64decode(sys.argv[2]));"
            "os.chmod(path,0o755)"
        )
        result = self.container.exec_cmd(
            run.cid, "/ds", ["python", "-c", code, target, content], timeout_s=60
        )
        if result.get("exit_code") != 0:
            detail = (result.get("stderr") or result.get("stdout") or "").strip()[:500]
            raise HostdError(f"cannot install the executor stub: {detail}")
        self._log(run, f"installed the executor stub as {target}")
        return target

    def _exec_stub(
        self,
        run: Run,
        clone: str,
        prompt: str,
        timeout_s: float,
        raw_log: Path,
    ) -> dict[str, Any]:
        """Run ``--executor-stub`` instead of OpenCode; prompt travels in ``CB_PROMPT``.

        Used by dry runs and the leak probe: no model is called, yet the whole
        bus/patch/archive path is exercised.
        """
        raw_log.parent.mkdir(parents=True, exist_ok=True)
        result = self.container.exec_cmd(
            run.cid,
            clone,
            [str(run.stub_path or self.executor_stub)],
            timeout_s=timeout_s,
            env={"CB_PROMPT": prompt},
        )
        out = result.get("stdout") or ""
        err = (result.get("stderr") or "").strip()
        raw_log.write_text(out, encoding="utf-8")
        code = result.get("exit_code")
        errors: list[str] = []
        if code != 0:
            errors.append(err[:800] or f"executor stub exited {code}")
        return {
            "text": out.strip() or "(no report text)",
            "errors": errors,
            "session_id": None,
            "usage": {},
            "timeout": bool(result.get("timeout")),
            "exit_code": code,
            "duration_s": result.get("duration_s"),
        }

    # ---------------------------------------------------------------- timeouts

    @staticmethod
    def _spec_timeout(spec: dict[str, Any], key: str) -> float | None:
        value = spec.get(key)
        if value in (None, "", 0, 0.0):
            return None
        try:
            return float(value)
        except (TypeError, ValueError) as exc:
            raise HostdError(f"{key} is not a number: {value!r}") from exc

    def _executor_timeout(self, run: Run) -> float:
        """A pair turn: executor_timeout_s, else the run's timeout_s, else the flag."""
        for key in ("executor_timeout_s", "timeout_s"):
            value = self._spec_timeout(run.spec, key)
            if value:
                return value
        if self.executor_timeout_s:
            return float(self.executor_timeout_s)
        return float(getattr(self.container, "CMD_TIMEOUT_S", 1800.0))

    def _solo_timeout(self, run: Run) -> float:
        """Solo mode has one session and only the run's own timeout_s."""
        value = self._spec_timeout(run.spec, "timeout_s")
        if value:
            return value
        if self.executor_timeout_s:
            return float(self.executor_timeout_s)
        return float(getattr(self.container, "CMD_TIMEOUT_S", 1800.0))

    def _thread_path(self, run: Run, thread_id: str) -> Path:
        """Thread state lives under control/, which no agent can see or write."""
        return run.control / THREADS / f"{thread_id}.json"

    # ----------------------------------------------------------- end of run

    def _scan_key(self, run: Run) -> None:
        """E12.4 §2a / E30: look for every configured OpenCode key in the run tree.

        Keys are read now and only used in memory; the result lands in
        ``control/state.json`` as ``key_leak`` and matching plain files are
        redacted. A custom ``key_scanner`` may return one key or a list.
        """
        if self.key_scanner is None:
            run.key_leak = None
            return
        try:
            raw_keys = self.key_scanner()
        except Exception as exc:  # noqa: BLE001 - an unavailable key is not a leak
            run.key_leak = None
            self._log(run, f"key scan skipped: {type(exc).__name__}: {exc}")
            return
        if isinstance(raw_keys, str):
            keys = [raw_keys] if raw_keys else []
        else:
            keys = [str(key) for key in (raw_keys or []) if key]
        keys = list(dict.fromkeys(keys))
        if not keys:
            run.key_leak = None
            return

        work = run.run_dir / "work"
        ds = run.run_dir / "ds"
        repos = [work] if (work / ".git").exists() else []
        if ds.is_dir():
            repos.extend(sorted(path for path in ds.iterdir() if (path / ".git").exists()))
        hits: list[str] = []
        git_hits: set[str] = set()
        redacted: set[str] = set()
        try:
            for key in keys:
                result = secret_scan.scan(
                    {"work": work, "ds": ds, "logs": run.logs}, key, git_repos=repos
                )
                hits.extend(result["hits"])
                git_hits.update(result["git_hits"])
                redacted.update(
                    secret_scan.redact({"logs": run.logs, "ds": ds}, key)
                )
        except Exception as exc:  # noqa: BLE001 - stop must finish even if the scan fails
            run.key_leak = None
            self._log(run, f"key scan failed: {type(exc).__name__}: {exc}")
            return
        run.key_leak = bool(hits or git_hits)
        if run.key_leak:
            self._log(
                run,
                f"key leak detected: {len(hits)} file(s), "
                f"{len(git_hits)} repository(ies)",
            )
        if redacted:
            self._log(run, f"redacted {len(redacted)} file(s) containing the key")

    def _grade_ready(self) -> None:
        """E12.4 §2c: grade every archived run once (no-op until ``sandbox/grade.py``)."""
        archive_root = self.runs_root / "archive"
        if not archive_root.is_dir():
            return
        for marker in sorted(archive_root.glob("*/COMPLETE")):
            run_id = marker.parent.name
            if run_id in self.graded:
                continue
            self.graded.add(run_id)
            if (marker.parent / "grade.json").is_file():
                continue
            run = self.runs.get(run_id)
            if not self.grade_script.is_file():
                self._log(run, "grade hook: sandbox/grade.py does not exist yet")
                continue
            if self.inline:
                self._grade(run_id, marker.parent)
            else:
                worker = threading.Thread(
                    target=self._grade, args=(run_id, marker.parent),
                    name=f"hostd-grade-{run_id}", daemon=True,
                )
                worker.start()

    def _grade(self, run_id: str, archive_dir: Path) -> None:
        run = self.runs.get(run_id)
        runner = self.grade_runner or self._run_grade
        try:
            result = runner(archive_dir)
        except Exception as exc:  # noqa: BLE001 - grading must not kill the daemon
            if run is not None:
                run.graded = False
                self._write_state(run)
            self._log(run, f"grade hook failed: {type(exc).__name__}: {exc}")
            return
        if run is not None:
            run.graded = bool(result.get("exit_code") == 0)
            self._write_state(run)
        self._log(run, f"grade hook finished: exit={result.get('exit_code')}")

    def _run_grade(self, archive_dir: Path) -> dict[str, Any]:
        proc = subprocess.run(
            [sys.executable, str(self.grade_script), "--archive", str(archive_dir)],
            capture_output=True, text=True, timeout=self.grade_timeout_s, check=False,
        )
        return {"exit_code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr}

    # ------------------------------------------------------------------ clones

    def _git(self, run: Run, cwd: str, *args: str, timeout_s: float = 600.0) -> str:
        result = self.container.exec_cmd(run.cid, cwd, ["git", *args], timeout_s=timeout_s)
        if result.get("exit_code") != 0:
            detail = (result.get("stderr") or result.get("stdout") or "").strip()[:800]
            raise HostdError(f"git {args[0]} failed: {detail or result.get('exit_code')}")
        return result.get("stdout") or ""

    def _git_commit(self, run: Run, clone: str, message: str, *, author: tuple[str, str] = EXECUTOR) -> None:
        name, email = author
        self._git(
            run, clone,
            "-c", f"user.name={name}",
            "-c", f"user.email={email}",
            "commit", "--quiet", "--no-verify", "--author", f"{name} <{email}>",
            "-m", message,
        )

    def _new_clone(self, run: Run, message: dict[str, Any]) -> str:
        thread_id = str(message["thread_id"])
        clone = f"/ds/{thread_id}"
        self._git(run, "/ds", "clone", "--quiet", "--no-hardlinks", "/work", clone)
        attach = list((message.get("meta") or {}).get("attach") or [])
        result = self.container.exec_cmd(
            run.cid,
            "/ds",
            ["python", "-c", CONTEXT_SCRIPT, clone, "/work", json.dumps(attach)],
            timeout_s=self.checks_timeout_s,
        )
        if result.get("exit_code") != 0:
            detail = (result.get("stderr") or result.get("stdout") or "").strip()[:800]
            raise HostdError(f"building the thread clone failed: {detail}")
        # No plan/ in the repository and no attachments: the context step changes
        # nothing, so there is nothing to commit and the base stays the clone HEAD.
        self._commit_clone(run, clone, "context")
        return self._git(run, clone, "rev-parse", "HEAD").strip()

    def _commit_clone(self, run: Run, clone: str, message: str) -> None:
        status = self._git(run, clone, "status", "--porcelain")
        if not status.strip():
            return
        self._git(run, clone, "add", "-A")
        self._git_commit(run, clone, message)

    def _run_checks(self, run: Run, message: dict[str, Any], clone: str) -> dict[str, Any]:
        if not (message.get("meta") or {}).get("checks"):
            return {"ran": False}
        result = self.container.exec_cmd(
            run.cid, clone, ["python", "-m", "pytest", "-q"], timeout_s=self.checks_timeout_s
        )
        output = (result.get("stdout") or "") + (result.get("stderr") or "")
        timeout = bool(result.get("timeout"))
        code = result.get("exit_code")
        return {
            "ran": True,
            "exit_code": code,
            "timeout": timeout,
            "passed": code == 0 and not timeout,
            "output": output[-4000:],
        }

    # ------------------------------------------------------------------ results

    def _write_reply(self, run: Run, message: dict[str, Any], reply: dict[str, Any]) -> None:
        reply_id = new_id("m")
        directory = run.bus / INBOX / reply_id
        payload = {
            "id": reply_id,
            "thread_id": message.get("thread_id"),
            "parent_id": message.get("id"),
            "kind": "result",
            "body": reply["body"],
            "meta": reply["meta"],
            "created_at": now_iso(),
        }
        write_json_atomic(directory / "message.json", payload)
        patch = directory / "patch.diff"
        temp = patch.with_name(patch.name + ".tmp")
        temp.write_text(reply["patch"], encoding="utf-8")
        os.replace(temp, patch)
        reply["id"] = reply_id

    def _finish(self, run: Run, path: Path) -> None:
        target = run.bus / SENT / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(target))

    def _fail(self, run: Run, path: Path, detail: str, message: dict[str, Any]) -> None:
        folder = run.bus / FAILED
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / path.name
        try:
            if target.exists():
                target.unlink()
            shutil.move(str(path), str(target))
        except OSError as exc:
            self._log(run, f"cannot move {path.name} to failed/: {exc}")
        (folder / f"{path.stem}.error").write_text(detail + "\n", encoding="utf-8")
        self._write_failure_reply(run, message, path.stem, detail)

    def _write_failure_reply(
        self, run: Run, message: dict[str, Any], request_id: str, detail: str
    ) -> None:
        """Tell the lead a request failed: a ``kind: failed`` reply in bus/inbox/."""
        text = detail.strip() or "request failed"
        summary = next((line.strip() for line in text.splitlines() if line.strip()), "")
        if len(summary) > 500:
            summary = summary[:500].rstrip() + "..."
        reply_id = new_id("m")
        directory = run.bus / INBOX / reply_id
        payload = {
            "id": reply_id,
            "thread_id": message.get("thread_id"),
            "parent_id": message.get("id") or request_id,
            "kind": "failed",
            "body": f"{summary or 'request failed'}\n\n{text[:FAILED_TEXT_LIMIT]}",
            "meta": {},
            "created_at": now_iso(),
        }
        try:
            write_json_atomic(directory / "message.json", payload)
        except OSError as exc:
            self._log(run, f"cannot write the failed reply for {request_id}: {exc}")

    def _append_usage(self, run: Run, message: dict[str, Any], reply: dict[str, Any]) -> None:
        meta = reply.get("meta") or {}
        record = {
            "ts": now_iso(),
            "role": "executor",
            "message_id": message.get("id"),
            "thread_id": message.get("thread_id"),
            "reply_id": reply.get("id"),
            "tokens": meta.get("usage") or {},
            "timeout": bool(meta.get("timeout")),
            "duration_s": meta.get("duration_s"),
            "key_slot": meta.get("key_slot"),
        }
        run.logs.mkdir(parents=True, exist_ok=True)
        with (run.logs / "usage.jsonl").open("a", encoding="utf-8") as sink:
            sink.write(json.dumps(record, sort_keys=True) + "\n")

    # --------------------------------------------------------------------- solo

    def _dispatch_solo(self, run: Run) -> None:
        run.busy = True
        if self.inline:
            self._process_solo(run)
        else:
            worker = threading.Thread(
                target=self._process_solo, args=(run,), name=f"hostd-{run.run_id}", daemon=True
            )
            worker.start()

    def _process_solo(self, run: Run) -> None:
        clone = "/ds/solo"
        try:
            if not self._is_dir(run, clone):
                self._git(run, "/ds", "clone", "--quiet", "--no-hardlinks", "/work", clone)
            prompt = self._solo_prompt(run).read_text(encoding="utf-8")
            raw_log = run.logs / "raw" / "solo.jsonl"
            if self.executor_stub:
                result = self._exec_stub(run, clone, prompt, self._solo_timeout(run), raw_log)
            else:
                _, api_key = self._turn_key(run)
                result = self.container.exec_opencode(
                    run.cid, clone, prompt,
                    session_id=run.solo_session,
                    timeout_s=self._solo_timeout(run),
                    raw_log=raw_log,
                    api_key=api_key,
                )
            run.solo_session = result.get("session_id") or run.solo_session
            self._commit_clone(run, clone, "solo")
            self._fast_forward(run)
        except Exception as exc:  # noqa: BLE001 - report any solo failure in state
            detail = f"{type(exc).__name__}: {exc}"
            run.state = STATE_FAILED
            run.last_error = detail
            self._write_state(run)
            self._log(run, f"solo run failed: {detail}\n{traceback.format_exc()}")
        else:
            run.state = STATE_DONE
            self._write_state(run)
            self._log(run, "solo run done")
        finally:
            run.busy = False

    def _solo_prompt(self, run: Run) -> Path:
        raw = Path(str(run.spec.get("solo_prompt_file") or ""))
        path = raw if raw.is_absolute() else run.run_dir / raw
        resolved = path.resolve()
        root = self.runs_root.resolve()
        if resolved != root and root not in resolved.parents:
            raise HostdError(f"solo_prompt_file outside the runs root: {raw}")
        return resolved

    def _is_dir(self, run: Run, container_path: str) -> bool:
        code = "import os,sys;sys.exit(0 if os.path.isdir(sys.argv[1]) else 1)"
        result = self.container.exec_cmd(
            run.cid, "/ds", ["python", "-c", code, container_path], timeout_s=60
        )
        return result.get("exit_code") == 0

    def _fast_forward(self, run: Run) -> None:
        work = run.run_dir / "work"
        clone = run.run_dir / "ds" / "solo"
        for argv in (
            ["git", "-C", str(work), "fetch", "--quiet", str(clone), "HEAD"],
            ["git", "-C", str(work), "merge", "--ff-only", "--quiet", "FETCH_HEAD"],
        ):
            proc = subprocess.run(argv, capture_output=True, text=True, check=False)
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout).strip()[:800]
                raise HostdError(f"{argv[3]} failed: {detail}")

    # --------------------------------------------------------------------- loop

    def tick(self) -> None:
        self._refresh()
        self._reattach()
        for run in list(self.runs.values()):
            self._check_stop(run)
        self._promote()
        for run in list(self.runs.values()):
            self._check_timeout(run)
            self._dispatch(run)
        self._grade_ready()

    def run_forever(self) -> None:
        while not self.stopping.is_set():
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - keep serving the other runs
                traceback.print_exc()
            self.stopping.wait(self.poll_interval)
        for run in list(self.runs.values()):
            if run.state in (*ACTIVE_STATES, STATE_DONE) and run.cid:
                try:
                    self.container.stop(run.cid, run.logs)
                except Exception:  # noqa: BLE001 - shutting down anyway
                    traceback.print_exc()
                run.cid = None
                run.state = STATE_STOPPED
                self._write_state(run)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hostd", description="Serve every live run's bus channel.")
    parser.add_argument("--runs-root", required=True)
    parser.add_argument("--max-runs", type=int, default=2)
    parser.add_argument("--poll-interval", type=float, default=2.0)
    parser.add_argument(
        "--executor-timeout-s",
        type=float,
        default=None,
        help="emergency fallback, used only when start.json sets neither "
             "executor_timeout_s nor timeout_s",
    )
    parser.add_argument("--once", action="store_true", help="run a single tick and exit")
    parser.add_argument(
        "--executor-stub",
        default=None,
        help="run this script inside the container instead of `opencode run` "
             "(the prompt is passed in CB_PROMPT; used for dry runs)",
    )
    parser.add_argument(
        "--versions-file",
        default=str(VERSIONS_FILE),
        help="VERSIONS.txt recorded (by hash) in each run's state.json",
    )
    parser.add_argument(
        "--grade-script",
        default=str(GRADE_SCRIPT),
        help="optional grader called once per archived run (no-op while it does not exist)",
    )
    args = parser.parse_args(argv)

    daemon = Hostd(
        args.runs_root, args.max_runs, args.poll_interval,
        executor_timeout_s=args.executor_timeout_s,
        executor_stub=args.executor_stub,
        versions_file=Path(args.versions_file),
        grade_script=Path(args.grade_script),
    )

    def shutdown(*_: Any) -> None:
        daemon.stopping.set()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    if args.once:
        daemon.tick()
        return 0
    daemon.run_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
