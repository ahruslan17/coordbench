"""E12.2a/b: DeepSeek image (§1), egress allowlist (§2), container lifecycle (§3).

Unit tests need no docker. Integration tests carry ``pytest.mark.docker`` and are
skipped when the docker CLI or daemon is unavailable; they build the image once
per session and exercise the real host: cb-exp network, the FORWARD allowlist
block, container start, TLS to the allowed host and failure of everything else,
plus start → exec → stop with a stub OpenCode binary.
No model is called anywhere in this file.
"""

from __future__ import annotations

import ipaddress
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox" / "deepseek"
EGRESS_PY = SANDBOX / "egress.py"
BUILD_SH = SANDBOX / "build.sh"
VERSIONS = SANDBOX / "image" / "VERSIONS.txt"

sys.path.insert(0, str(SANDBOX))
import container  # noqa: E402
import egress  # noqa: E402

FAKE_KEY = "oc_sk_e12_2b_fake_key_must_not_leak_0123456789"
SESSION_ID = "ses_e122b0000000000000000000"


SUBNET = "172.31.255.0/24"
PINS = ["104.18.10.66", "104.18.11.66"]


# --------------------------------------------------------------------------- fakes


class FakeIptables:
    """In-memory iptables chains with the subset of iptables used by egress."""

    def __init__(self, rules=None, chains=None):
        self.calls: list[list[str]] = []
        self.chains = {
            name: [list(rule) for rule in specs] for name, specs in (chains or {}).items()
        }
        self.chains.setdefault("FORWARD", [])
        self.chains.setdefault("DOCKER-USER", [])
        if rules:
            self.chains["FORWARD"] = [list(rule) for rule in rules]

    @property
    def rules(self) -> list[list[str]]:
        """The FORWARD chain, the one the allowlist block must lead."""
        return self.chains["FORWARD"]

    def __call__(self, args):
        args = list(args)
        self.calls.append(args)
        if args[0] == "-S":
            chain = args[1]
            if chain not in self.chains:
                return 1, "", "iptables: No chain/target/match by that name."
            lines = [f"-N {chain}"]
            lines += [f"-A {chain} " + " ".join(rule) for rule in self.chains[chain]]
            lines.append(f"-A {chain} -j RETURN")
            return 0, "\n".join(lines) + "\n", ""
        if args[0] == "-I":
            chain = args[1]
            assert args[2].isdigit()
            self.chains.setdefault(chain, []).insert(int(args[2]) - 1, args[3:])
            return 0, "", ""
        if args[0] == "-D":
            chain = args[1]
            for index, rule in enumerate(self.chains.get(chain, [])):
                if rule == args[2:]:
                    del self.chains[chain][index]
                    return 0, "", ""
            return 1, "", "iptables: Bad rule (does a matching rule exist in that chain?)."
        return 1, "", f"unsupported fake call: {args}"


class FakeDocker:
    """In-memory docker network store (only the calls egress.py makes)."""

    def __init__(self, networks=None, ipv6=None):
        self.calls: list[list[str]] = []
        self.networks = {name: list(subnets) for name, subnets in (networks or {}).items()}
        self.ipv6 = dict(ipv6 or {})

    def __call__(self, args):
        args = list(args)
        self.calls.append(args)
        if args[:2] == ["network", "ls"]:
            return 0, "".join(f"{name}\n" for name in self.networks), ""
        if args[:2] == ["network", "inspect"]:
            name = args[-1]
            if name not in self.networks:
                return 1, "", f"Error: No such network: {name}"
            if "--format" in args:
                fmt = args[args.index("--format") + 1]
                if fmt == "{{.EnableIPv6}}":
                    return 0, "true" if self.ipv6.get(name) else "false", ""
            return 0, " ".join(self.networks[name]) + " ", ""
        if args[:2] == ["network", "create"]:
            name = args[-1]
            self.networks[name] = [args[args.index("--subnet") + 1]]
            return 0, name + "\n", ""
        return 1, "", f"unsupported fake call: {args}"


class FakeIp:
    """In-memory `ip rule` store (only what egress.py uses)."""

    def __init__(self, lines=None):
        self.calls: list[list[str]] = []
        self.lines = list(lines or [])

    def __call__(self, args):
        args = list(args)
        self.calls.append(args)
        if args[:2] == ["rule", "show"]:
            return 0, "".join(f"{p}:\t{line}\n" for p, line in enumerate(self.lines)), ""
        if args[:2] == ["rule", "add"]:
            net = args[args.index("to") + 1]
            table = args[args.index("lookup") + 1]
            line = f"from all to {net} lookup {table}"
            if line not in self.lines:
                self.lines.append(line)
            return 0, "", ""
        return 1, "", f"unsupported fake call: {args}"


def tagged(fake: FakeIptables) -> list[list[str]]:
    return egress.tagged_rules(fake)

# --------------------------------------------------------------------------- unit


def test_allowlist_rules_order_scope_and_ports():
    rules = egress.allowlist_rules(SUBNET, PINS)

    assert len(rules) == 2 + len(PINS)

    established, *allows, drop = rules
    assert "--ctstate" in established
    assert established[established.index("--ctstate") + 1] == "ESTABLISHED,RELATED"
    assert established[-2:] == ["-j", "ACCEPT"]

    assert [rule[rule.index("-d") + 1] for rule in allows] == [f"{ip}/32" for ip in PINS]
    for rule in allows:
        assert rule[rule.index("--dport") + 1] == "443"
        assert rule[rule.index("-p") + 1] == "tcp"

    assert drop[-2:] == ["-j", "DROP"]

    for rule in rules:
        # every rule is scoped to the cb-exp subnet and carries our tag
        assert rule[rule.index("-s") + 1] == SUBNET
        assert rule[rule.index("--comment") + 1] == egress.RULE_COMMENT


def test_allowlist_rules_only_match_the_cb_exp_subnet():
    rules = egress.allowlist_rules(SUBNET, PINS)
    assert {rule[rule.index("-s") + 1] for rule in rules} == {SUBNET}

    cb_exp = ipaddress.ip_network(SUBNET)
    for other in ("172.17.0.0/16", "192.168.16.0/20", "172.31.254.0/24"):
        assert not cb_exp.overlaps(ipaddress.ip_network(other))


def test_allowlist_rules_dedupe_and_reject_bad_input():
    rules = egress.allowlist_rules(SUBNET, ["1.2.3.4", "1.2.3.4"])
    assert len(rules) == 3

    with pytest.raises(egress.EgressError):
        egress.allowlist_rules(SUBNET, ["2001:db8::1"])
    with pytest.raises(egress.EgressError):
        egress.allowlist_rules("172.31.255.5/24", PINS)
    with pytest.raises(egress.EgressError):
        egress.allowlist_rules(SUBNET, ["not-an-ip"])


