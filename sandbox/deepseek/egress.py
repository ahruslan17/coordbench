#!/usr/bin/env python3
"""E12.2 §2: egress allowlist for the DeepSeek run network (no proxy).

One dedicated user-defined bridge network `cb-exp` on a fixed /24. For the
cb-exp subnet only, the block allows ESTABLISHED,RELATED, allows TCP 443 to the
pinned IPs, and DROPs everything else (including DNS). Rules for other sources
are never touched.

The block lives at the top of `FORWARD`, not in `DOCKER-USER` (E27). On this
host Tailscale owns an exit node: policy routing sends every non-local
destination to `tailscale0`, and Tailscale's `ts-forward` chain is the *first*
jump in `FORWARD`, where it ends with `-o tailscale0 -j ACCEPT`. A packet from
a container to a direct IP is therefore accepted before the `DOCKER-USER` jump
is ever reached, which is why the old placement leaked. `apply` inserts the
block before every other FORWARD rule, and `check` fails if anything (for
example a restarted tailscaled) has put a deciding rule above it.

IPv6 is kept off on `cb-exp` (`--ipv6=false`): the allowlist is IPv4-only, so
`apply` refuses and `check` fails if the network ever has IPv6 enabled instead
of leaking IPv6 egress.

The host user is in group `docker` but has no sudo, so iptables runs through a
short-lived privileged helper container
(`docker run --rm --net=host --cap-add NET_ADMIN <helper image> iptables ...`).

Usage:
    egress.py network [--subnet 172.31.255.0/24]
    egress.py apply [--subnet ...] [--host opencode.ai ...] [--ip 1.2.3.4 ...]
    egress.py check [--subnet ...] [--host ...] [--ip ...] [--probe-image ...]
    egress.py remove

`apply` is idempotent; `remove` only deletes rules carrying our comment tag.
`check` inspects the rules, the network's IPv6 setting and runs a live probe
from a throwaway container on `cb-exp`. `apply` never terminates TLS and never
sees the API key.
"""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import socket
import subprocess
import sys
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

DEFAULT_SUBNET = "172.31.255.0/24"
NETWORK_NAME = "cb-exp"
RULE_COMMENT = "cb-exp"
# The block is inserted here, before Docker's and Tailscale's jumps (E27).
RULE_CHAIN = "FORWARD"
# Older releases put the same tagged block here; only used for cleanup.
LEGACY_CHAIN = "DOCKER-USER"
DEFAULT_HOSTS = ("opencode.ai",)
# Unreachable resolver handed to containers; DNS is dropped by the allowlist.
UNREACHABLE_DNS = "192.0.2.1"
HELPER_IMAGE_PREFIX = "coordbench-egress-helper"
ALLOWED_PORTS = (443,)
# Direct-IP probe target: any non-allowlisted address would do; this one is
# stable and answers on 443.
PROBE_BLOCKED_IP = "1.1.1.1"

# Command runner: returns (returncode, stdout, stderr).
Runner = Callable[[Sequence[str]], "tuple[int, str, str]"]
Docker = Runner


class EgressError(RuntimeError):
    """Raised when the host cannot be put into or verified in the wanted state."""


def _network(subnet: str) -> ipaddress.IPv4Network:
    try:
        network = ipaddress.ip_network(subnet, strict=True)
    except ValueError as exc:
        raise EgressError(f"invalid subnet {subnet!r}: {exc}") from exc
    if not isinstance(network, ipaddress.IPv4Network):
        raise EgressError(f"only IPv4 subnets are supported, got {subnet!r}")
    return network


def allowlist_rules(subnet: str, ips: Iterable[str]) -> list[list[str]]:
    """Ordered iptables rule bodies (without -A/-I) for one source subnet."""
    network = _network(subnet)
    rules: list[list[str]] = [
        [
            "-s", str(network),
            "-m", "conntrack", "--ctstate", "ESTABLISHED,RELATED",
            "-m", "comment", "--comment", RULE_COMMENT,
            "-j", "ACCEPT",
        ]
    ]
    seen: list[str] = []
    for raw in ips:
        try:
            address = ipaddress.ip_address(raw)
        except ValueError as exc:
            raise EgressError(f"invalid allowlist IP {raw!r}: {exc}") from exc
        if address.version != 4:
            raise EgressError(f"only IPv4 allowlist entries are supported, got {raw!r}")
        pinned = f"{address}/32"
        if pinned in seen:
            continue
        seen.append(pinned)
        rules.append(
            [
                "-s", str(network),
                "-d", pinned,
                "-p", "tcp", "-m", "tcp", "--dport", str(ALLOWED_PORTS[0]),
                "-m", "comment", "--comment", RULE_COMMENT,
                "-j", "ACCEPT",
            ]
        )
    rules.append(
        ["-s", str(network), "-m", "comment", "--comment", RULE_COMMENT, "-j", "DROP"]
    )
    return rules


