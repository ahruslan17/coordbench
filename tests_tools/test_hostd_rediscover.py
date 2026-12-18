"""E29: hostd re-discovers a run whose live directory was replaced under the same name."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUS = ROOT / "sandbox" / "bus"
sys.path.insert(0, str(BUS))
import hostd  # noqa: E402,F401
from test_sandbox_bus import FakeContainer, daemon, make_run, state_of, tick  # noqa: E402


def replace_live_dir(tmp_path: Path, run_id: str = "run1") -> Path:
    live = tmp_path / "live" / run_id
    crashed = live.with_name(f"{run_id}.crashed-test")
    live.rename(crashed)
    return make_run(tmp_path, run_id)


def test_stopped_run_replaced_under_same_name_is_rediscovered(tmp_path):
    old_dir = make_run(tmp_path)
    fake = FakeContainer()
    service = daemon(tmp_path, fake)
    service.tick()
    assert state_of(old_dir)["state"] == "ready"

    (old_dir / "control" / "stop.json").write_text("{}")
    tick(service)
    assert state_of(old_dir)["state"] == "stopped"

    new_dir = replace_live_dir(tmp_path)
    service.tick()

    assert state_of(new_dir)["state"] == "ready"
    assert len(fake.starts) == 2
    assert service.runs["run1"].run_dir == new_dir
    assert service.runs["run1"].identity == service._run_identity(new_dir)


def test_unchanged_identity_is_not_rediscovered(tmp_path):
    run_dir = make_run(tmp_path)
    fake = FakeContainer()
    service = daemon(tmp_path, fake)
    service.tick()
    first = service.runs["run1"]

    tick(service)

    assert service.runs["run1"] is first
    assert len(fake.starts) == 1
    assert state_of(run_dir)["state"] == "ready"


def test_ready_run_with_container_is_stopped_before_rediscovery(tmp_path):
    old_dir = make_run(tmp_path)
    fake = FakeContainer()
    service = daemon(tmp_path, fake)
    service.tick()
    old_cid = state_of(old_dir)["container_id"]
    assert old_cid in fake.runs

    new_dir = replace_live_dir(tmp_path)
    service.tick()

    assert [stop["cid"] for stop in fake.stops] == [old_cid]
    assert state_of(new_dir)["state"] == "ready"
    assert len(fake.starts) == 2
    new_cid = state_of(new_dir)["container_id"]
    assert new_cid in fake.runs
    assert service.runs["run1"].cid == new_cid


def test_active_runs_never_exceed_max_runs_during_replacement(tmp_path):
    max_runs = 1

    class CountingContainer(FakeContainer):
        def __init__(self) -> None:
            super().__init__()
            self.peak = 0

        def _check(self) -> None:
            self.peak = max(self.peak, len(self.runs))
            assert len(self.runs) <= max_runs

        def start(self, *args, **kwargs):
            self._check()
            assert len(self.runs) < max_runs
            result = super().start(*args, **kwargs)
            self._check()
            return result

        def stop(self, *args, **kwargs):
            self._check()
            result = super().stop(*args, **kwargs)
            self._check()
            return result

    old_dir = make_run(tmp_path)
    fake = CountingContainer()
    service = daemon(tmp_path, fake, max_runs=max_runs)
    service.tick()
    old_cid = state_of(old_dir)["container_id"]

    new_dir = replace_live_dir(tmp_path)
    service.tick()

    assert [stop["cid"] for stop in fake.stops] == [old_cid]
    assert state_of(new_dir)["state"] == "ready"
    assert service._active_count() == 1
    assert fake.peak <= max_runs