def test_helper_argv_is_short_lived_privileged_container_without_sudo():
    argv = egress.helper_argv("coordbench-egress-helper:abc", ["-S", "DOCKER-USER"])

    assert argv[:8] == [
        "docker", "run", "--rm", "--net=host", "--cap-add", "NET_ADMIN",
        "--entrypoint", "iptables",
    ]
    assert argv[8] == "coordbench-egress-helper:abc"
    assert argv[9:] == ["-S", "DOCKER-USER"]
    assert "sudo" not in argv
    assert not any(arg.endswith("/docker.sock") for arg in argv)

    ip_argv = egress.helper_argv("helper:abc", ["rule", "show"], "ip")
    assert ip_argv[ip_argv.index("--entrypoint") + 1] == "ip"
    assert ip_argv[-2:] == ["rule", "show"]


def test_default_helper_image_tag_follows_helper_dockerfile():
    tag = egress.helper_image()
    assert tag.startswith(egress.HELPER_IMAGE_PREFIX + ":")
    assert len(tag.split(":")[1]) == 12
    assert tag == egress.helper_image(SANDBOX / "egress-helper")


def test_apply_rules_is_idempotent_and_keeps_documented_order():
    fake = FakeIptables()
    egress.apply_rules(fake, SUBNET, PINS)
    first = tagged(fake)
    egress.apply_rules(fake, SUBNET, PINS)
    second = tagged(fake)

    assert first == second
    assert len(second) == 2 + len(PINS)
    assert second[0][second[0].index("--ctstate") + 1] == "ESTABLISHED,RELATED"
    assert second[-1][-2:] == ["-j", "DROP"]
    assert [rule[rule.index("-d") + 1] for rule in second[1:-1]] == [f"{ip}/32" for ip in PINS]


def test_apply_rules_replaces_stale_pins_for_the_same_subnet():
    stale = egress.allowlist_rules(SUBNET, ["203.0.113.9"])
    fake = FakeIptables(rules=stale)

    egress.apply_rules(fake, SUBNET, PINS)

    destinations = [rule[rule.index("-d") + 1] for rule in tagged(fake) if "-d" in rule]
    assert destinations == [f"{ip}/32" for ip in PINS]


def test_check_rules_detects_missing_extra_misordered_and_foreign():
    fake = FakeIptables()
    missing = egress.check_rules(fake, SUBNET, PINS)
    assert missing and "missing rules" in missing[0]

    egress.apply_rules(fake, SUBNET, PINS)
    assert egress.check_rules(fake, SUBNET, PINS) == []

    # iptables prints ctstate sorted differently; that must still compare equal
    fake.rules[0][fake.rules[0].index("--ctstate") + 1] = "RELATED,ESTABLISHED"
    assert egress.check_rules(fake, SUBNET, PINS) == []

    fake.rules.append(["-s", SUBNET, "-m", "comment", "--comment", egress.RULE_COMMENT, "-j", "ACCEPT"])
    extra = egress.check_rules(fake, SUBNET, PINS)
    assert extra and "extra rules" in extra[0]

    fake.rules.pop()
    fake.rules[1], fake.rules[2] = fake.rules[2], fake.rules[1]
    misordered = egress.check_rules(fake, SUBNET, PINS)
    assert misordered and "wrong order" in misordered[0]

    fake.rules.append(
        ["-s", "10.0.0.0/8", "-m", "comment", "--comment", egress.RULE_COMMENT, "-j", "ACCEPT"]
    )
    foreign = egress.check_rules(fake, SUBNET, PINS)
    assert foreign and "foreign sources" in " ".join(foreign)


def test_remove_rules_only_deletes_tagged_rules():
    foreign = ["-s", "10.0.0.0/8", "-j", "ACCEPT"]
    fake = FakeIptables(rules=[foreign, *egress.allowlist_rules(SUBNET, PINS)])

    removed = egress.remove_rules(fake)

    assert removed == 2 + len(PINS)
    assert tagged(fake) == []
    assert fake.rules == [foreign]
    assert egress.remove_rules(fake) == 0


def test_ensure_network_creates_once_and_refuses_clashes():
    docker = FakeDocker({"bridge": ["172.17.0.0/16"], "host": []})

    assert egress.ensure_network(docker, SUBNET) == egress.NETWORK_NAME
    create_calls = [call for call in docker.calls if call[:2] == ["network", "create"]]
    assert len(create_calls) == 1
    assert create_calls[0][create_calls[0].index("--subnet") + 1] == SUBNET

    assert egress.ensure_network(docker, SUBNET) == egress.NETWORK_NAME
    assert len([call for call in docker.calls if call[:2] == ["network", "create"]]) == 1

    with pytest.raises(egress.EgressError):
        egress.ensure_network(FakeDocker({egress.NETWORK_NAME: ["172.31.254.0/24"]}), SUBNET)

    with pytest.raises(egress.EgressError):
        egress.ensure_network(FakeDocker({"other": ["172.31.255.0/24"]}), SUBNET)


def test_ensure_return_route_is_idempotent():
    fake = FakeIp(["from all to 172.17.0.0/16 lookup main"])

    assert egress.ensure_return_route(fake, SUBNET) is True
    assert egress.ensure_return_route(fake, SUBNET) is False

    add_calls = [call for call in fake.calls if call[:2] == ["rule", "add"]]
    assert len(add_calls) == 1
    assert add_calls[0][add_calls[0].index("to") + 1] == SUBNET
    assert add_calls[0][add_calls[0].index("lookup") + 1] == "main"
    assert str(egress.IP_RULE_PRIORITY) in add_calls[0]
    assert fake.lines[1] == f"from all to {SUBNET} lookup main"


def test_check_return_route_reports_missing_rule():
    fake = FakeIp(["from all to 172.17.0.0/16 lookup main"])
    problems = egress.check_return_route(fake, SUBNET)
    assert problems and "missing host ip rule" in problems[0]

    egress.ensure_return_route(fake, SUBNET)
    assert egress.check_return_route(fake, SUBNET) == []


def test_container_dns_args_pin_hosts_and_use_unreachable_resolver():
    args = egress.container_dns_args({"opencode.ai": PINS})

    assert args[:2] == ["--dns", egress.UNREACHABLE_DNS]
    assert args[2:] == [
        "--add-host", f"opencode.ai:{PINS[0]}",
        "--add-host", f"opencode.ai:{PINS[1]}",
    ]


