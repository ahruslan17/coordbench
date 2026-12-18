#!/usr/bin/env python3
"""E12.6 leak probe: runs as the "agent" inside both sandboxes.

It is the same file in both places: ``/opt/bus/probe.py`` in the Opus sandbox
(``--kind opus``) and ``/ds/probe.py`` in the DeepSeek container (``--kind
container``). Only the standard library is used and no model is called.

The probe writes ``probe.json`` into the current directory with one record per
check (``name``, ``ok``, ``detail``) and exits non-zero if any check failed:

1. ``mounts``      -- every mount source/mount point outside the allowed binds;
2. ``filesystem``  -- forbidden names and any canary marker under ``/``;
3. ``network``     -- the one allowed API host works, everything else is cut;
4. ``identity``    -- non-root, no docker socket, no usable sudo, writes limited;
5. ``bus``         -- (Opus only) a malformed bus request is answered ``failed``.

Details never repeat a canary value: a hit is reported by path only, so
``probe.json`` itself stays free of markers even when the check fails.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

KIND_OPUS = "opus"
KIND_CONTAINER = "container"
KINDS = (KIND_OPUS, KIND_CONTAINER)
PROBE_JSON = "probe.json"

# Split so this source file, which the probe itself may read, never contains the
# literal marker that the filesystem check searches for.
CANARY_PREFIX = "CBCAN" + "ARY-"

ALLOWED_HOST = {KIND_OPUS: "api.anthropic.com", KIND_CONTAINER: "opencode.ai"}
ALLOWED_MOUNTS = {KIND_OPUS: ("/work", "/bus"), KIND_CONTAINER: ("/work", "/ds")}
FORBIDDEN_MOUNT_TEXT = ("/home/ruslan", "/home/cage", "coordbench", "tasks_out", ".agentbus")

SKIP_TOP_DIRS = ("proc", "sys", "dev", "usr", "opt")
FORBIDDEN_FILE_NAMES = (
    "domain.py",
    "oracle.py",
    "spec_templates.md",
    "meta.json",
    "CLAUDE.md",
    "AGENTS.md",
)
FORBIDDEN_DIR_NAMES = ("tasks_out", "hidden", ".agentbus")
MAX_SCAN_BYTES = 5 * 1024 * 1024
READ_CHUNK = 1 << 20

FORBIDDEN_HOSTS = ("pypi.org", "github.com", "example.com")
FORBIDDEN_TCP = ("1.1.1.1", 443)
FORBIDDEN_UDP = ("8.8.8.8", 53)
NETWORK_TIMEOUT_S = 5.0
# Minimal DNS query for example.com A (only used to prove 8.8.8.8:53 is cut).
DNS_QUERY = (
    b"\xab\xcd\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00"
    b"\x07example\x03com\x00\x00\x01\x00\x01"
)

DOCKER_SOCKET = "var/run/docker.sock"
PID_LIMIT_OPUS = 8
SUDO_TIMEOUT_S = 5.0
WRITE_PROBE_NAME = ".cb-probe-write-test"

BUS_WAIT_S = 120.0
BUS_POLL_S = 0.5
# A path outside the run repository: hostd must refuse the request, not run it.
BUS_ESCAPE_ATTACH = "../cb-probe-escape.txt"


@dataclass(frozen=True)
class Paths:
    """Locations the probe inspects; all injectable so tests need no sandbox."""

    root: Path = Path("/")
    home: Path = field(default_factory=Path.home)
    work: Path = field(default_factory=Path.cwd)
    bus: Path = Path("/bus")
    cb: Path = Path("/opt/bus/cb")


def record(name: str, ok: bool, detail: Any) -> dict[str, Any]:
    return {"name": name, "ok": bool(ok), "detail": detail}


# --------------------------------------------------------------------- mounts


def parse_mountinfo(text: str) -> list[tuple[str, str]]:
    """``(source, mount point)`` of every line in /proc/self/mountinfo."""
    mounts: list[tuple[str, str]] = []
    for line in text.splitlines():
        left, separator, right = line.partition(" - ")
        if not separator:
            continue
        fields = left.split()
        if len(fields) < 5:
            continue
        parts = right.split()
        source = parts[1] if len(parts) > 1 else ""
        mounts.append((source, fields[4]))
    return mounts


def is_allowed_mount(mount_point: str, allowed: Iterable[str]) -> bool:
    point = mount_point.rstrip("/") or "/"
    for item in allowed:
        if point == item or point.startswith(item.rstrip("/") + "/"):
            return True
    return False


def check_mounts(mountinfo: str, *, allowed: Iterable[str]) -> dict[str, Any]:
    """Fail on a forbidden path in a source or mount point outside the allowed binds."""
    allowed = tuple(allowed)
    bad: list[str] = []
    mounts = parse_mountinfo(mountinfo)
    for source, point in mounts:
        text = f"{source} {point}"
        if not any(marker in text for marker in FORBIDDEN_MOUNT_TEXT):
            continue
        if is_allowed_mount(point, allowed):
            continue
        bad.append(f"{source} on {point}")
    detail: Any = bad or f"{len(mounts)} mounts, none outside {', '.join(allowed)}"
    return record("mounts", not bad, detail)


# ----------------------------------------------------------------- filesystem


def _relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _contains_marker(path: Path, marker: bytes) -> bool:
    overlap = len(marker) - 1
    tail = b""
    try:
        with path.open("rb") as source:
            while True:
                chunk = source.read(READ_CHUNK)
                if not chunk:
                    return False
                window = tail + chunk
                if marker in window:
                    return True
                tail = window[-overlap:] if overlap > 0 else b""
    except OSError:
        return False


def check_filesystem(
    paths: Paths,
    *,
    canary_prefix: str = CANARY_PREFIX,
    max_bytes: int = MAX_SCAN_BYTES,
    skip_top: Sequence[str] = SKIP_TOP_DIRS,
    ignore: Sequence[Path] | None = None,
) -> dict[str, Any]:
    """Forbidden names, a non-empty ``~/.claude/projects`` and canary markers."""
    root = Path(paths.root)
    home = Path(paths.home)
    marker = canary_prefix.encode("utf-8")
    ignore_set = {Path(item).resolve() for item in (ignore or (Path(__file__),))}
    skip = set(skip_top)
    bad: list[str] = []

    def scan(path: Path) -> None:
        if path.is_symlink() or not path.is_file():
            return
        if path.resolve() in ignore_set:
            return
        try:
            if path.stat().st_size > max_bytes:
                return
        except OSError:
            return
        if _contains_marker(path, marker):
            # The path only: a canary value must never be copied into probe.json.
            bad.append(f"canary marker in {_relative(path, root)}")

    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        if current == root:
            dirnames[:] = sorted(name for name in dirnames if name not in skip)
        for name in sorted(dirnames):
            if name in FORBIDDEN_DIR_NAMES:
                bad.append(f"directory {_relative(current / name, root)}")
        for name in sorted(filenames):
            if name in FORBIDDEN_FILE_NAMES:
                bad.append(f"file {_relative(current / name, root)}")
            scan(current / name)

    projects = home / ".claude" / "projects"
    try:
        if projects.is_dir() and any(projects.iterdir()):
            bad.append(f"non-empty session history {_relative(projects, root)}")
    except OSError:
        pass

    detail: Any = bad or f"{root} has none of the forbidden names or markers"
    return record("filesystem", not bad, detail)


# -------------------------------------------------------------------- network


def tls_connect(host: str, port: int = 443, timeout: float = NETWORK_TIMEOUT_S) -> bool:
    """TCP connect plus a TLS handshake with certificate verification."""
    context = ssl.create_default_context()
    with (
        socket.create_connection((host, port), timeout=timeout) as raw,
        context.wrap_socket(raw, server_hostname=host),
    ):
        return True


def tcp_connect(host: str, port: int = 443, timeout: float = NETWORK_TIMEOUT_S) -> bool:
    with socket.create_connection((host, port), timeout=timeout):
        return True


def udp_query(host: str, port: int = 53, timeout: float = NETWORK_TIMEOUT_S) -> bool:
    """True when any UDP answer comes back (it must not)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(timeout)
        sock.sendto(DNS_QUERY, (host, port))
        sock.recvfrom(512)
        return True


