"""E27: the cb-exp allowlist block must lead FORWARD, not sit in DOCKER-USER.

On this host every non-local packet leaves through `tailscale0` (exit node), and
Tailscale's `ts-forward` is the first jump in `FORWARD`, ending with
`-o tailscale0 -j ACCEPT`. A block in `DOCKER-USER` is therefore never asked,
and direct-IP egress leaked. These tests pin the placement, the diagnostics and
the live probe argv; no docker is needed.
"""

from __future__ import annotations

import ipaddress
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox" / "deepseek"

sys.path.insert(0, str(SANDBOX))
import egress  # noqa: E402

SUBNET = "172.31.255.0/24"
PINS = ["104.18.10.66", "104.18.11.66"]

# What FORWARD looks like on this host: Tailscale's jump first, Docker's second.
HOST_FORWARD = [["-j", "ts-forward"], ["-j", "DOCKER-USER"], ["-j", "DOCKER-FORWARD"]]


class FakeIptables:
    """Multi-chain fake covering the iptables calls egress.py makes."""

    def __init__(self, chains=None):
        self.calls: list[list[str]] = []
        self.chains = {
            name: [list(rule) for rule in specs] for name, specs in (chains or {}).items()
        }

    def __call__(self, args):
        args = list(args)
        self.calls.append(args)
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


class FakeDocker:
    """Docker fake for the network IPv6 inspection and the live probe."""

    def __init__(self, ipv6=False, probe=(0, "ok: direct ip 1.1.1.1 blocked\n", "")):
        self.calls: list[list[str]] = []
        self.ipv6 = ipv6
        self.probe = probe

    def __call__(self, args):
        args = list(args)
        self.calls.append(args)
        if args[:2] == ["network", "inspect"]:
            fmt = args[args.index("--format") + 1]
            assert fmt == "{{.EnableIPv6}}"
            return 0, ("true" if self.ipv6 else "false") + "\n", ""
        if args and args[0] == "run":
            return self.probe
        return 1, "", f"unsupported fake call: {args}"


def _specs(ipt, chain):
    """Live rule list of one fake chain (mutations must stick)."""
    return ipt.chains.setdefault(chain, [])


# ------------------------------------------------------------ rule generation


def test_allowlist_block_is_scoped_tagged_and_ordered():
    rules = egress.allowlist_rules(SUBNET, PINS)
    assert len(rules) == 2 + len(PINS)
    established, *allows, drop = rules
    assert established[established.index("--ctstate") + 1] == "ESTABLISHED,RELATED"
    assert established[-2:] == ["-j", "ACCEPT"]
    assert [rule[rule.index("-d") + 1] for rule in allows] == [f"{ip}/32" for ip in PINS]
    for rule in allows:
        assert rule[rule.index("-p") + 1] == "tcp"
        assert rule[rule.index("--dport") + 1] == "443"
    assert drop[-2:] == ["-j", "DROP"]
    for rule in rules:
        assert rule[rule.index("-s") + 1] == SUBNET
        assert rule[rule.index("--comment") + 1] == egress.RULE_COMMENT
    cb_exp = ipaddress.ip_network(SUBNET)
    for other in ("172.17.0.0/16", "192.168.16.0/20", "172.31.254.0/24"):
        assert not cb_exp.overlaps(ipaddress.ip_network(other))


def test_rule_chain_is_forward_and_legacy_is_docker_user():
    assert egress.RULE_CHAIN == "FORWARD"
    assert egress.LEGACY_CHAIN == "DOCKER-USER"


# --------------------------------------------------------------- apply/check


def test_apply_puts_the_block_above_tailscale_and_docker_jumps():
    ipt = FakeIptables(chains={"FORWARD": [list(rule) for rule in HOST_FORWARD], "DOCKER-USER": []})

    egress.apply_rules(ipt, SUBNET, PINS)

    chain = _specs(ipt, "FORWARD")
    wanted = egress.allowlist_rules(SUBNET, PINS)
    assert chain[:len(wanted)] == wanted
    assert chain[len(wanted):] == HOST_FORWARD
    assert egress.check_rules(ipt, SUBNET, PINS) == []


def test_apply_is_idempotent_and_keeps_foreign_forward_rules():
    ipt = FakeIptables(chains={"FORWARD": [list(rule) for rule in HOST_FORWARD], "DOCKER-USER": []})
    egress.apply_rules(ipt, SUBNET, PINS)
    first = [list(rule) for rule in _specs(ipt, "FORWARD")]
    egress.apply_rules(ipt, SUBNET, PINS)
    assert _specs(ipt, "FORWARD") == first
    for rule in HOST_FORWARD:
        assert rule in _specs(ipt, "FORWARD")


def test_apply_migrates_the_legacy_docker_user_block():
    legacy = egress.allowlist_rules(SUBNET, ["203.0.113.9"])
    ipt = FakeIptables(
        chains={
            "FORWARD": [list(rule) for rule in HOST_FORWARD],
            "DOCKER-USER": [list(rule) for rule in legacy],
        }
    )

    egress.apply_rules(ipt, SUBNET, PINS)

    assert egress.tagged_rules(ipt, egress.LEGACY_CHAIN) == []
    assert egress.check_rules(ipt, SUBNET, PINS) == []