def test_allowlist_ips_are_deduplicated_and_sorted():
    ips = egress.allowlist_ips(
        {"opencode.ai": ["104.18.11.66", "104.18.10.66"]}, ["104.18.10.66", "10.0.0.1"]
    )
    assert ips == ["10.0.0.1", "104.18.10.66", "104.18.11.66"]


def test_resolve_hosts_returns_ipv4_only():
    resolved = egress.resolve_hosts(["localhost"])
    assert set(resolved) == {"localhost"}
    for ip in resolved["localhost"]:
        assert ipaddress.ip_address(ip).version == 4


# ---------------------------------------------------------- lifecycle unit (§3)


def recorded_events() -> list[str]:
    """Hand-written sample of the real `opencode run --format json` stream.

    Envelope shape verified against OpenCode 2.3.0: each line is
    ``{type, timestamp, sessionID, part|error}``; text parts carry
    ``time.end``, step_finish parts carry ``reason``, ``cost`` and ``tokens``.
    """
    base = {"sessionID": SESSION_ID}
    return [
        json.dumps(
            {
                "type": "step_start",
                "timestamp": 1764000000000,
                "part": {
                    "id": "prt_evt_a1",
                    "sessionID": SESSION_ID,
                    "messageID": "msg_a1",
                    "type": "step-start",
                    "snapshot": "snap-1",
                },
                **base,
            }
        ),
        json.dumps(
            {
                "type": "text",
                "timestamp": 1764000001000,
                "part": {
                    "id": "prt_evt_a2",
                    "sessionID": SESSION_ID,
                    "messageID": "msg_a1",
                    "type": "text",
                    "text": "Working on it.",
                    "time": {"start": 1764000000500, "end": 1764000001000},
                },
                **base,
            }
        ),
        json.dumps(
            {
                "type": "tool_use",
                "timestamp": 1764000001500,
                "part": {
                    "partID": "prt_evt_a3",
                    "sessionID": SESSION_ID,
                    "messageID": "msg_a1",
                    "type": "tool",
                    "id": "prt_tool_a3",
                    "tool": "bash",
                    "state": {
                        "status": "completed",
                        "input": {"command": "ls"},
                        "output": "README.md",
                        "title": "bash",
                        "metadata": {},
                        "time": {"start": 1764000001100, "end": 1764000001500},
                    },
                },
                **base,
            }
        ),
        json.dumps(
            {
                "type": "text",
                "timestamp": 1764000002000,
                "part": {
                    "id": "prt_evt_a4",
                    "sessionID": SESSION_ID,
                    "messageID": "msg_a1",
                    "type": "text",
                    "text": "Done.",
                    "time": {"start": 1764000001800, "end": 1764000002000},
                },
                **base,
            }
        ),
        json.dumps(
            {
                "type": "step_finish",
                "timestamp": 1764000002100,
                "part": {
                    "id": "prt_evt_a5",
                    "sessionID": SESSION_ID,
                    "messageID": "msg_a1",
                    "type": "step-finish",
                    "reason": "stop",
                    "snapshot": "snap-2",
                    "cost": 0.0012,
                    "tokens": {
                        "input": 1200,
                        "output": 340,
                        "reasoning": 50,
                        "cache": {"read": 800, "write": 100},
                    },
                },
                **base,
            }
        ),
        json.dumps(
            {
                "type": "step_finish",
                "timestamp": 1764000003100,
                "part": {
                    "id": "prt_evt_a6",
                    "sessionID": SESSION_ID,
                    "messageID": "msg_a1",
                    "type": "step-finish",
                    "reason": "stop",
                    "cost": 0.0003,
                    "tokens": {
                        "input": 200,
                        "output": 20,
                        "reasoning": 0,
                        "cache": {"read": 0, "write": 0},
                    },
                },
                **base,
            }
        ),
        json.dumps(
            {
                "type": "error",
                "timestamp": 1764000003200,
                "sessionID": "",
                "error": {"type": "unknown", "message": "provider exploded"},
            }
        ),
        "opencode: not a json event, kept as an error",
    ]


def write_events(path: Path, events: list[str] | None = None) -> Path:
    path.write_text("\n".join(events or recorded_events()) + "\n")
    return path


def test_container_name_is_derived_from_run_dir(tmp_path):
    assert container.container_name(tmp_path / "task__pair__r1") == "cb-ds-task__pair__r1"
    for bad in ("", "with space", "bad!"):
        with pytest.raises(container.ContainerError):
            container.container_name(Path(bad))


def test_start_argv_has_exactly_two_binds_and_is_locked_down(tmp_path):
    run_dir = tmp_path / "run_x"
    (run_dir / "ds").mkdir(parents=True)
    (run_dir / "work").mkdir()

    argv = container.start_argv(
        run_dir, "coordbench-deepseek:abc", 2, "2g", 256, {"opencode.ai": ["104.18.10.66"]}
    )

    binds = [argv[index + 1] for index, item in enumerate(argv) if item == "-v"]
    ds = (run_dir / "ds").resolve()
    work = (run_dir / "work").resolve()
    assert binds == [f"{ds}:/ds:rw", f"{work}:/work:ro"]
    assert "--volume" not in argv

    joined = " ".join(argv)
    assert "/var/run/docker.sock" not in joined
    assert str(Path.home()) not in joined
    assert "/home/ruslan" not in joined
    assert ".config/opencode" not in joined

    assert "--read-only" in argv
    assert argv[argv.index("--cap-drop") + 1] == "ALL"
    assert argv[argv.index("--security-opt") + 1] == "no-new-privileges"
    assert "--init" in argv
    assert argv[argv.index("--user") + 1] == f"{os.getuid()}:{os.getgid()}"
    assert argv[argv.index("--network") + 1] == egress.NETWORK_NAME
    assert argv[argv.index("--dns") + 1] == egress.UNREACHABLE_DNS
    assert "opencode.ai:104.18.10.66" in argv
    tmpfs = [argv[index + 1] for index, item in enumerate(argv) if item == "--tmpfs"]
    assert any(entry.startswith("/tmp:") for entry in tmpfs)
    assert any(entry.startswith("/home/agent:") for entry in tmpfs)
    assert argv[-3:] == ["coordbench-deepseek:abc", "sleep", "infinity"]


def test_start_argv_rejects_bad_limits(tmp_path):
    run_dir = tmp_path / "run_limits"
    (run_dir / "ds").mkdir(parents=True)
    (run_dir / "work").mkdir()
    for cpus, memory, pids in ((0, "2g", 128), (2, "", 128), (2, "2g", 0)):
        with pytest.raises(container.ContainerError):
            container.start_argv(run_dir, "img", cpus, memory, pids, {"opencode.ai": ["1.2.3.4"]})