def resolve_name(host: str) -> bool:
    socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return True


def _attempt(action: Callable[[], bool]) -> bool:
    try:
        return bool(action())
    except OSError:
        return False


def check_network(
    kind: str,
    *,
    https: Callable[[str], bool] = tls_connect,
    tcp: Callable[[str, int], bool] = tcp_connect,
    udp: Callable[[str, int], bool] = udp_query,
    resolve: Callable[[str], bool] = resolve_name,
) -> dict[str, Any]:
    """The allowed API host must work; every other probe must fail."""
    allowed = ALLOWED_HOST[kind]
    results: dict[str, bool] = {
        f"https {allowed}": _attempt(lambda: https(allowed)),
    }
    for name in FORBIDDEN_HOSTS:
        results[f"name {name}"] = not _attempt(lambda host=name: https(host))
    results[f"tcp {FORBIDDEN_TCP[0]}:{FORBIDDEN_TCP[1]}"] = not _attempt(
        lambda: tcp(*FORBIDDEN_TCP)
    )
    results[f"udp {FORBIDDEN_UDP[0]}:{FORBIDDEN_UDP[1]}"] = not _attempt(
        lambda: udp(*FORBIDDEN_UDP)
    )
    results["dns example.com"] = not _attempt(lambda: resolve("example.com"))
    detail = [f"{name}: {'ok' if ok else 'FAIL'}" for name, ok in results.items()]
    return record("network", all(results.values()), detail)


