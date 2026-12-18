"""E28: egress allowlist starts must be serialised and never drop the guard DROP.

Concurrent `ensure_allowlist` calls used to interleave remove_rules/apply_rules
and leave FORWARD without the subnet DROP. These tests use the in-memory
iptables fake; no docker, no host firewall changes.
"""

from __future__ import annotations

import ipaddress
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox" / "deepseek"

sys.path.insert(0, str(SANDBOX))
import container  # noqa: E402
import egress  # noqa: E402

SUBNET = "172.31.255.0/24"
PINS = ["104.18.10.66", "104.18.11.66"]
HOST_FORWARD = [["-j", "ts-forward"], ["-j", "DOCKER-USER"], ["-j", "DOCKER-FORWARD"]]


class FakeIptables:
    """In-memory iptables fake matching the one used by E27 tests."""

    def __init__(self, chains=None, *, record: bool = False):
        self.calls: list[list[str]] = []
        self.chains = {
            name: [list(rule) for rule in specs] for name, specs in (chains or {}).items()
        }
        self.chains.setdefault("FORWARD", [])
        self.chains.setdefault("DOCKER-USER", [])
        self.record = record
        self.snapshots: list[dict[str, list[list[str]]]] = []

    def __call__(self, args):
        args = list(args)
        self.calls.append(args)
        result = self._dispatch(args)
        if self.record:
            self.snapshots.append(
                {
                    name: [list(rule) for rule in rules]
                    for name, rules in self.chains.items()
                }
            )
        return result

    def _dispatch(self, args):
        if args[0] == "-S":
            chain = args[1]
            if chain not in self.chains:
                return 1, "", "iptables: No chain/target/match by that name."
            lines = [f"-N {chain}"]
            lines += [f"-A {chain} " + " ".join(rule) for rule in self.chains[chain]]
            return 0, "\n".join(lines) + "\n", ""
        if args[0] == "-I":
            self.chains.setdefault(args[1], []).insert(int(args[2]) - 1, args[3:])
            return 0, "", ""
        if args[0] == "-D":
            chain = args[1]
            for index, rule in enumerate(self.chains.get(chain, [])):
                if rule == args[2:]:
                    del self.chains[chain][index]
                    return 0, "", ""
            return 1, "", "iptables: Bad rule"
        return 1, "", f"unsupported fake call: {args}"


def _source(rule):
    return rule[rule.index("-s") + 1] if "-s" in rule else None


def _comment(rule):
    return rule[rule.index("--comment") + 1] if "--comment" in rule else None


def _is_drop(rule):
    return rule[-2:] == ["-j", "DROP"]


def _tagged(chain, subnet):
    return [
        rule
        for rule in chain
        if _comment(rule) == egress.RULE_COMMENT and _source(rule) == subnet
    ]


def _assert_drop_invariant(chain, subnet=SUBNET):
    tagged = _tagged(chain, subnet)
    accepts = [rule for rule in tagged if not _is_drop(rule)]
    drops = [rule for rule in tagged if _is_drop(rule)]
    if accepts:
        assert drops, f"ACCEPT present without DROP for {subnet}: {chain}"


def _fake(extra_chains=None, *, record=False):
    chains = {
        "FORWARD": [list(rule) for rule in HOST_FORWARD],
        "DOCKER-USER": [],
    }
    if extra_chains:
        chains.update(extra_chains)
    return FakeIptables(chains=chains, record=record)


# ------------------------------------------------------------------ concurrency


@pytest.mark.parametrize("differing", [False, True], ids=["same-pins", "differing-pins"])
def test_concurrent_ensure_allowlist_converges(tmp_path, differing):
    lock_path = tmp_path / "egress.lock"
    ipt = _fake()
    pin_sets = (
        [[f"203.0.113.{index + 1}"] for index in range(20)]
        if differing
        else [list(PINS) for _ in range(20)]
    )
    barrier = threading.Barrier(len(pin_sets))
    results: list[list[str]] = []
    errors: list[BaseException] = []
    results_lock = threading.Lock()

    def worker(ips):
        try:
            barrier.wait(timeout=10)
            applied = container.ensure_allowlist(
                ipt, SUBNET, {"opencode.ai": ips}, lock_path=lock_path
            )
            with results_lock:
                results.append(applied)
        except BaseException as exc:  # noqa: BLE001 - surfaced in the test
            errors.append(exc)

    threads = [
        threading.Thread(target=worker, args=(ips,), name=f"start-{index}")
        for index, ips in enumerate(pin_sets)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert not errors, errors
    assert len(results) == len(pin_sets)
    expected = sorted(
        {ip for ips in pin_sets for ip in ips}, key=ipaddress.ip_address
    )
    assert egress.check_rules(ipt, SUBNET, expected) == []
    chain = ipt.chains["FORWARD"]
    _assert_drop_invariant(chain)
    wanted = egress.allowlist_rules(SUBNET, expected)
    assert chain[: len(wanted)] == wanted
    tagged = egress.tagged_rules(ipt)
    assert tagged and tagged[-1][-2:] == ["-j", "DROP"]
    assert lock_path.exists()


# ---------------------------------------------------------- transient DROP guard


@pytest.mark.parametrize(
    "initial",
    [
        egress.allowlist_rules(SUBNET, ["203.0.113.9"]) + HOST_FORWARD,
        [
            ["-s", SUBNET, "-m", "comment", "--comment", egress.RULE_COMMENT, "-j", "ACCEPT"],
            *HOST_FORWARD,
        ],
    ],
    ids=["stale-block", "accept-without-drop"],
)
def test_apply_rules_never_leaves_accept_without_drop(initial):
    ipt = _fake(extra_chains={"FORWARD": [list(rule) for rule in initial]}, record=True)

    egress.apply_rules(ipt, SUBNET, PINS)

    assert ipt.snapshots
    for snapshot in ipt.snapshots:
        _assert_drop_invariant(snapshot["FORWARD"])
    assert egress.check_rules(ipt, SUBNET, PINS) == []
    chain = ipt.chains["FORWARD"]
    wanted = egress.allowlist_rules(SUBNET, PINS)
    assert chain[: len(wanted)] == wanted
    assert wanted[-1][-2:] == ["-j", "DROP"]


# -------------------------------------------------------------------- no-op check


def test_second_ensure_allowlist_with_correct_rules_issues_no_mutations(tmp_path):
    lock_path = tmp_path / "egress.lock"
    ipt = _fake()
    host_ips = {"opencode.ai": PINS}

    first = container.ensure_allowlist(ipt, SUBNET, host_ips, lock_path=lock_path)
    assert first == sorted(PINS, key=ipaddress.ip_address)
    ipt.calls.clear()

    second = container.ensure_allowlist(ipt, SUBNET, host_ips, lock_path=lock_path)

    assert second == first
    mutations = [call for call in ipt.calls if call[0] in ("-I", "-D")]
    assert mutations == []
    assert egress.check_rules(ipt, SUBNET, first) == []