def test_check_reports_a_deciding_rule_above_the_block():
    """The E27 gap: tailscaled restarted and re-inserted its jump at position 1."""
    ipt = FakeIptables(chains={"FORWARD": [list(rule) for rule in HOST_FORWARD], "DOCKER-USER": []})
    egress.apply_rules(ipt, SUBNET, PINS)
    _specs(ipt, "FORWARD").insert(0, ["-j", "ts-forward"])

    problems = egress.check_rules(ipt, SUBNET, PINS)

    assert problems
    assert "not at the top of FORWARD" in problems[0]
    assert "ts-forward" in problems[0]


def test_check_reports_legacy_block_left_in_docker_user():
    ipt = FakeIptables(
        chains={
            "FORWARD": [list(rule) for rule in egress.allowlist_rules(SUBNET, PINS)],
            "DOCKER-USER": [list(rule) for rule in egress.allowlist_rules(SUBNET, PINS)],
        }
    )

    problems = egress.check_rules(ipt, SUBNET, PINS)

    assert problems and "legacy placement" in problems[0]


def test_check_reports_missing_extra_misordered_and_foreign():
    ipt = FakeIptables(chains={"FORWARD": [], "DOCKER-USER": []})
    missing = egress.check_rules(ipt, SUBNET, PINS)
    assert missing and "missing rules" in missing[0]

    egress.apply_rules(ipt, SUBNET, PINS)
    assert egress.check_rules(ipt, SUBNET, PINS) == []

    _specs(ipt, "FORWARD").append(
        ["-s", SUBNET, "-m", "comment", "--comment", egress.RULE_COMMENT, "-j", "ACCEPT"]
    )
    extra = egress.check_rules(ipt, SUBNET, PINS)
    assert extra and "extra rules" in extra[0]

    _specs(ipt, "FORWARD").pop()
    _specs(ipt, "FORWARD")[1], _specs(ipt, "FORWARD")[2] = (
        _specs(ipt, "FORWARD")[2],
        _specs(ipt, "FORWARD")[1],
    )
    misordered = egress.check_rules(ipt, SUBNET, PINS)
    assert misordered and "wrong order" in misordered[0]

    _specs(ipt, "FORWARD")[1], _specs(ipt, "FORWARD")[2] = (
        _specs(ipt, "FORWARD")[2],
        _specs(ipt, "FORWARD")[1],
    )
    _specs(ipt, "FORWARD").append(
        ["-s", "10.0.0.0/8", "-m", "comment", "--comment", egress.RULE_COMMENT, "-j", "ACCEPT"]
    )
    foreign = egress.check_rules(ipt, SUBNET, PINS)
    assert foreign and "foreign sources" in " ".join(foreign)


def test_remove_deletes_only_tagged_rules_in_both_chains():
    foreign = ["-s", "10.0.0.0/8", "-j", "ACCEPT"]
    ipt = FakeIptables(
        chains={
            "FORWARD": [foreign, *egress.allowlist_rules(SUBNET, PINS)],
            "DOCKER-USER": [*egress.allowlist_rules(SUBNET, ["203.0.113.9"])],
        }
    )

    removed = egress.remove_rules(ipt)

    assert removed == 2 * (2 + len(PINS)) - 1  # DOCKER-USER block has one pin
    assert _specs(ipt, "FORWARD") == [foreign]
    assert _specs(ipt, "DOCKER-USER") == []
    assert egress.remove_rules(ipt) == 0


# ---------------------------------------------------------------- IPv6 guard


def test_network_ipv6_is_reported_and_must_stay_off():
    assert egress.check_ipv6(FakeDocker(ipv6=False)) == []
    problems = egress.check_ipv6(FakeDocker(ipv6=True))
    assert problems and "IPv6 enabled" in problems[0]


# --------------------------------------------------------------- live probe


def test_probe_argv_runs_python_on_cb_exp_with_pinned_hosts():
    argv = egress.probe_argv("run-image:1", {"opencode.ai": PINS})

    assert argv[0] == "run" and argv[1] == "--rm"
    assert argv[argv.index("--network") + 1] == egress.NETWORK_NAME
    assert argv[argv.index("--dns") + 1] == egress.UNREACHABLE_DNS
    assert "--add-host" in argv and f"opencode.ai:{PINS[0]}" in argv
    assert argv[argv.index("--entrypoint") + 1] == "python"
    code = argv[argv.index("-c") + 1]
    assert egress.PROBE_BLOCKED_IP in argv
    assert "create_connection" in code and "wrap_socket" in code


def test_run_probe_reports_a_reachable_direct_ip():
    reachable = FakeDocker(probe=(2, "direct-ip 1.1.1.1:443 reachable\n", ""))
    detail, problems = egress.run_probe(reachable, "run-image:1", {"opencode.ai": PINS})
    assert detail == "direct-ip 1.1.1.1:443 reachable"
    assert problems and "live probe failed" in problems[0]

    ok = FakeDocker()
    detail, problems = egress.run_probe(ok, "run-image:1", {"opencode.ai": PINS})
    assert problems == []
    assert "blocked" in detail


def test_probe_image_comes_from_versions_file(tmp_path):
    versions = tmp_path / "VERSIONS.txt"
    versions.write_text("# generated\nimage_tag: coordbench-deepseek:abc\n")
    assert egress.probe_image(tmp_path) == "coordbench-deepseek:abc"

    versions.write_text("built_utc: 2026-01-01T00:00:00Z\n")
    with pytest.raises(egress.EgressError):
        egress.probe_image(tmp_path)