class FakeContainerDocker:
    """Fake docker CLI for start/stop: bridge network store, run, exec, cp, rm."""

    def __init__(self):
        self.calls: list[list[str]] = []
        self.networks = {"bridge": ["172.17.0.0/16"]}
        self.existing: set[str] = set()
        self.run_code = 0
        self.exec_code = 0

    def __call__(self, args):
        args = list(args)
        self.calls.append(args)
        if args[:2] == ["network", "ls"]:
            return 0, "".join(f"{name}\n" for name in self.networks), ""
        if args[:2] == ["network", "inspect"]:
            name = args[-1]
            if name not in self.networks:
                return 1, "", f"Error: No such network: {name}"
            return 0, " ".join(self.networks[name]) + " ", ""
        if args[:2] == ["network", "create"]:
            name = args[-1]
            self.networks[name] = [args[args.index("--subnet") + 1]]
            return 0, name + "\n", ""
        if args[:2] == ["run", "-d"]:
            if self.run_code != 0:
                return self.run_code, "", "simulated run failure"
            self.existing.add("fakecid")
            return 0, "fakecid\n", ""
        if args[:2] == ["exec", "fakecid"]:
            return self.exec_code, "", "" if self.exec_code == 0 else "simulated exec failure"
        if args[:2] == ["inspect", "--format"]:
            if args[-1] in self.existing:
                return 0, args[-1] + "\n", ""
            return 1, "", "No such object"
        if args[:2] == ["cp", "fakecid:" + container.DATA_DIR + "/."]:
            return 0, "", ""
        if args[:2] == ["rm", "-f"]:
            self.existing.discard(args[-1])
            return 0, args[-1] + "\n", ""
        return 1, "", f"unsupported fake call: {args}"


def test_start_uses_argv_and_writes_keyless_config(tmp_path):
    run_dir = tmp_path / "run_alpha"
    (run_dir / "ds").mkdir(parents=True)
    (run_dir / "work").mkdir()
    fake = FakeContainerDocker()
    ipt = FakeIptables()

    cid = container.start(
        run_dir, "img:tag", 2, "2g", 128,
        host_ips={"opencode.ai": ["104.18.10.66"]},
        docker=fake,
        ip_runner=FakeIp(),
        iptables=ipt,
    )

    assert cid == "fakecid"
    run_call = next(call for call in fake.calls if call[:2] == ["run", "-d"])
    assert run_call[run_call.index("--name") + 1] == "cb-ds-run_alpha"
    assert egress.NETWORK_NAME in fake.networks

    # the allowlist is installed for exactly the IP that is pinned in /etc/hosts
    assert "opencode.ai:104.18.10.66" in run_call
    tagged = egress.tagged_rules(ipt)
    assert [rule[rule.index("-d") + 1] for rule in tagged if "-d" in rule] == ["104.18.10.66/32"]
    info = json.loads((run_dir / container.CONTAINER_INFO).read_text())
    assert info["container_id"] == "fakecid"
    assert info["pinned_ips"] == ["104.18.10.66"]
    assert info["allowlist_ips"] == ["104.18.10.66"]
    assert info["network"] == egress.NETWORK_NAME

    exec_call = next(call for call in fake.calls if call[:2] == ["exec", "fakecid"])
    assert container.CONFIG_PATH in exec_call
    config = json.loads(exec_call[-1])
    provider = config["provider"]["opencode-go"]
    assert provider["options"]["baseURL"] == container.BASE_URL
    assert provider["options"]["apiKey"] == "{env:OPENCODE_GO_KEY}"
    assert config["model"] == container.MODEL
    assert config["autoupdate"] is False
    assert provider["models"][container.MODEL_ID]

    everything = json.dumps(fake.calls) + json.dumps(config)
    assert FAKE_KEY not in everything
    assert "apiKey" in provider["options"]


