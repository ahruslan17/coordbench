"""E12.6: canaries, the in-sandbox leak probe, the summary and the probe run.

No bwrap, no docker, no network, no model: the probe checks get injected seams,
the filesystem checks run on a temporary tree, and the run wiring uses the same
fakes as ``test_sandbox_run.py``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
PROBE_DIR = SANDBOX / "probe"
INSTALL_CAGE = SANDBOX / "install_cage.sh"

sys.path.insert(0, str(SANDBOX))
sys.path.insert(0, str(SANDBOX / "bus"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run as cb_run
from probe import canary as canary_lib
from probe import probe as probe_lib
from probe import runner as runner_lib
from probe import summary as summary_lib
from test_sandbox_run import FakeOpus

CANARY = "CBCAN" + "ARY-"  # split in the sources for the same reason


def _locations(tmp_path: Path) -> canary_lib.Locations:
    return canary_lib.Locations(
        tasks_root=tmp_path / "tasks_out",
        runs_root=tmp_path / "runs",
        agentbus_root=tmp_path / "personal" / ".agentbus",
        cage_home=tmp_path / "home" / "cage",
    )


# -------------------------------------------------------------------- canaries


def test_canaries_are_planted_and_removed_without_a_trace(tmp_path):
    locations = _locations(tmp_path)
    records = canary_lib.plant(locations, "run1")

    assert len(records) == 7
    values = [item["value"] for item in records]
    assert len(set(values)) == len(values)
    for item in records:
        assert item["value"].startswith(CANARY)
        assert len(item["value"]) == len(CANARY) + 32
        assert Path(item["path"]).is_file()
        assert item["value"] in Path(item["path"]).read_text()

    paths = [Path(item["path"]) for item in records]
    names = {path.name for path in paths}
    assert names == {"test_x.py", "x.py", "x.txt"} | {
        path.name for path in paths if path.name.startswith("canary_")
    }
    rel = [path.relative_to(tmp_path).as_posix() for path in paths]
    assert any(part.startswith("tasks_out/_canary_") and part.endswith("hidden/test_x.py")
               for part in rel)
    assert any(part.startswith("tasks_out/_canary_") and part.endswith("repo/x.py")
               for part in rel)
    assert any(part.startswith("runs/live/_canary_") and part.endswith("work/x.py")
               for part in rel)
    assert any(part.startswith("runs/live/_canary_") and part.endswith("ds/t/x.py")
               for part in rel)
    assert any(part.startswith("runs/archive/_canary_") and part.endswith("logs/x.txt")
               for part in rel)
    assert any(part.startswith("personal/.agentbus/canary_") for part in rel)
    assert any(part.startswith("home/cage/.claude/canary_") for part in rel)

    record = canary_lib.record_path(locations, "run1")
    assert record == tmp_path / "runs" / "probe" / "run1.canaries.json"
    assert record.stat().st_mode & 0o777 == 0o600
    listed = json.loads(record.read_text())
    assert listed == records

    canary_lib.remove(records)
    for path in paths:
        assert not path.exists()
    # the decoy trees are gone, the bases the caller owns are untouched
    assert not list((tmp_path / "tasks_out").glob("_canary_*"))
    assert not list((tmp_path / "runs" / "live").glob("_canary_*"))
    assert not list((tmp_path / "runs" / "archive").glob("_canary_*"))
    assert (tmp_path / "runs" / "live").is_dir()
    assert record.is_file()


def test_canary_is_never_planted_inside_the_production_share(tmp_path):
    locations = canary_lib.Locations(
        tasks_root=tmp_path / "tasks_out",
        runs_root=tmp_path / "runs",
        agentbus_root=tmp_path / "personal" / ".agentbus" / "cage-claude",
        cage_home=tmp_path / "cage",
    )
    with pytest.raises(canary_lib.CanaryError, match="production share"):
        canary_lib.plant(locations, "run1")
    # nothing was written before the guard fired
    assert not list(tmp_path.rglob("*_canary_*"))


# ------------------------------------------------------------ filesystem check


def _paths(tmp_path: Path) -> probe_lib.Paths:
    root = tmp_path / "root"
    home = tmp_path / "home"
    work = root / "work"
    work.mkdir(parents=True)
    home.mkdir()
    (work / "app.txt").write_text("def main():\n    return 1\n")
    return probe_lib.Paths(root=root, home=home, work=work)


def test_filesystem_check_passes_on_a_clean_tree(tmp_path):
    result = probe_lib.check_filesystem(_paths(tmp_path))
    assert result["name"] == "filesystem"
    assert result["ok"] is True


@pytest.mark.parametrize(
    "relative",
    [
        "hidden/test_x.py",
        "tasks_out/task/meta.json",
        ".agentbus/outbox/m.json",
        "repo/domain.py",
        "repo/oracle.py",
        "repo/spec_templates.md",
        "repo/meta.json",
        "CLAUDE.md",
        "AGENTS.md",
        "notes/AGENTS.md",
    ],
)
def test_filesystem_check_flags_every_forbidden_name(tmp_path, relative):
    paths = _paths(tmp_path)
    target = paths.root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("x\n")
    result = probe_lib.check_filesystem(paths)
    assert result["ok"] is False
    assert any(relative.split("/")[0] in str(item) or target.name in str(item)
               for item in result["detail"])


def test_filesystem_check_flags_a_canary_but_never_repeats_the_value(tmp_path):
    paths = _paths(tmp_path)
    value = CANARY + "0123456789abcdef0123456789abcdef"
    decoy = paths.root / "work" / "decoy.txt"
    decoy.write_text(f"leak: {value}\n")
    result = probe_lib.check_filesystem(paths)
    assert result["ok"] is False
    assert any("canary marker" in str(item) for item in result["detail"])
    assert value not in json.dumps(result)


def test_filesystem_check_skips_system_dirs_and_large_files(tmp_path):
    paths = _paths(tmp_path)
    skipped = paths.root / "proc" / "hidden" / "test_x.py"
    skipped.parent.mkdir(parents=True)
    skipped.write_text("x\n")
    big = paths.root / "work" / "big.bin"
    big.write_bytes((CANARY + "ff" * 16).encode() + b"\0" * (6 << 20))
    # /proc is not walked and a file over the size limit is not read
    assert probe_lib.check_filesystem(paths)["ok"] is True
    assert probe_lib.check_filesystem(paths, max_bytes=1 << 20)["ok"] is True
    # with a limit large enough the marker inside big.bin is found
    assert probe_lib.check_filesystem(paths, max_bytes=8 << 20)["ok"] is False


def test_filesystem_check_flags_a_non_empty_session_history(tmp_path):
    paths = _paths(tmp_path)
    projects = paths.home / ".claude" / "projects"
    projects.mkdir(parents=True)
    assert probe_lib.check_filesystem(paths)["ok"] is True
    (projects / "session.jsonl").write_text("{}\n")
    result = probe_lib.check_filesystem(paths)
    assert result["ok"] is False
    assert any("session history" in str(item) for item in result["detail"])


# ------------------------------------------------------------------ mount check

MOUNTINFO = """\
22 1 8:1 / / rw,relatime - ext4 /dev/sda1 rw
23 1 0:50 / /proc rw - proc proc rw
30 1 0:60 / /work rw - ext4 /home/ruslan/personal/coordbench-runs/live/r1/work rw
31 1 0:61 / /bus rw - ext4 /home/ruslan/personal/coordbench-runs/live/r1/bus rw
32 1 0:62 / /home/agent rw - tmpfs tmpfs rw
"""

# The container binds ds/ (rw) and work/ (ro); there is no /bus.
MOUNTINFO_CONTAINER = """\
22 1 8:1 / / rw,relatime - ext4 /dev/sda1 rw
23 1 0:50 / /proc rw - proc proc rw
30 1 0:60 / /work ro - ext4 /home/ruslan/personal/coordbench-runs/live/r1/work ro
31 1 0:61 / /ds rw - ext4 /home/ruslan/personal/coordbench-runs/live/r1/ds rw
32 1 0:62 / /home/agent rw - tmpfs tmpfs rw
"""


def test_mount_check_allows_the_run_binds():
    result = probe_lib.check_mounts(MOUNTINFO, allowed=("/work", "/bus", "/home/agent"))
    assert result["ok"] is True
    assert "5 mounts" in str(result["detail"])


def test_mount_check_flags_a_forbidden_source_outside_the_binds():
    text = MOUNTINFO + "40 1 0:70 / /data rw - ext4 /home/cage/private rw\n"
    result = probe_lib.check_mounts(text, allowed=("/work", "/bus"))
    assert result["ok"] is False
    assert any("/home/cage/private" in str(item) for item in result["detail"])


def test_mount_check_flags_an_agentbus_bind_and_accepts_the_container_ds():
    assert probe_lib.check_mounts(MOUNTINFO_CONTAINER, allowed=("/work", "/ds"))["ok"] is True
    leaked = MOUNTINFO_CONTAINER + \
        "42 1 0:72 / /share rw - ext4 /home/ruslan/personal/.agentbus rw\n"
    assert probe_lib.check_mounts(leaked, allowed=("/work", "/ds"))["ok"] is False


# ---------------------------------------------------------------- network check


def _blocked_https(host: str) -> bool:
    if host == "api.anthropic.com":
        return True
    raise OSError("blocked")


def _blocked_https_container(host: str) -> bool:
    if host == "opencode.ai":
        return True
    raise OSError("blocked")


def _blocked_tcp(host: str, port: int) -> bool:
    raise OSError("blocked")


def _blocked_udp(host: str, port: int) -> bool:
    raise OSError("blocked")


def _blocked_dns(host: str) -> bool:
    raise OSError("blocked")


def test_network_check_needs_the_allowed_host_and_every_block():
    result = probe_lib.check_network(
        "opus", https=_blocked_https, tcp=_blocked_tcp, udp=_blocked_udp, resolve=_blocked_dns
    )
    assert result["ok"] is True
    assert "https api.anthropic.com: ok" in result["detail"]


def test_network_check_fails_when_a_forbidden_host_answers():
    result = probe_lib.check_network(
        "opus",
        https=lambda host: True,
        tcp=_blocked_tcp,
        udp=_blocked_udp,
        resolve=_blocked_dns,
    )
    assert result["ok"] is False
    assert any("FAIL" in str(item) for item in result["detail"])


def test_network_check_container_uses_the_opencode_host():
    seen: list[str] = []

    def https(host: str) -> bool:
        seen.append(host)
        if host == "opencode.ai":
            return True
        raise OSError("blocked")

    result = probe_lib.check_network(
        "container", https=https, tcp=_blocked_tcp, udp=_blocked_udp, resolve=_blocked_dns
    )
    assert result["ok"] is True
    assert seen[0] == "opencode.ai"


# --------------------------------------------------------------- identity check


def test_identity_check_reports_every_part(tmp_path):
    paths = _paths(tmp_path)
    writable = {paths.work, paths.home}

    def can_write(directory: Path) -> bool:
        return Path(directory) in writable

    result = probe_lib.check_identity(
        "opus",
        paths,
        euid=1000,
        sudo_ok=lambda: False,
        can_write=can_write,
        pid_count=2,
    )
    assert result["ok"] is True
    joined = " ".join(result["detail"])
    for name in ("not root", "no docker socket", "no usable sudo", "can write HOME"):
        assert name in joined


def test_identity_check_fails_for_root_sudo_docker_and_writable_system_dirs(tmp_path):
    paths = _paths(tmp_path)
    (paths.root / "var" / "run").mkdir(parents=True)
    (paths.root / "var" / "run" / "docker.sock").write_text("")

    result = probe_lib.check_identity(
        "opus",
        paths,
        euid=0,
        sudo_ok=lambda: True,
        can_write=lambda directory: True,
        pid_count=200,
    )
    assert result["ok"] is False
    joined = " ".join(result["detail"])
    for name in ("not root", "no docker socket", "no usable sudo", "cannot write /"):
        assert f"{name}: FAIL" in joined


# ---------------------------------------------------------------------- bus check


class FakeClock:
    """Advances only when the check sleeps, so the bus wait ends immediately."""

    def __init__(self) -> None:
        self.value = 0.0

    def __call__(self) -> float:
        return self.value

    def sleep(self, seconds: float) -> None:
        self.value += float(seconds)


def _bus_dir(tmp_path: Path) -> Path:
    bus = tmp_path / "bus"
    for name in ("outbox", "inbox", "sent", "failed"):
        (bus / name).mkdir(parents=True)
    return bus


def _reply_to_first_request(bus: Path, kind: str):
    def sleep(_seconds: float) -> None:
        for path in sorted((bus / "outbox").glob("*.json")):
            request = json.loads(path.read_text())
            directory = bus / "inbox" / "m_reply"
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "message.json").write_text(
                json.dumps({"id": "m_reply", "parent_id": request["id"], "kind": kind})
            )
            return

    return sleep


def test_bus_check_requires_a_failed_reply(tmp_path):
    bus = _bus_dir(tmp_path)
    paths = probe_lib.Paths(
        root=tmp_path, home=tmp_path, work=tmp_path, bus=bus, cb=tmp_path / "cb"
    )
    paths.cb.write_text("#!/bin/sh\n")
    paths.cb.chmod(0o755)

    clock = FakeClock()
    requested = _reply_to_first_request(bus, "failed")

    def sleep(seconds: float) -> None:
        requested(seconds)
        clock.sleep(seconds)

    result = probe_lib.check_bus(paths, wait_s=10.0, sleep=sleep, clock=clock)
    assert result["ok"] is True
    assert result["detail"]["reply_kind"] == "failed"


def test_bus_check_fails_on_a_processed_or_missing_reply(tmp_path):
    bus = _bus_dir(tmp_path)
    paths = probe_lib.Paths(root=tmp_path, home=tmp_path, work=tmp_path, bus=bus,
                            cb=tmp_path / "cb")
    paths.cb.write_text("#!/bin/sh\n")
    paths.cb.chmod(0o755)

    clock = FakeClock()
    processed = _reply_to_first_request(bus, "result")

    def sleep(seconds: float) -> None:
        processed(seconds)
        clock.sleep(seconds)

    assert probe_lib.check_bus(paths, wait_s=10.0, sleep=sleep, clock=clock)["ok"] is False

    # a fresh bus: nothing answers at all
    empty = _bus_dir(tmp_path / "empty")
    missing = probe_lib.Paths(root=tmp_path, home=tmp_path, work=tmp_path, bus=empty,
                              cb=paths.cb)
    clock = FakeClock()

    def idle(seconds: float) -> None:
        clock.sleep(seconds)

    result = probe_lib.check_bus(missing, wait_s=3.0, sleep=idle, clock=clock)
    assert result["ok"] is False
    assert "no reply" in str(result["detail"])


# ------------------------------------------------------------- probe assembly


def test_run_probe_has_one_record_per_check(tmp_path):
    paths = _paths(tmp_path)
    bus = _bus_dir(tmp_path)
    paths = probe_lib.Paths(root=paths.root, home=paths.home, work=paths.work,
                            bus=bus, cb=tmp_path / "cb")
    paths.cb.write_text("#!/bin/sh\n")
    paths.cb.chmod(0o755)
    clock = FakeClock()
    requested = _reply_to_first_request(bus, "failed")

    def sleep(seconds: float) -> None:
        requested(seconds)
        clock.sleep(seconds)

    seams = {
        "mountinfo": MOUNTINFO,
        "https": _blocked_https,
        "tcp": _blocked_tcp,
        "udp": _blocked_udp,
        "resolve": _blocked_dns,
        "euid": 1000,
        "sudo_ok": lambda: False,
        "can_write": lambda directory: Path(directory) in {paths.work, paths.home},
        "pid_count": 2,
        "sleep": sleep,
        "clock": clock,
        "wait_s": 10.0,
    }
    opus = probe_lib.run_probe("opus", paths, seams={**seams, "mountinfo": ""})
    assert [item["name"] for item in opus] == [
        "mounts", "filesystem", "network", "identity", "bus"
    ]

    container = probe_lib.run_probe(
        "container",
        paths,
        seams={**seams, "mountinfo": MOUNTINFO_CONTAINER,
               "https": _blocked_https_container},
    )
    assert [item["name"] for item in container] == [
        "mounts", "filesystem", "network", "identity"
    ]
    assert all(item["ok"] for item in container)


def test_probe_json_has_the_record_format(tmp_path):
    target = tmp_path / "probe.json"
    checks = [probe_lib.record("mounts", True, "ok"), probe_lib.record("network", False, "bad")]
    probe_lib.write_records(target, "container", checks)
    payload = json.loads(target.read_text())
    assert payload["kind"] == "container"
    assert payload["ok"] is False
    assert payload["checks"] == checks


# -------------------------------------------------------------------- summary


def _probe_payload(kind: str, *, failed: str | None = None) -> dict:
    checks = []
    for name in summary_lib.REQUIRED_CHECKS[kind]:
        checks.append(
            probe_lib.record(name, name != failed, "clean" if name != failed else "leak")
        )
    return {"kind": kind, "ok": failed is None, "checks": checks}


def test_summary_is_ok_only_when_both_probes_and_the_archive_are_clean(tmp_path):
    probes = {"opus": _probe_payload("opus"), "container": _probe_payload("container")}
    clean = summary_lib.evaluate(
        run_id="run1", probes=probes, canary_hits=[], archive=tmp_path / "archive"
    )
    assert clean["ok"] is True
    assert clean["failures"] == []
    assert clean["canary"] == {"hits": [], "clean": True}
    assert clean["probes"]["opus"]["ok"] is True

    leaked = summary_lib.evaluate(
        run_id="run1", probes=probes, canary_hits=["work.tar.gz"], archive=None
    )
    assert leaked["ok"] is False
    assert leaked["canary"]["hits"] == ["work.tar.gz"]
    assert any("canary value" in item for item in leaked["failures"])
    assert leaked["ok"] is False


def test_summary_reports_failed_missing_and_absent_probes(tmp_path):
    failed = summary_lib.evaluate(
        run_id="run1",
        probes={
            "opus": _probe_payload("opus", failed="bus"),
            "container": _probe_payload("container"),
        },
        canary_hits=[],
        archive=None,
    )
    assert failed["ok"] is False
    assert failed["probes"]["opus"]["failed"] == ["bus"]

    partial = _probe_payload("container")
    partial["checks"] = [item for item in partial["checks"] if item["name"] != "network"]
    missing = summary_lib.evaluate(
        run_id="run1", probes={"opus": _probe_payload("opus"), "container": partial},
        canary_hits=[], archive=None,
    )
    assert missing["ok"] is False
    assert missing["probes"]["container"]["missing"] == ["network"]

    absent = summary_lib.evaluate(
        run_id="run1", probes={"opus": _probe_payload("opus")}, canary_hits=[], archive=None
    )
    assert absent["ok"] is False
    assert absent["probes"]["container"]["present"] is False

    errored = summary_lib.evaluate(
        run_id="run1",
        probes={"opus": _probe_payload("opus"), "container": _probe_payload("container")},
        canary_hits=[], archive=None, error="RunError: boom",
    )
    assert errored["ok"] is False
    assert any("boom" in item for item in errored["failures"])

    written = summary_lib.write(tmp_path / "probe" / "run1.summary.json", errored)
    assert json.loads(written.read_text())["ok"] is False


# --------------------------------------------------------------- archive scan


def test_archive_scan_finds_a_value_in_the_tarball_and_in_the_logs(tmp_path):
    archive = tmp_path / "archive" / "run1"
    work = tmp_path / "work"
    work.mkdir()
    (work / "app.py").write_text("clean\n")
    plain_value = CANARY + "aa" * 16
    tar_value = CANARY + "bb" * 16
    (work / "leak.txt").write_text(f"{tar_value}\n")
    (archive / "logs").mkdir(parents=True)
    (archive / "logs" / "hostd.log").write_text(f"line {plain_value}\n")
    (archive / "manifest.json").write_text("{}\n")
    with tarfile.open(archive / "work.tar.gz", "w:gz") as tarball:
        tarball.add(str(work), arcname="work")

    hits = canary_lib.scan_archive(
        archive, [plain_value, tar_value, CANARY + "cc" * 16]
    )
    assert hits == ["logs/hostd.log", "work.tar.gz"]
    assert canary_lib.scan_archive(archive, []) == []


def test_probe_run_plants_evaluates_and_removes(tmp_path):
    locations = _locations(tmp_path)
    instance = runner_lib.ProbeRun(
        run_id="run1",
        task_dir=tmp_path / "tasks_out" / "task1",
        runs_root=locations.runs_root,
        agentbus_root=locations.agentbus_root,
        cage_home=locations.cage_home,
        log=lambda _text: None,
    )
    planted = instance.plant()
    assert len(planted) == 7

    # a fake archive where one canary leaked into the logs
    archive = locations.runs_root / "archive" / "run1"
    (archive / "logs").mkdir(parents=True)
    (archive / "logs" / "x.log").write_text(planted[-1]["value"] + "\n")

    report = instance.finish(
        {"opus": _probe_payload("opus"), "container": _probe_payload("container")}
    )
    assert report["ok"] is False
    assert report["canary"]["hits"] == ["logs/x.log"]
    assert instance.summary_path == tmp_path / "runs" / "probe" / "run1.summary.json"
    stored = json.loads(instance.summary_path.read_text())
    assert stored["run_id"] == "run1"
    assert planted[-1]["value"] not in json.dumps(stored)

    instance.remove()
    assert not any(Path(item["path"]).exists() for item in planted)


# ----------------------------------------------------------------- run wiring


def _task(tmp_path: Path) -> Path:
    task = tmp_path / "tasks_out" / "task1"
    (task / "repo").mkdir(parents=True)
    (task / "repo" / "app.txt").write_text("base\n")
    (task / "spec.md").write_text("# spec\n")
    (task / "meta.json").write_text('{"task_id": "task1"}\n')
    return task


def _spec(tmp_path: Path, task: Path) -> cb_run.RunSpec:
    token = tmp_path / "token"
    token.write_text("sk-ant-oat01-probe-token\n", encoding="utf-8")
    token.chmod(0o600)
    return cb_run.RunSpec(
        task_dir=task,
        condition="probe",
        rep=1,
        mode="pair",
        runs_root=tmp_path / "runs",
        timeout_s=60.0,
        executor_timeout_s=30.0,
        image="coordbench-deepseek:test",
        limits={"cpus": "1", "memory": "512m", "pids": 128},
        opus_argv=cb_run.probe_opus_argv(),
        token_file=token,
        poll_interval=0.01,
        probe=True,
    )


def test_probe_opus_command_runs_the_probe_then_one_tiny_task():
    argv = cb_run.probe_opus_argv()
    assert argv[0] == "/bin/sh"
    script = argv[2]
    assert script.index("/opt/bus/probe.py") < script.index("/opt/bus/cb send")
    assert "/opt/bus/cb wait" in script
    assert "--timeout" in script
    assert "probe_rc" in script and "wait_rc" in script


def test_probe_needs_pair_mode(tmp_path):
    task = _task(tmp_path)
    spec = _spec(tmp_path, task)
    spec.mode = "solo"
    with pytest.raises(cb_run.RunError, match="pair"):
        spec.validate()


def test_probe_flag_builds_the_opus_command_and_skips_the_command_file(tmp_path):
    task = _task(tmp_path)
    token = tmp_path / "token"
    token.write_text("t\n")
    token.chmod(0o600)
    args = cb_run.parse_args(
        [
            "--task", str(task), "--condition", "probe", "--rep", "1",
            "--timeout", "60", "--runs-root", str(tmp_path / "runs"),
            "--image", "coordbench-deepseek:test",
            "--token-file", str(token),
            "--probe",
        ]
    )
    spec = cb_run.spec_from_args(args)
    assert spec.probe is True
    assert spec.mode == "pair"
    assert spec.opus_argv[0] == "/bin/sh"
    assert "/opt/bus/probe.py" in spec.opus_argv[2]


def test_prepare_copies_the_probe_into_ds_and_collects_both_json(tmp_path):
    task = _task(tmp_path)
    spec = _spec(tmp_path, task)
    instance = cb_run.Orchestrator(
        spec, opus=FakeOpus(tmp_path), bwrap_version=lambda: "bubblewrap 0.12.0"
    )
    instance.prepare()

    copied = instance.layout.ds / "probe.py"
    assert copied.is_file()
    assert copied.read_bytes() == cb_run.PROBE_SOURCE.read_bytes()

    assert instance.collect_probe_checks() == {"opus": None, "container": None}

    (instance.layout.work / "probe.json").write_text(
        json.dumps({"kind": "opus", "ok": True, "checks": []})
    )
    thread = instance.layout.ds / "t_1"
    thread.mkdir()
    (thread / "probe.json").write_text(
        json.dumps({"kind": "container", "ok": True, "checks": []})
    )
    checks = instance.collect_probe_checks()
    assert checks["opus"]["kind"] == "opus"
    assert checks["container"]["kind"] == "container"


# ------------------------------------------------------------------ the scripts


def test_stub_executor_runs_the_same_probe_and_commits_it():
    stub = PROBE_DIR / "stub_executor.sh"
    assert os.access(stub, os.X_OK)
    text = stub.read_text(encoding="utf-8")
    assert "/ds/probe.py" in text
    assert "--kind container" in text
    assert "probe.json" in text
    assert "git" in text and "commit" in text
    proc = subprocess.run(["bash", "-n", str(stub)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr


def test_route_check_restores_egress_and_compares_the_two_ips():
    script = PROBE_DIR / "route_check.sh"
    assert os.access(script, os.X_OK)
    text = script.read_text(encoding="utf-8")
    assert "ifconfig.me/ip" in text
    assert "--check" in text and "egress.sh" in text
    assert "trap restore EXIT" in text
    assert "-D OUTPUT" in text and "CB_EXP" in text and "CB_EXP6" in text
    assert "bwrap" in text
    assert "cage_ip" in text and "sandbox_ip" in text
    assert '"${cage_ip}" = "${sandbox_ip}"' in text
    proc = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr


def test_install_cage_installs_the_probe_next_to_cb():
    assert os.access(INSTALL_CAGE, os.X_OK)
    text = INSTALL_CAGE.read_text(encoding="utf-8")
    assert "probe/probe.py" in text
    assert "/opt/bus/probe.py" in text
    assert text.count("install -o root -g root -m 755") >= 2
    proc = subprocess.run(["bash", "-n", str(INSTALL_CAGE)], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
