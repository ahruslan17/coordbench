"""E30: switchable OpenCode Go key slot for hostd executor turns."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sandbox" / "deepseek"))
sys.path.insert(0, str(ROOT / "sandbox" / "bus"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import container  # noqa: E402
import hostd  # noqa: E402
from test_sandbox_bus import (  # noqa: E402
    FakeContainer,
    cb,
    make_run,
    parse_ids,
    replies,
    state_of,
    tick,
)

KEY1 = "oc_sk_e30_fake_slot_one_must_not_leak_0123456789"
KEY2 = "oc_sk_e30_fake_slot_two_must_not_leak_9876543210"


def make_home(tmp_path: Path, *, key1: str | None = KEY1, key2: str | None = None) -> Path:
    home = tmp_path / "home"
    if key1 is not None:
        config_dir = home / ".config" / "opencode"
        config_dir.mkdir(parents=True, exist_ok=True)
        (config_dir / "opencode.json").write_text(
            json.dumps({"provider": {"opencode-go": {"options": {"apiKey": key1}}}}),
            encoding="utf-8",
        )
    if key2 is not None:
        key_path = home / ".config" / "coordbench" / "go_key_2"
        key_path.parent.mkdir(parents=True, exist_ok=True)
        key_path.write_text(key2 + "\n", encoding="utf-8")
        key_path.chmod(0o600)
    return home


def test_missing_slot_file_uses_slot_one_key(tmp_path, monkeypatch):
    monkeypatch.delenv(container.KEY_ENV, raising=False)
    home = make_home(tmp_path)
    assert container.read_key_slot(tmp_path) == 1
    assert container.slot_api_key(1, home=home) == KEY1


def test_slot_file_two_uses_slot_two_key(tmp_path, monkeypatch):
    monkeypatch.delenv(container.KEY_ENV, raising=False)
    home = make_home(tmp_path, key2=KEY2)
    control = tmp_path / "control"
    control.mkdir()
    (control / "key_slot").write_text("2\n", encoding="utf-8")
    assert container.read_key_slot(tmp_path) == 2
    assert container.slot_api_key(2, home=home) == KEY2


def test_slot_two_missing_or_empty_key_file_errors_with_path_without_key(tmp_path, monkeypatch):
    monkeypatch.delenv(container.KEY_ENV, raising=False)
    home = make_home(tmp_path)
    expected = home / ".config" / "coordbench" / "go_key_2"
    with pytest.raises(container.ContainerError) as caught:
        container.slot_api_key(2, home=home)
    message = str(caught.value)
    assert str(expected) in message
    assert KEY1 not in message

    expected.parent.mkdir(parents=True)
    expected.write_text("  \n", encoding="utf-8")
    with pytest.raises(container.ContainerError) as caught:
        container.slot_api_key(2, home=home)
    assert str(expected) in str(caught.value)
    assert KEY1 not in str(caught.value)


def test_invalid_slot_file_errors_naming_the_file(tmp_path):
    control = tmp_path / "control"
    control.mkdir()
    slot_file = control / "key_slot"
    slot_file.write_text("x\n", encoding="utf-8")
    with pytest.raises(container.ContainerError) as caught:
        container.read_key_slot(tmp_path)
    assert str(slot_file) in str(caught.value)


class SlotFakeContainer(FakeContainer):
    def __init__(self) -> None:
        super().__init__()
        self.api_keys: list[str | None] = []

    def exec_opencode(
        self, cid, cwd, prompt, session_id=None, timeout_s=600, raw_log=None,
        api_key=None, **kwargs,
    ):
        self.api_keys.append(api_key)
        return super().exec_opencode(
            cid, cwd, prompt, session_id=session_id, timeout_s=timeout_s,
            raw_log=raw_log, **kwargs,
        )


def test_hostd_switches_slot_between_turns_without_restart(tmp_path, monkeypatch):
    monkeypatch.delenv(container.KEY_ENV, raising=False)
    home = make_home(tmp_path, key2=KEY2)
    run_dir = make_run(tmp_path, "run_slot")
    fake = SlotFakeContainer()
    fake.opencode_hook = lambda cwd, prompt, session: (cwd / "answer.txt").write_text("ok\n")
    service = hostd.Hostd(
        tmp_path, 2, 0.0, container=fake, inline=True, home=home, key_scanner=None
    )

    service.tick()
    assert state_of(run_dir)["state"] == "ready"

    cb(run_dir, "send", "--body", "first").stdout
    tick(service)
    first = replies(run_dir)[0]
    assert fake.api_keys == [KEY1]

    control = tmp_path / "control"
    control.mkdir(exist_ok=True)
    (control / "key_slot").write_text("2\n", encoding="utf-8")
    cb(run_dir, "reply", first["id"], "--kind", "verdict", "--body", "second").stdout
    tick(service)

    assert fake.api_keys == [KEY1, KEY2]
    log_lines = (run_dir / "logs" / "hostd.log").read_text(encoding="utf-8").splitlines()
    slot_lines = [line for line in log_lines if "key slot" in line]
    assert "key slot 1" in slot_lines[0]
    assert "key slot 2" in slot_lines[1]
    assert KEY1 not in "\n".join(log_lines)
    assert KEY2 not in "\n".join(log_lines)

    usage = [
        json.loads(line)
        for line in (run_dir / "logs" / "usage.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [record["key_slot"] for record in usage] == [1, 2]
    assert KEY1 not in json.dumps(usage)
    assert KEY2 not in json.dumps(usage)


def test_hostd_leak_scan_finds_and_redacts_slot_two_key_under_work(tmp_path, monkeypatch):
    monkeypatch.delenv(container.KEY_ENV, raising=False)
    home = make_home(tmp_path, key2=KEY2)
    run_dir = make_run(tmp_path, "run_leak")
    fake = FakeContainer()
    service = hostd.Hostd(tmp_path, 2, 0.0, container=fake, inline=True, home=home)

    service.tick()
    assert state_of(run_dir)["state"] == "ready"
    leak_work = run_dir / "work" / "leak.txt"
    leak_work.write_text(f"planted {KEY2}\n", encoding="utf-8")
    logs_dir = run_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    leak_log = logs_dir / "leak.log"
    leak_log.write_text(f"planted {KEY2}\n", encoding="utf-8")
    (run_dir / "control" / "stop.json").write_text("{}\n", encoding="utf-8")
    tick(service, rounds=2)

    state = state_of(run_dir)
    assert state["state"] == "stopped"
    assert state["key_leak"] is True
    assert KEY2 not in leak_log.read_text(encoding="utf-8")
    assert "<REDACTED>" in leak_log.read_text(encoding="utf-8")
    assert KEY2 in leak_work.read_text(encoding="utf-8")
    assert KEY2 not in (run_dir / "logs" / "hostd.log").read_text(encoding="utf-8")