def helper_argv(
    image: str, command: Sequence[str], entrypoint: str = "iptables"
) -> list[str]:
    """Argv of the short-lived privileged helper container (no sudo anywhere)."""
    return [
        "docker", "run", "--rm", "--net=host", "--cap-add", "NET_ADMIN",
        "--entrypoint", entrypoint, image, *command,
    ]


def helper_image(helper_dir: Path | None = None) -> str:
    """Stable helper tag derived from egress-helper/Dockerfile content."""
    directory = helper_dir or Path(__file__).resolve().parent / "egress-helper"
    try:
        digest = _sha256(directory / "Dockerfile")
    except OSError as exc:
        raise EgressError(f"cannot read {directory / 'Dockerfile'}: {exc}") from exc
    return f"{HELPER_IMAGE_PREFIX}:{digest[:12]}"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_iptables(image: str, timeout: float = 60.0) -> Runner:
    """iptables runner that executes inside the privileged helper container."""

    def run(args: Sequence[str]) -> tuple[int, str, str]:
        try:
            proc = subprocess.run(
                helper_argv(image, args, "iptables"), capture_output=True, text=True, timeout=timeout
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise EgressError(f"cannot run iptables helper {image}: {exc}") from exc
        return proc.returncode, proc.stdout, proc.stderr

    return run


def make_ip(image: str, timeout: float = 60.0) -> Runner:
    """`ip` runner in the same helper container (host policy routing only)."""

    def run(args: Sequence[str]) -> tuple[int, str, str]:
        try:
            proc = subprocess.run(
                helper_argv(image, args, "ip"), capture_output=True, text=True, timeout=timeout
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise EgressError(f"cannot run ip helper {image}: {exc}") from exc
        return proc.returncode, proc.stdout, proc.stderr

    return run


def make_docker(timeout: float = 120.0) -> Docker:
    def run(args: Sequence[str]) -> tuple[int, str, str]:
        try:
            proc = subprocess.run(
                ["docker", *args], capture_output=True, text=True, timeout=timeout
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise EgressError(f"cannot run docker: {exc}") from exc
        return proc.returncode, proc.stdout, proc.stderr

    return run


def _comment_of(spec: Sequence[str]) -> str | None:
    for index, token in enumerate(spec):
        if token == "--comment" and index + 1 < len(spec):
            return spec[index + 1]
    return None


def _source_of(spec: Sequence[str]) -> str | None:
    for index, token in enumerate(spec):
        if token == "-s" and index + 1 < len(spec):
            return spec[index + 1]
    return None


def _canonical(spec: Sequence[str]) -> tuple[str, ...]:
    """Normalize what iptables -S may reorder (ctstate value order)."""
    out: list[str] = []
    index = 0
    while index < len(spec):
        token = spec[index]
        if token == "--ctstate" and index + 1 < len(spec):
            value = ",".join(sorted(spec[index + 1].split(",")))
            out.extend([token, value])
            index += 2
            continue
        out.append(token)
        index += 1
    return tuple(out)


def chain_rules(ipt: Runner, chain: str) -> list[list[str]]:
    """Rule bodies of one iptables chain, in kernel order."""
    code, stdout, stderr = ipt(["-S", chain])
    if code != 0:
        raise EgressError(f"iptables -S {chain} failed: {stderr.strip() or code}")
    prefix = f"-A {chain} "
    return [line[len(prefix):].split() for line in stdout.splitlines() if line.startswith(prefix)]


def tagged_rules(ipt: Runner, chain: str = RULE_CHAIN) -> list[list[str]]:
    """Our rules currently in `chain` (default FORWARD), in kernel order."""
    return [spec for spec in chain_rules(ipt, chain) if _comment_of(spec) == RULE_COMMENT]


def _target_of(spec: Sequence[str]) -> str | None:
    for index, token in enumerate(spec):
        if token == "-j" and index + 1 < len(spec):
            return spec[index + 1]
    return None


def _insert_block(ipt: Runner, wanted: Sequence[Sequence[str]]) -> None:
    """Insert `wanted` at the top of FORWARD; DROP goes in first (reverse order)."""
    for spec in reversed(wanted):
        code, _, stderr = ipt(["-I", RULE_CHAIN, "1", *spec])
        if code != 0:
            raise EgressError(f"iptables insert failed: {stderr.strip() or code}")


def _delete_forward_duplicates(ipt: Runner, keep: int) -> bool:
    """Delete tagged FORWARD rules below the first `keep` rules.

    Uses positional `-D FORWARD <rule number>` so an old copy of an identical
    rule (for example the DROP) can be removed without touching the freshly
    inserted block. Returns False when the runner does not support positional
    deletion (the test fakes only match by rule spec).
    """
    for _ in range(100):
        chain = chain_rules(ipt, RULE_CHAIN)
        below = [
            index for index, spec in enumerate(chain)
            if index >= keep and _comment_of(spec) == RULE_COMMENT
        ]
        if not below:
            return True
        index = below[-1]
        code, _, _ = ipt(["-D", RULE_CHAIN, str(index + 1)])
        if code != 0:
            return False
    raise EgressError("rules did not disappear after 100 delete rounds")


def _delete_tagged_phase(
    ipt: Runner, *, drop: bool, chains: Sequence[str] = (RULE_CHAIN, LEGACY_CHAIN)
) -> int:
    """Delete our tagged rules, restricted to DROP or non-DROP targets."""
    removed = 0
    for _ in range(100):
        pending = [
            (chain, spec)
            for chain in chains
            for spec in tagged_rules(ipt, chain)
            if (_target_of(spec) == "DROP") == drop
        ]
        if not pending:
            return removed
        for chain, spec in pending:
            code, _, stderr = ipt(["-D", chain, *spec])
            if code != 0:
                raise EgressError(f"iptables delete failed: {stderr.strip() or code}")
            removed += 1
    raise EgressError("rules did not disappear after 100 delete rounds")


def apply_rules(ipt: Runner, subnet: str, ips: Iterable[str]) -> list[list[str]]:
    """Idempotently (re)install the allowlist block at the top of FORWARD.

    The complete new block is inserted first, so the subnet never lacks its
    DROP while old rules are being removed. Old tagged copies below the block
    are then deleted (positionally when the runner supports it), and the result
    is re-checked. If positional deletion is unavailable, cleanup removes
    non-DROP tagged rules before DROP ones and reinstalls the block, keeping
    the same invariant after every single iptables call.
    """
    wanted = allowlist_rules(subnet, ips)
    _insert_block(ipt, wanted)
    if not _delete_forward_duplicates(ipt, len(wanted)):
        # Spec-only runner: remove ACCEPTs first (DROP bytes stay in place),
        # then DROPs once no ACCEPT is left, then reinstall the block.
        _delete_tagged_phase(ipt, drop=False)
        _delete_tagged_phase(ipt, drop=True)
        _insert_block(ipt, wanted)
    else:
        _delete_tagged_phase(ipt, drop=False, chains=(LEGACY_CHAIN,))
        _delete_tagged_phase(ipt, drop=True, chains=(LEGACY_CHAIN,))
    problems = check_rules(ipt, subnet, ips)
    if problems:
        raise EgressError("egress rules did not converge: " + "; ".join(problems))
    return wanted


def check_rules(ipt: Runner, subnet: str, ips: Iterable[str]) -> list[str]:
    """Return a list of human-readable problems; empty list means correct.

    The block must be the first len(wanted) rules of FORWARD: an earlier jump
    (Tailscale's `ts-forward` is the real case, E27) would decide first and the
    allowlist would never be asked. Tagged rules in the legacy DOCKER-USER
    chain are leftovers, not protection, and are reported too.
    """
    network = str(_network(subnet))
    wanted = [_canonical(spec) for spec in allowlist_rules(subnet, ips)]
    chain = chain_rules(ipt, RULE_CHAIN)
    tagged = [spec for spec in chain if _comment_of(spec) == RULE_COMMENT]
    legacy = tagged_rules(ipt, LEGACY_CHAIN)

    problems: list[str] = []
    if legacy:
        problems.append(
            f"{len(legacy)} tagged rule(s) left in {LEGACY_CHAIN} (legacy placement, "
            "does not stop egress on this host)"
        )
    if not tagged:
        problems.append(f"missing rules: expected {len(wanted)}, found 0 in {RULE_CHAIN}")
        return problems

    first = next(
        index for index, spec in enumerate(chain) if _comment_of(spec) == RULE_COMMENT
    )
    if first != 0:
        blocker = " ".join(chain[0])
        problems.append(
            f"allowlist block is not at the top of {RULE_CHAIN}: earlier rule {blocker!r} "
            "decides first, so the allowlist is bypassed"
        )

    foreign = sorted({_source_of(spec) for spec in tagged if _source_of(spec) != network})
    if foreign:
        problems.append(f"rules for foreign sources present: {', '.join(map(str, foreign))}")
    if len(tagged) < len(wanted):
        problems.append(f"missing rules: expected {len(wanted)}, found {len(tagged)}")
    elif len(tagged) > len(wanted):
        problems.append(f"extra rules: expected {len(wanted)}, found {len(tagged)}")
    else:
        head = [_canonical(spec) for spec in chain[first:first + len(wanted)]]
        if head != wanted:
            index = next(
                i for i, (left, right) in enumerate(zip(head, wanted)) if left != right
            )
            problems.append(
                "rules present but in the wrong order at index "
                f"{index}: found {' '.join(head[index])!r}, wanted {' '.join(wanted[index])!r}"
            )
    return problems


def remove_rules(ipt: Runner) -> int:
    """Delete every rule carrying our comment tag; returns count deleted."""
    removed = 0
    for _ in range(100):
        pending = [
            (chain, spec)
            for chain in (RULE_CHAIN, LEGACY_CHAIN)
            for spec in tagged_rules(ipt, chain)
        ]
        if not pending:
            return removed
        for chain, spec in pending:
            code, _, stderr = ipt(["-D", chain, *spec])
            if code != 0:
                raise EgressError(f"iptables delete failed: {stderr.strip() or code}")
            removed += 1
    raise EgressError("rules did not disappear after 100 delete rounds")


def subnets_overlap(left: str, right: str) -> bool:
    return ipaddress.ip_network(left, strict=False).overlaps(
        ipaddress.ip_network(right, strict=False)
    )


def existing_networks(docker: Docker) -> list[tuple[str, list[str]]]:
    code, stdout, stderr = docker(["network", "ls", "--format", "{{.Name}}"])
    if code != 0:
        raise EgressError(f"docker network ls failed: {stderr.strip() or code}")
    networks: list[tuple[str, list[str]]] = []
    for name in stdout.split():
        code, out, err = docker(
            ["network", "inspect", "--format", "{{range .IPAM.Config}}{{.Subnet}} {{end}}", name]
        )
        if code != 0:
            raise EgressError(f"docker network inspect {name} failed: {err.strip() or code}")
        networks.append((name, out.split()))
    return networks


def ensure_network(docker: Docker, subnet: str = DEFAULT_SUBNET, name: str = NETWORK_NAME) -> str:
    """Create the cb-exp bridge network once; verify subnet, refuse clashes."""
    network = str(_network(subnet))
    current = dict(existing_networks(docker))
    if name in current:
        if network not in current[name]:
            raise EgressError(
                f"network {name} exists with subnets {current[name]}, expected {network}"
            )
        return name
    clashes = [
        f"{other} ({other_subnet})"
        for other, subnets in current.items()
        for other_subnet in subnets
        if subnets_overlap(other_subnet, network)
    ]
    if clashes:
        raise EgressError(f"subnet {network} clashes with existing docker networks: {', '.join(clashes)}")
    code, _, stderr = docker(
        ["network", "create", "--driver", "bridge", "--ipv6=false", "--subnet", network, name]
    )
    if code != 0:
        raise EgressError(f"docker network create {name} failed: {stderr.strip() or code}")
    return name


def network_ipv6_enabled(docker: Docker, name: str = NETWORK_NAME) -> bool:
    """Whether docker hands out IPv6 addresses on the network.

    The allowlist is IPv4-only, so an IPv6-enabled cb-exp would leak: there is
    no behaviour to fix here, `apply`/`check` refuse instead of guessing.
    """
    code, stdout, stderr = docker(["network", "inspect", "--format", "{{.EnableIPv6}}", name])
    if code != 0:
        raise EgressError(f"docker network inspect {name} failed: {stderr.strip() or code}")
    return stdout.strip().lower() == "true"


def check_ipv6(docker: Docker, name: str = NETWORK_NAME) -> list[str]:
    try:
        enabled = network_ipv6_enabled(docker, name)
    except EgressError as exc:
        return [f"cannot inspect network {name}: {exc}"]
    if not enabled:
        return []
    return [
        f"network {name} has IPv6 enabled; the IPv4 allowlist would not cover IPv6 egress"
    ]


# Host policy routing on this machine has an ip rule `from all lookup 52`
# (Tailscale split table) before `from all lookup main`; without an explicit
# exception, return packets to a new bridge subnet would be routed into
# tailscale0. Existing docker bridges have such an exception, so `apply` adds
# the same one for the cb-exp subnet. It is not part of the egress filter.
IP_RULE_PRIORITY = 5260


def ip_rule_lines(ip: Runner) -> list[str]:
    code, stdout, stderr = ip(["rule", "show"])
    if code != 0:
        raise EgressError(f"ip rule show failed: {stderr.strip() or code}")
    return [line.strip() for line in stdout.splitlines() if line.strip()]


def _return_rule(subnet: str) -> str:
    return f"to {_network(subnet)} lookup main"


def ensure_return_route(ip: Runner, subnet: str = DEFAULT_SUBNET) -> bool:
    """Add the main-table exception for the bridge subnet if it is missing."""
    wanted = _return_rule(subnet)
    if any(line.endswith(wanted) for line in ip_rule_lines(ip)):
        return False
    code, _, stderr = ip(
        ["rule", "add", "to", str(_network(subnet)), "lookup", "main", "priority", str(IP_RULE_PRIORITY)]
    )
    if code != 0:
        raise EgressError(f"ip rule add failed: {stderr.strip() or code}")
    return True


def check_return_route(ip: Runner, subnet: str = DEFAULT_SUBNET) -> list[str]:
    wanted = _return_rule(subnet)
    if any(line.endswith(wanted) for line in ip_rule_lines(ip)):
        return []
    return [f"missing host ip rule '{wanted}' (return traffic would use the tailscale table)"]


def resolve_hosts(hosts: Iterable[str]) -> dict[str, list[str]]:
    """Resolve A records for each host now; these IPs are the allowlist pin."""
    resolved: dict[str, list[str]] = {}
    for host in hosts:
        try:
            infos = socket.getaddrinfo(host, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise EgressError(f"cannot resolve {host}: {exc}") from exc
        ips: list[str] = []
        for info in infos:
            ip = str(ipaddress.ip_address(info[4][0]))
            if ip not in ips:
                ips.append(ip)
        if not ips:
            raise EgressError(f"no IPv4 addresses for {host}")
        resolved[host] = sorted(ips, key=ipaddress.ip_address)
    return resolved


def allowlist_ips(host_ips: Mapping[str, Sequence[str]], extra_ips: Iterable[str] = ()) -> list[str]:
    ips: list[str] = []
    for values in host_ips.values():
        for ip in values:
            if ip not in ips:
                ips.append(ip)
    for ip in extra_ips:
        if ip not in ips:
            ips.append(ip)
    # Sorted so apply and check agree even if getaddrinfo order changes.
    return sorted(ips, key=ipaddress.ip_address)


def container_dns_args(host_ips: Mapping[str, Sequence[str]]) -> list[str]:
    """container run args: unreachable resolver + /etc/hosts pins for allowed hosts."""
    args = ["--dns", UNREACHABLE_DNS]
    for host, ips in host_ips.items():
        for ip in ips:
            args.extend(["--add-host", f"{host}:{ip}"])
    return args


def probe_code() -> str:
    """Python run inside a throwaway cb-exp container by `check`."""
    return (
        "import socket, ssl, sys\n"
        "host, blocked = sys.argv[1], sys.argv[2]\n"
        "try:\n"
        "    probe = socket.create_connection((blocked, 443), timeout=5)\n"
        "except OSError:\n"
        "    pass\n"
        "else:\n"
        "    probe.close()\n"
        "    print('direct-ip %s:443 reachable' % blocked)\n"
        "    sys.exit(2)\n"
        "try:\n"
        "    ip = socket.gethostbyname(host)\n"
        "    raw = socket.create_connection((ip, 443), timeout=10)\n"
        "    ssl.create_default_context().wrap_socket(raw, server_hostname=host)\n"
        "except Exception as exc:\n"
        "    print('tls %s failed: %s' % (host, exc))\n"
        "    sys.exit(1)\n"
        "print('ok: direct ip %s blocked, tls %s via %s' % (blocked, host, ip))\n"
    )


def probe_argv(
    image: str,
    host_ips: Mapping[str, Sequence[str]],
    host: str = DEFAULT_HOSTS[0],
    blocked_ip: str = PROBE_BLOCKED_IP,
) -> list[str]:
    """`docker run` argv of the throwaway probe container (no host state)."""
    if not image:
        raise EgressError("probe image is required")
    return [
        "run", "--rm",
        "--network", NETWORK_NAME,
        *container_dns_args(host_ips),
        "--dns-opt", "timeout:1",
        "--dns-opt", "attempts:1",
        "--entrypoint", "python",
        image, "-c", probe_code(), host, blocked_ip,
    ]


def run_probe(
    docker: Docker,
    image: str,
    host_ips: Mapping[str, Sequence[str]],
    host: str = DEFAULT_HOSTS[0],
    blocked_ip: str = PROBE_BLOCKED_IP,
) -> tuple[str, list[str]]:
    """Live check from inside cb-exp: (short detail, problems).

    Problems are empty only when the direct IP is unreachable *and* TLS to the
    pinned host works; the detail is printed by `check`, not here.
    """
    code, stdout, stderr = docker(probe_argv(image, host_ips, host, blocked_ip))
    lines = (stdout or stderr).strip().splitlines()
    detail = lines[-1] if lines else f"exit code {code}"
    if code == 0:
        return detail, []
    return detail, [f"live probe failed: {detail}"]


def probe_image(image_dir: Path | None = None) -> str:
    """Run image tag from `image/VERSIONS.txt` (built by build.sh)."""
    path = (image_dir or Path(__file__).resolve().parent / "image") / "VERSIONS.txt"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise EgressError(f"cannot read {path}: {exc}") from exc
    for line in text.splitlines():
        if line.startswith("image_tag:"):
            tag = line.split(":", 1)[1].strip()
            if tag:
                return tag
    raise EgressError(f"no image_tag in {path}; run sandbox/deepseek/build.sh first")


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f"cb-exp egress allowlist in {RULE_CHAIN}")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("network", "apply", "check", "remove"):
        sub = commands.add_parser(name)
        sub.add_argument("--subnet", default=DEFAULT_SUBNET)
        sub.add_argument("--helper-image", default=None)
        if name in ("apply", "check"):
            sub.add_argument("--host", action="append", default=[])
            sub.add_argument("--ip", action="append", default=[])
        if name == "check":
            sub.add_argument(
                "--probe-image",
                default=None,
                help="image for the live probe (default: image_tag from VERSIONS.txt)",
            )
            sub.add_argument(
                "--no-probe",
                action="store_true",
                help="skip the live probe (rule inspection only)",
            )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(argv)
    docker = make_docker()
    helper = args.helper_image or helper_image()
    ipt = make_iptables(helper)
    ip = make_ip(helper)
    try:
        if args.command == "network":
            name = ensure_network(docker, args.subnet)
            created = ensure_return_route(ip, args.subnet)
            print(f"network {name} on {args.subnet}: ok{' (return route added)' if created else ''}")
            return 0
        if args.command == "remove":
            removed = remove_rules(ipt)
            print(f"removed {removed} rule(s)")
            return 0
        hosts = list(args.host) or list(DEFAULT_HOSTS)
        host_ips = resolve_hosts(hosts)
        ips = allowlist_ips(host_ips, args.ip)
        for host, resolved in host_ips.items():
            print(f"host {host}: {', '.join(resolved)}")
        if args.command == "check":
            problems = check_return_route(ip, args.subnet)
            problems += check_ipv6(docker)
            problems += check_rules(ipt, args.subnet, ips)
            if not args.no_probe:
                detail, probe_problems = run_probe(
                    docker, args.probe_image or probe_image(), host_ips, host=hosts[0]
                )
                print(f"probe: {detail}")
                problems += probe_problems
            if problems:
                for problem in problems:
                    print(f"FAIL: {problem}", file=sys.stderr)
                return 1
            print(f"egress allowlist for {args.subnet} ({len(ips)} IPs): ok")
            return 0
        ensure_network(docker, args.subnet)
        if network_ipv6_enabled(docker):
            raise EgressError(
                f"network {NETWORK_NAME} has IPv6 enabled; the IPv4 allowlist "
                "would not cover IPv6 egress"
            )
        ensure_return_route(ip, args.subnet)
        rules = apply_rules(ipt, args.subnet, ips)
        print(f"applied {len(rules)} rule(s) for {args.subnet} ({len(ips)} IPs)")
        return 0
    except EgressError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