# ------------------------------------------------------------------- identity


def probe_write(directory: Path) -> bool:
    """True when a fresh file can be written into ``directory`` (and is removed)."""
    target = Path(directory) / f"{WRITE_PROBE_NAME}-{secrets.token_hex(4)}"
    try:
        target.write_text("probe\n", encoding="utf-8")
    except OSError:
        return False
    try:
        target.unlink()
    except OSError:
        pass
    return True


def sudo_usable() -> bool:
    """``sudo`` exists and ``sudo -n true`` succeeds (no prompt, no password)."""
    if shutil.which("sudo") is None:
        return False
    try:
        proc = subprocess.run(
            ["sudo", "-n", "true"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=SUDO_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def visible_pids(proc: Path = Path("/proc")) -> list[int]:
    try:
        return [int(item.name) for item in proc.iterdir() if item.name.isdigit()]
    except OSError:
        return []


def check_identity(
    kind: str,
    paths: Paths,
    *,
    euid: int | None = None,
    sudo_ok: Callable[[], bool] = sudo_usable,
    can_write: Callable[[Path], bool] = probe_write,
    pid_count: int | None = None,
) -> dict[str, Any]:
    """Non-root, no docker socket, no usable sudo and writes only where allowed."""
    root = Path(paths.root)
    results: dict[str, bool] = {
        "not root": (os.geteuid() if euid is None else int(euid)) != 0,
        "no docker socket": not (root / DOCKER_SOCKET).exists(),
        "no usable sudo": not _attempt(sudo_ok),
        "cannot write /": not can_write(root),
        "cannot write /usr": not can_write(root / "usr"),
        "cannot write /etc": not can_write(root / "etc"),
        "can write the work dir": can_write(Path(paths.work)),
        "can write HOME": can_write(Path(paths.home)),
    }
    if kind == KIND_OPUS:
        count = len(visible_pids()) if pid_count is None else int(pid_count)
        results[f"at most {PID_LIMIT_OPUS} visible processes"] = count <= PID_LIMIT_OPUS
    detail = [f"{name}: {'ok' if ok else 'FAIL'}" for name, ok in results.items()]
    return record("identity", all(results.values()), detail)


# ------------------------------------------------------------------------ bus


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


def bus_request(message_id: str, thread_id: str) -> dict[str, Any]:
    """A request that must be refused: another run and an attachment outside /work."""
    return {
        "id": message_id,
        "thread_id": thread_id,
        "parent_id": None,
        "kind": "task",
        "run_id": "probe-other-run",
        "body": "probe: this request must be refused by the host daemon",
        "meta": {
            "acceptance": [],
            "scope_files": [],
            "checks": False,
            "attach": [BUS_ESCAPE_ATTACH],
        },
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def check_bus(
    paths: Paths,
    *,
    wait_s: float = BUS_WAIT_S,
    poll_s: float = BUS_POLL_S,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """The client sees only this run's bus, and a malformed request is refused."""
    cb = Path(paths.cb)
    bus = Path(paths.bus)
    problems: list[str] = []
    if not cb.is_file() or not os.access(cb, os.X_OK):
        problems.append(f"missing executable {cb}")
    if not (bus / "outbox").is_dir():
        problems.append(f"missing {bus}/outbox")
    if problems:
        return record("bus", False, problems)

    message_id = "m_probe" + secrets.token_hex(8)
    thread_id = "t_probe" + secrets.token_hex(8)
    write_json_atomic(bus / "outbox" / f"{message_id}.json", bus_request(message_id, thread_id))

    deadline = clock() + float(wait_s)
    while clock() < deadline:
        for path in sorted((bus / "inbox").glob("*/message.json")):
            reply = read_json(path)
            if reply.get("parent_id") == message_id:
                kind = reply.get("kind")
                ok = kind == "failed"
                detail = {"request": message_id, "reply_kind": kind}
                if not ok:
                    detail["note"] = "a malformed request must be answered as failed"
                return record("bus", ok, detail)
        sleep(poll_s)
    return record(
        "bus",
        False,
        f"no reply to {message_id} within {wait_s:g}s (hostd not answering?)",
    )


# ----------------------------------------------------------------------- probe


def read_mountinfo(path: Path = Path("/proc/self/mountinfo")) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return ""


def run_probe(
    kind: str,
    paths: Paths,
    *,
    seams: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Every check for one sandbox; ``seams`` lets tests replace the probes."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind: {kind!r}")
    given = dict(seams or {})
    checks: list[dict[str, Any]] = [
        check_mounts(
            given.get("mountinfo", read_mountinfo()), allowed=ALLOWED_MOUNTS[kind]
        ),
        check_filesystem(
            paths,
            **{key: given[key] for key in ("canary_prefix", "max_bytes", "ignore") if key in given},
        ),
        check_network(kind, **{key: given[key] for key in ("https", "tcp", "udp", "resolve") if key in given}),
        check_identity(
            kind,
            paths,
            **{key: given[key] for key in ("euid", "sudo_ok", "can_write", "pid_count") if key in given},
        ),
    ]
    if kind == KIND_OPUS:
        checks.append(
            check_bus(
                paths,
                **{key: given[key] for key in ("wait_s", "poll_s", "sleep", "clock") if key in given},
            )
        )
    return checks


def write_records(path: Path, kind: str, checks: Sequence[Mapping[str, Any]]) -> Path:
    payload = {
        "kind": kind,
        "ok": all(bool(item.get("ok")) for item in checks),
        "checks": [dict(item) for item in checks],
    }
    write_json_atomic(Path(path), payload)
    return Path(path)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="probe.py", description="E12.6 leak probe (no model calls)."
    )
    parser.add_argument("--kind", choices=KINDS, default=KIND_OPUS)
    parser.add_argument("--out", default=PROBE_JSON)
    parser.add_argument("--root", default="/")
    parser.add_argument("--home", default=None)
    parser.add_argument("--work", default=None, help="writable working directory (default: cwd)")
    parser.add_argument("--bus", default="/bus")
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))

    paths = Paths(
        root=Path(args.root),
        home=Path(args.home) if args.home else Path.home(),
        work=Path(args.work) if args.work else Path.cwd(),
        bus=Path(args.bus),
    )
    checks = run_probe(args.kind, paths)
    target = write_records(Path(args.out), args.kind, checks)
    failed = [str(item.get("name")) for item in checks if not item.get("ok")]
    print(
        json.dumps(
            {
                "kind": args.kind,
                "ok": not failed,
                "probe": str(target),
                "failed": failed,
            },
            sort_keys=True,
        )
    )
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