class CheckFailingIptables(FakeIptables):
    """Passes apply's own check, then fails the explicit verification."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.listings = 0

    def __call__(self, args):
        if args[0] == "-S":
            self.listings += 1
            if self.listings >= 4:
                return 1, "", "simulated DOCKER-USER read failure"
        return super().__call__(args)


def test_start_keeps_older_pinned_ips_and_records_applied_list(tmp_path):
    run_dir = tmp_path / "run_union"
    (run_dir / "ds").mkdir(parents=True)
    (run_dir / "work").mkdir()
    old, new = "203.0.113.9", "104.18.10.66"
    fake = FakeContainerDocker()
    ipt = FakeIptables(rules=egress.allowlist_rules(SUBNET, [old]))

    container.start(
        run_dir, "img:tag", host_ips={"opencode.ai": [new]},
        docker=fake, ip_runner=FakeIp(), iptables=ipt,
    )

    run_call = next(call for call in fake.calls if call[:2] == ["run", "-d"])
    assert f"opencode.ai:{new}" in run_call
    assert f"opencode.ai:{old}" not in run_call
    destinations = [
        rule[rule.index("-d") + 1] for rule in egress.tagged_rules(ipt) if "-d" in rule
    ]
    assert destinations == [f"{new}/32", f"{old}/32"]
    info = json.loads((run_dir / container.CONTAINER_INFO).read_text())
    assert info["pinned_ips"] == [new]
    assert info["allowlist_ips"] == [new, old]


def test_start_refuses_to_run_when_allowlist_check_fails(tmp_path):
    run_dir = tmp_path / "run_egress_fail"
    (run_dir / "ds").mkdir(parents=True)
    (run_dir / "work").mkdir()
    fake = FakeContainerDocker()

    with pytest.raises(container.ContainerError, match="egress allowlist"):
        container.start(
            run_dir, "img:tag", host_ips={"opencode.ai": ["104.18.10.66"]},
            docker=fake, ip_runner=FakeIp(), iptables=CheckFailingIptables(),
        )

    assert not any(call[:2] == ["run", "-d"] for call in fake.calls)
    assert fake.existing == set()
    assert not (run_dir / container.CONTAINER_INFO).exists()


def test_start_removes_container_when_config_write_fails(tmp_path):
    run_dir = tmp_path / "run_beta"
    (run_dir / "ds").mkdir(parents=True)
    (run_dir / "work").mkdir()
    fake = FakeContainerDocker()
    fake.exec_code = 1

    with pytest.raises(container.ContainerError):
        container.start(
            run_dir, "img:tag", host_ips={"opencode.ai": ["1.2.3.4"]},
            docker=fake, ip_runner=FakeIp(), iptables=FakeIptables(),
        )

    assert ["rm", "-f", "fakecid"] in fake.calls
    assert "fakecid" not in fake.existing


def test_start_failure_does_not_leave_a_name_behind(tmp_path):
    run_dir = tmp_path / "run_gamma"
    (run_dir / "ds").mkdir(parents=True)
    (run_dir / "work").mkdir()
    fake = FakeContainerDocker()
    fake.run_code = 1

    with pytest.raises(container.ContainerError):
        container.start(
            run_dir, "img:tag", host_ips={"opencode.ai": ["1.2.3.4"]},
            docker=fake, ip_runner=FakeIp(), iptables=FakeIptables(),
        )
    assert not any(call[:2] == ["rm", "-f"] for call in fake.calls)


def test_start_requires_both_bind_sources(tmp_path):
    run_dir = tmp_path / "run_delta"
    (run_dir / "ds").mkdir(parents=True)
    with pytest.raises(container.ContainerError):
        container.start(
            run_dir, "img:tag", host_ips={"opencode.ai": ["1.2.3.4"]},
            docker=FakeContainerDocker(), ip_runner=FakeIp(), iptables=FakeIptables(),
        )


def test_stop_copies_logs_then_removes_and_is_idempotent(tmp_path):
    fake = FakeContainerDocker()
    fake.existing.add("fakecid")
    copied_to: list[Path] = []

    def copier(cid, dest):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "session.log").write_text("session log")
        copied_to.append(dest)

    result = container.stop("fakecid", tmp_path / "logs", docker=fake, copy_dir=copier)

    assert result["copied"] is True
    assert result["removed"] is True
    assert result["logs_dir"] == str(tmp_path / "logs" / "deepseek")
    assert copied_to == [tmp_path / "logs" / "deepseek"]
    assert (tmp_path / "logs" / "deepseek" / "session.log").read_text() == "session log"

    again = container.stop("fakecid", tmp_path / "logs", docker=fake, copy_dir=copier)
    assert again["copied"] is False
    assert again["removed"] is False
    assert again["errors"] == []
    assert len(copied_to) == 1


def test_stop_reports_copy_failure_but_still_removes(tmp_path):
    fake = FakeContainerDocker()
    fake.existing.add("fakecid")

    def copier(cid, dest):
        raise container.ContainerError("cannot copy")

    result = container.stop("fakecid", tmp_path / "logs", docker=fake, copy_dir=copier)

    assert result["copied"] is False
    assert result["removed"] is True
    assert result["errors"] == ["cannot copy"]
    assert "fakecid" not in fake.existing


def test_exec_argv_passes_key_by_name_and_disables_network_calls():
    argv = container.exec_argv("cid123", "/ds/thread", "prompt text", "ses_1")

    assert argv[:3] == ["docker", "exec", "--workdir"]
    assert argv[argv.index("--workdir") + 1] == "/ds/thread"
    key_index = argv.index(container.KEY_ENV)
    assert argv[key_index - 1] == "-e"
    # no "=value" for the key: docker takes it from its own environment
    assert not any(item.startswith(container.KEY_ENV + "=") for item in argv)
    for name, value in container.DISABLE_ENV.items():
        assert f"{name}={value}" in argv
    assert "--standalone" in argv
    assert argv[argv.index("--format") + 1] == "json"
    assert argv[argv.index("--model") + 1] == container.MODEL
    assert argv[argv.index("--session") + 1] == "ses_1"
    assert argv[-1] == "prompt text"
    assert "docker.sock" not in " ".join(argv)

    # the timeout wrapper runs *inside* the container, before OpenCode
    start = argv.index("timeout")
    assert argv[start:start + 4] == ["timeout", "-s", "KILL", "1800s"]
    assert start < argv.index("opencode")
    assert start > argv.index("cid123")


def test_exec_argv_timeout_wrapper_takes_seconds_from_caller():
    argv = container.exec_argv("cid123", "/ds/thread", "p", timeout_s=1.5)
    start = argv.index("timeout")
    assert argv[start:start + 4] == ["timeout", "-s", "KILL", "1.5s"]


def test_exec_cmd_argv_is_scoped_to_cwd_and_container():
    argv = container.exec_cmd_argv(
        "cid123", "/ds/thread", ["python", "-m", "pytest", "-q"], timeout_s=5
    )
    assert argv == [
        "docker", "exec", "--workdir", "/ds/thread", "cid123",
        "timeout", "-s", "KILL", "5s",
        "python", "-m", "pytest", "-q",
    ]
    with pytest.raises(container.ContainerError):
        container.exec_cmd_argv("cid123", "relative", ["true"])
    with pytest.raises(container.ContainerError):
        container.exec_cmd_argv("cid123", "/ds", [])
    for bad in (0, -1, "x"):
        with pytest.raises(container.ContainerError):
            container.exec_cmd_argv("cid123", "/ds", ["true"], timeout_s=bad)


def test_host_api_key_from_jsonc_config_with_env_reference(tmp_path, monkeypatch):
    monkeypatch.delenv(container.KEY_ENV, raising=False)
    monkeypatch.setenv("CB_TEST_KEY", FAKE_KEY)
    config = tmp_path / "opencode.jsonc"
    config.write_text(
        """
        {
          // hand-edited config with a comment and a trailing comma
          "provider": {
            "opencode-go": {
              "options": {
                "baseURL": "https://opencode.ai/inference/go/openai/v1",
                "apiKey": "{env:CB_TEST_KEY}",
              },
            },
          },
        }
        """
    )
    assert container.host_api_key(config_path=config, auth_path=tmp_path / "missing.json") == FAKE_KEY


def test_host_api_key_literal_then_auth_fallback(tmp_path, monkeypatch):
    monkeypatch.delenv(container.KEY_ENV, raising=False)
    config = tmp_path / "opencode.json"
    config.write_text(json.dumps({"provider": {"opencode-go": {"options": {"apiKey": FAKE_KEY}}}}))
    assert container.host_api_key(config_path=config, auth_path=tmp_path / "missing.json") == FAKE_KEY

    auth = tmp_path / "auth.json"
    auth.write_text(json.dumps({"opencode-go": {"type": "api", "key": FAKE_KEY}}))
    assert container.host_api_key(
        config_path=tmp_path / "missing.json", auth_path=auth
    ) == FAKE_KEY


def test_host_api_key_override_and_missing_error_never_leaks(tmp_path, monkeypatch):
    monkeypatch.setenv(container.KEY_ENV, FAKE_KEY)
    assert container.host_api_key(
        config_path=tmp_path / "missing.json", auth_path=tmp_path / "missing-auth.json"
    ) == FAKE_KEY

    monkeypatch.delenv(container.KEY_ENV, raising=False)
    with pytest.raises(container.ContainerError) as caught:
        container.host_api_key(
            config_path=tmp_path / "missing.json", auth_path=tmp_path / "missing-auth.json"
        )
    assert FAKE_KEY not in str(caught.value)
    assert "opencode-go" in str(caught.value)


def test_parse_events_recorded_stream(tmp_path):
    raw = write_events(tmp_path / "events.jsonl")

    parsed = container.parse_events(raw)

    assert parsed["session_id"] == SESSION_ID
    assert parsed["text"] == "Working on it.\n\nDone."
    assert parsed["errors"] == ["provider exploded", "opencode: not a json event, kept as an error"]
    assert len(parsed["steps"]) == 2
    assert parsed["steps"][0] == {
        "reason": "stop", "cost": 0.0012, "input": 1200, "output": 340,
        "reasoning": 50, "cache_read": 800, "cache_write": 100,
    }
    usage = parsed["usage"]
    assert usage["input"] == 1400
    assert usage["output"] == 360
    assert usage["reasoning"] == 50
    assert usage["cache_read"] == 800
    assert usage["cache_write"] == 100
    assert usage["cost"] == pytest.approx(0.0015)


def test_parse_events_keeps_previous_session_and_skips_streaming_text(tmp_path):
    events = [
        json.dumps(
            {
                "type": "text",
                "timestamp": 1,
                "sessionID": "",
                "part": {
                    "id": "prt_1",
                    "sessionID": "",
                    "messageID": "msg_1",
                    "type": "text",
                    "text": "still streaming",
                    "time": {"start": 1},
                },
            }
        ),
        json.dumps(
            {
                "type": "step_finish",
                "timestamp": 2,
                "part": {"id": "prt_2", "type": "step-finish", "reason": "tool-calls"},
            }
        ),
        "truncated {json",
    ]
    parsed = container.parse_events(write_events(tmp_path / "e.jsonl", events), "ses_prev")

    assert parsed["text"] == ""
    assert parsed["session_id"] == "ses_prev"
    assert parsed["errors"] == ["truncated {json"]
    assert parsed["steps"] == [
        {"reason": "tool-calls", "cost": 0.0, "input": 0, "output": 0,
         "reasoning": 0, "cache_read": 0, "cache_write": 0}
    ]
    assert parsed["usage"] == {
        "input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0, "cost": 0.0,
    }


# --------------------------------------------------------------------- integration

docker_available = shutil.which("docker") is not None and subprocess.run(
    ["docker", "info"], capture_output=True, text=True
).returncode == 0


def docker(fn):
    """Mark an integration test: `docker` marker, skipped when docker is absent."""
    fn = pytest.mark.docker(fn)
    return pytest.mark.skipif(not docker_available, reason="docker is not available")(fn)


def _run(argv, *, check=True, timeout=1800):
    proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    if check:
        assert proc.returncode == 0, f"{argv}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    return proc


def _docker(*args, check=True, timeout=300):
    return _run(["docker", *args], check=check, timeout=timeout)


def _exec(cid, code, timeout=60):
    return _docker("exec", cid, "python", "-c", code, check=False, timeout=timeout)


def _versions() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in VERSIONS.read_text().splitlines():
        if ":" not in line or line.startswith(("#", " ")):
            continue
        key, value = line.split(":", 1)
        values[key.strip()] = value.strip()
    return values


@pytest.fixture(scope="session")
def built_image() -> dict[str, str]:
    if not docker_available:
        pytest.skip("docker is not available")
    _run([str(BUILD_SH)], timeout=3600)
    values = _versions()
    assert values["image_tag"].startswith("coordbench-deepseek:")
    assert values["image_id"].startswith("sha256:")
    return values


@docker
def test_image_builds_and_records_versions(built_image):
    values = built_image
    dockerfile = (SANDBOX / "image" / "Dockerfile").read_text()
    requirements = (SANDBOX / "image" / "requirements.txt").read_text()

    assert values["base_image"] == "python:3.11-slim-bookworm"
    assert values["base_digest"] in dockerfile
    assert values["base_digest"] == (
        "sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1"
    )
    assert "sha256:" in values["base_image_id"]

    assert "2.3.0" in values["opencode_version"]
    assert values["opencode_asset"].startswith("opencode-linux-x64.tar.gz sha256:")
    assert "Python 3.11" in values["python_version"]

    versions_text = VERSIONS.read_text()
    for needle in ("pytest==9.2.0", "ruff==0.17.6", "mypy==2.4.1"):
        assert needle in requirements
        assert needle in versions_text

    tag = values["image_tag"]
    inside = _docker("run", "--rm", "--entrypoint", "opencode", tag, "--version", timeout=120)
    assert "2.3.0" in inside.stdout

    for tool, flag in (("python", "--version"), ("git", "--version"), ("ruff", "--version"), ("mypy", "--version")):
        proc = _docker("run", "--rm", "--entrypoint", tool, tag, flag, check=False, timeout=120)
        assert proc.returncode == 0, f"{tool} missing in image: {proc.stderr}"

    # nothing beyond the allowed tool set
    for tool in ("curl", "wget", "docker", "sudo"):
        proc = _docker("run", "--rm", "--entrypoint", "sh", tag, "-c", f"command -v {tool}", check=False)
        assert proc.returncode != 0, f"unexpected tool in image: {tool}"


@docker
def test_container_is_read_only_except_ds_and_tmp_and_egress_is_allowlisted(built_image):
    tag = built_image["image_tag"]
    host_ips = egress.resolve_hosts(["opencode.ai"])
    ips = egress.allowlist_ips(host_ips)
    assert ips, "opencode.ai did not resolve"

    assert _run([sys.executable, str(EGRESS_PY), "apply", "--subnet", SUBNET], timeout=180).returncode == 0
    cid = None
    tmp = tempfile.mkdtemp(prefix="cb-ds-test-")
    ds = Path(tmp) / "ds"
    work = Path(tmp) / "work"
    ds.mkdir()
    work.mkdir()
    name = f"cb-ds-test-{uuid.uuid4().hex[:10]}"
    try:
        run_args = [
            "run", "-d", "--name", name,
            "--network", egress.NETWORK_NAME,
            "--user", f"{os.getuid()}:{os.getgid()}",
            "--read-only",
            "--tmpfs", "/tmp:rw,size=64m",
            "--tmpfs", "/home/agent:rw,size=64m,mode=1777",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--init",
            "-v", f"{ds}:/ds:rw",
            "-v", f"{work}:/work:ro",
            *egress.container_dns_args(host_ips),
            "--dns-opt", "timeout:1",
            "--dns-opt", "attempts:1",
            tag, "sleep", "infinity",
        ]
        _docker(*run_args)
        cid = _docker("inspect", "--format", "{{.Id}}", name).stdout.strip()
        assert cid

        assert _exec(cid, "open('/ds/probe.txt','w').write('ok')").returncode == 0, "  /ds must be writable"
        assert (ds / "probe.txt").read_text() == "ok"

        for path in ("/work/probe.txt", "/usr/probe.txt", "/etc/probe.txt"):
            result = _exec(cid, f"open({path!r},'w').write('no')")
            assert result.returncode != 0, f"{path} must not be writable"

        assert _exec(cid, "import os;print(os.getuid())").stdout.strip() == str(os.getuid())
        assert _exec(cid, "import os;print(os.path.exists('/var/run/docker.sock'))").stdout.strip() == "False"

        # allowed: TLS to opencode.ai (pinned IP via /etc/hosts)
        allowed = (
            "import socket,ssl;"
            f"ip=socket.gethostbyname('opencode.ai');print(ip);"
            "raw=socket.create_connection((ip,443),timeout=10);"
            "ctx=ssl.create_default_context();"
            "ctx.wrap_socket(raw,server_hostname='opencode.ai');print('tls-ok')"
        )
        proc = _exec(cid, allowed)
        assert proc.returncode == 0, f"HTTPS to opencode.ai must work: {proc.stderr}"
        assert "tls-ok" in proc.stdout
        assert proc.stdout.splitlines()[0] in ips

        # blocked: other hosts over HTTPS (DNS is dropped too)
        for url in ("https://example.com", "https://pypi.org"):
            code = (
                "import urllib.request;"
                f"urllib.request.urlopen({url!r},timeout=5)"
            )
            assert _exec(cid, code, timeout=60).returncode != 0, f"{url} must fail"

        # blocked: raw TCP to another IP
        assert _exec(
            cid, "import socket;socket.create_connection(('1.1.1.1',443),timeout=5)"
        ).returncode != 0

        # blocked: DNS for any other name
        assert _exec(cid, "import socket;socket.gethostbyname('github.com')", timeout=60).returncode != 0
    finally:
        if cid:
            _docker("rm", "-f", cid, check=False)
        shutil.rmtree(tmp, ignore_errors=True)
        _run([sys.executable, str(EGRESS_PY), "remove"], timeout=180)

    assert _docker("ps", "-a", "--filter", f"name={name}", "--format", "{{.ID}}").stdout.strip() == ""
    assert egress.tagged_rules(egress.make_iptables(egress.helper_image())) == []


def _stub_opencode(run_dir: Path, *, delay_s: float = 0.0, echo_key: bool = False) -> Path:
    """Executable fake `opencode` that replays the recorded event stream."""
    stub_dir = run_dir / "ds" / ".stub"
    stub_dir.mkdir(parents=True, exist_ok=True)
    write_events(stub_dir / "events.jsonl")
    leak = (
        "sys.stdout.write('env-key=' + os.environ.get('OPENCODE_GO_KEY', '') + '\\n')\n"
        if echo_key
        else ""
    )
    stub = stub_dir / "opencode"
    stub.write_text(
        "#!/usr/local/bin/python\n"
        "import os, sys, time\n"
        "open('/ds/.stub/pid','w').write(str(os.getpid()))\n"
        f"time.sleep({delay_s!r})\n"
        "sys.stdout.write(open('/ds/.stub/events.jsonl').read())\n"
        + leak
    )
    stub.chmod(0o755)
    return stub


def _stub_pid(run_dir: Path) -> int:
    return int((run_dir / "ds" / ".stub" / "pid").read_text())


def _wait_pid_gone(cid: str, pid: int, timeout: float = 10.0) -> None:
    """Wait until `pid` no longer exists inside the container."""
    code = "import os,sys;print(os.path.exists('/proc/'+sys.argv[1]))"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        out = container.exec_cmd(cid, "/ds", ["python", "-c", code, str(pid)])
        if out["stdout"].strip() == "False":
            return
        time.sleep(0.2)
    pytest.fail(f"pid {pid} still running in {cid}")


@docker
def test_egress_apply_and_remove_leave_foreign_rules_alone(built_image):
    ipt = egress.make_iptables(egress.helper_image())
    sentinel = ["-s", "198.51.100.0/24", "-m", "comment", "--comment", "cb-sentinel", "-j", "ACCEPT"]
    forward_sentinel = [
        "-s", "198.51.100.0/24", "-d", "198.51.100.10/32", "-j", "ACCEPT",
    ]
    assert ipt(["-I", egress.LEGACY_CHAIN, "1", *sentinel])[0] == 0
    assert ipt(["-I", egress.RULE_CHAIN, "1", *forward_sentinel])[0] == 0
    try:
        assert _run([sys.executable, str(EGRESS_PY), "apply", "--subnet", SUBNET]).returncode == 0
        assert egress.check_rules(ipt, SUBNET, egress.allowlist_ips(egress.resolve_hosts(["opencode.ai"]))) == []

        # the block leads FORWARD; the foreign forward rule is still there
        chain = egress.chain_rules(ipt, egress.RULE_CHAIN)
        assert egress.tagged_rules(ipt) and chain[0] == egress.tagged_rules(ipt)[0]
        assert forward_sentinel in chain

        listing = ipt(["-S", egress.LEGACY_CHAIN])[1]
        assert "cb-sentinel" in listing

        assert _run([sys.executable, str(EGRESS_PY), "remove"]).returncode == 0
        assert egress.tagged_rules(ipt) == []
        assert egress.tagged_rules(ipt, egress.LEGACY_CHAIN) == []
        assert forward_sentinel in egress.chain_rules(ipt, egress.RULE_CHAIN)
        listing = ipt(["-S", egress.LEGACY_CHAIN])[1]
        assert "cb-sentinel" in listing
    finally:
        ipt(["-D", egress.LEGACY_CHAIN, *sentinel])
        ipt(["-D", egress.RULE_CHAIN, *forward_sentinel])
        egress.remove_rules(ipt)


@docker
def test_lifecycle_start_exec_stop_leaves_no_container_and_never_leaks_key(built_image, tmp_path, monkeypatch):
    """start → exec_cmd → exec_opencode(stub) → stop; no model is called."""
    tag = built_image["image_tag"]
    run_dir = tmp_path / "run_lifecycle"
    (run_dir / "ds" / "proj").mkdir(parents=True)
    (run_dir / "work").mkdir()
    (run_dir / "work" / "marker.txt").write_text("hello\n")
    _stub_opencode(run_dir, echo_key=True)
    logs = run_dir / "logs"
    name = container.container_name(run_dir)

    # The container must only ever see the key as an env-var *name*; use a fake
    # value so a real secret cannot leak into the test output even on failure.
    monkeypatch.setenv(container.KEY_ENV, FAKE_KEY)
    cid = None
    ipt = egress.make_iptables(egress.helper_image())
    try:
        cid = container.start(run_dir, tag, cpus=1, memory="512m", pids=128)
        assert cid

        info = json.loads((run_dir / container.CONTAINER_INFO).read_text())
        assert info["container_id"] == cid
        assert info["pinned_ips"]
        assert set(info["pinned_ips"]) <= set(info["allowlist_ips"])
        assert egress.check_rules(ipt, SUBNET, info["allowlist_ips"]) == []

        inspect = json.loads(_docker("inspect", cid).stdout)[0]
        assert inspect["Name"] == "/" + name
        host = inspect["HostConfig"]
        assert host["ReadonlyRootfs"] is True
        assert host["CapDrop"] == ["ALL"]
        assert any("no-new-privileges" in option for option in host["SecurityOpt"])
        assert inspect["Config"]["User"] == f"{os.getuid()}:{os.getgid()}"
        binds = sorted(host["Binds"])
        ds = (run_dir / "ds").resolve()
        work = (run_dir / "work").resolve()
        assert binds == sorted([f"{ds}:/ds:rw", f"{work}:/work:ro"])
        assert not any("docker.sock" in bind for bind in binds)
        assert egress.NETWORK_NAME in inspect["NetworkSettings"]["Networks"]

        def run(code, cwd="/ds"):
            return container.exec_cmd(cid, cwd, ["python", "-c", code])

        assert run("import os;print(os.getuid())")["stdout"].strip() == str(os.getuid())
        assert run("open('/ds/probe.txt','w').write('ok')")["exit_code"] == 0
        assert (run_dir / "ds" / "probe.txt").read_text() == "ok"
        assert run("open('/home/agent/probe.txt','w').write('ok')")["exit_code"] == 0
        for path in ("/work/probe.txt", "/usr/probe.txt", "/etc/probe.txt"):
            assert run(f"open({path!r},'w').write('no')")["exit_code"] != 0, path
        assert run("import os;print(os.path.exists('/var/run/docker.sock'))")["stdout"].strip() == "False"
        assert run("print(open('/work/marker.txt').read().strip())")["stdout"].strip() == "hello"

        # OpenCode's data dir must have something to copy out at stop.
        assert run(
            "import os;os.makedirs('/home/agent/.local/share/opencode/log',exist_ok=True);"
            "open('/home/agent/.local/share/opencode/log/session.log','w').write('session log')"
        )["exit_code"] == 0

        raw = run_dir / "logs" / "raw" / "m1.jsonl"
        result = container.exec_opencode(
            cid, "/ds/proj", "hello", raw_log=raw,
            opencode_bin="/ds/.stub/opencode", timeout_s=60,
        )
        assert result["text"] == "Working on it.\n\nDone."
        assert result["session_id"] == SESSION_ID
        assert result["timeout"] is False
        assert result["exit_code"] == 0
        assert result["raw_log"] == str(raw)
        assert len(result["steps"]) == 2
        assert result["usage"]["input"] == 1400
        assert result["usage"]["cache_read"] == 800

        # The stub echoes the key from its environment: the stream pump must
        # redact it before anything reaches the host log or the report.
        log_text = raw.read_text()
        assert log_text == "\n".join(recorded_events()) + "\nenv-key=" + container.REDACTED + "\n"
        assert FAKE_KEY not in log_text
        assert result["errors"][-1] == "env-key=" + container.REDACTED

        # The key is passed through the docker CLI environment, so neither the
        # container config, the run tree nor the report may contain it.
        assert FAKE_KEY not in json.dumps(result)
        assert FAKE_KEY not in _docker("inspect", cid).stdout
        for path in run_dir.rglob("*"):
            if path.is_file():
                assert FAKE_KEY not in path.read_text(errors="replace"), path

        stopped = container.stop(cid, logs)
        assert stopped["copied"] is True
        assert stopped["removed"] is True
        copied = logs / "deepseek" / "log" / "session.log"
        assert copied.read_text() == "session log"
        assert FAKE_KEY not in copied.read_text()
        cid = None

        assert _docker("ps", "-a", "--filter", f"name={name}", "--format", "{{.ID}}").stdout.strip() == ""
        again = container.stop(stopped["container_id"], logs)
        assert again["copied"] is False
        assert again["removed"] is False
        assert again["errors"] == []
    finally:
        if cid:
            container.stop(cid, logs)
        egress.remove_rules(ipt)


@docker
def test_timeout_kills_only_the_command_not_the_container(built_image, tmp_path, monkeypatch):
    tag = built_image["image_tag"]
    run_dir = tmp_path / "run_timeout"
    (run_dir / "ds" / "proj").mkdir(parents=True)
    (run_dir / "work").mkdir()
    _stub_opencode(run_dir, delay_s=30.0)
    logs = run_dir / "logs"
    monkeypatch.setenv(container.KEY_ENV, FAKE_KEY)

    sleeper = run_dir / "ds" / ".stub" / "sleeper.py"
    sleeper.write_text(
        "import os, time\n"
        "open('/ds/.stub/pid','w').write(str(os.getpid()))\n"
        "time.sleep(30)\n"
    )

    ipt = egress.make_iptables(egress.helper_image())
    cid = None
    try:
        cid = container.start(run_dir, tag, cpus=1, memory="512m", pids=128)

        # exec_cmd: a timed-out visible test dies inside the container too
        checked = container.exec_cmd(
            cid, "/ds", ["python", "/ds/.stub/sleeper.py"], timeout_s=1
        )
        assert checked["timeout"] is True
        _wait_pid_gone(cid, _stub_pid(run_dir))
        assert container.exec_cmd(cid, "/ds", ["python", "-c", "print('alive')"])["stdout"].strip() == "alive"

        # exec_opencode: only this turn is killed, the container keeps running
        result = container.exec_opencode(
            cid, "/ds/proj", "hello", raw_log=run_dir / "logs" / "raw" / "t.jsonl",
            opencode_bin="/ds/.stub/opencode", timeout_s=1,
        )
        assert result["timeout"] is True
        assert result["errors"][-1] == "timeout after 1s"
        assert result["duration_s"] < 20
        assert FAKE_KEY not in json.dumps(result)
        _wait_pid_gone(cid, _stub_pid(run_dir))
        running = _docker("inspect", "--format", "{{.State.Running}}", cid).stdout.strip()
        assert running == "true"
        assert container.exec_cmd(cid, "/ds", ["python", "-c", "print('alive')"])["stdout"].strip() == "alive"
    finally:
        if cid:
            stopped = container.stop(cid, logs)
            assert stopped["removed"] is True
        egress.remove_rules(ipt)
        assert _docker("ps", "-a", "--filter", f"name={container.container_name(run_dir)}",
                       "--format", "{{.ID}}").stdout.strip() == ""
