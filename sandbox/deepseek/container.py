#!/usr/bin/env python3
"""E12.2 §3: lifecycle of one DeepSeek/OpenCode container per run.

One container per run (`cb-ds-<run_id>`) on the `cb-exp` bridge network. The
container is locked down (read-only root, no capabilities, no new privileges,
host uid:gid, resource limits) and idle; all work happens through `docker exec`.
Exactly two host directories are visible inside:

    <run_dir>/ds    -> /ds    (rw, the DeepSeek working clones)
    <run_dir>/work  -> /work  (ro, the run's repository)

The OpenCode API key never enters the container image, the run directory, the
container config, a file in the container or argv. It is read from the host
config at exec time and passed to `docker exec` as the *name* of an environment
variable (`-e OPENCODE_GO_KEY`, value from the docker CLI environment).

The egress allowlist lives in `egress.py`; `start` resolves `opencode.ai` once,
applies the allowlist for exactly those pinned IPs, verifies it, and only then
creates the container. The applied list is written to `<run_dir>/container.json`
for the run manifest.

Usage: this is a library, imported by `sandbox/bus/hostd.py`; it has no CLI.
Python 3.11+ standard library only.
"""

from __future__ import annotations

import fcntl
import ipaddress
import json
import os
import re
import signal
import subprocess
import tarfile
import tempfile
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import egress

MODEL = "opencode-go/deepseek-v4.1-flash"
MODEL_ID = "deepseek-v4.1-flash"
PROVIDER = "opencode-go"
BASE_URL = "https://opencode.ai/inference/go/openai/v1"

CONTAINER_PREFIX = "cb-ds-"
CONTAINER_INFO = "container.json"
OPENCODE_BIN = "opencode"
KEY_ENV = "OPENCODE_GO_KEY"
CONFIG_PATH = "/home/agent/.config/opencode/opencode.json"
DATA_DIR = "/home/agent/.local/share/opencode"
TMP_DIR_CONFIG = "/home/agent/.config"

# Findings from E12.2a: with these OpenCode makes no external connection except
# the inference baseURL. Set on every exec (the container itself stays offline).
DISABLE_ENV = {
    "OPENCODE_DISABLE_MODELS_FETCH": "1",
    "OPENCODE_DISABLE_AUTOUPDATE": "1",
}

CMD_TIMEOUT_S = 1800.0
CPUS_DEFAULT = "2"
MEMORY_DEFAULT = "2g"
PIDS_DEFAULT = "512"
REDACTED = "<REDACTED>"

# Command runner: returns (returncode, stdout, stderr), same shape as egress.
Docker = egress.Docker


class ContainerError(RuntimeError):
    """Raised when the container cannot be started, queried or used."""


# --------------------------------------------------------------------- naming


def container_name(run_dir: Path) -> str:
    """`cb-ds-<run_id>`, where run_id is the run directory's name."""
    run_id = Path(run_dir).name
    if not run_id:
        raise ContainerError(f"cannot derive a run id from {run_dir!r}")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", run_id):
        raise ContainerError(f"run directory name {run_id!r} is not a docker-safe name")
    return f"{CONTAINER_PREFIX}{run_id}"


# ---------------------------------------------------------------- host config


def _strip_jsonc(text: str) -> str:
    """Remove // and /* */ comments outside strings, then trailing commas."""
    out: list[str] = []
    index = 0
    length = len(text)
    in_string = False
    while index < length:
        char = text[index]
        if in_string:
            out.append(char)
            if char == "\\" and index + 1 < length:
                out.append(text[index + 1])
                index += 2
                continue
            if char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            index += 1
            continue
        if text.startswith("//", index):
            newline = text.find("\n", index)
            index = length if newline == -1 else newline
            continue
        if text.startswith("/*", index):
            end = text.find("*/", index + 2)
            index = length if end == -1 else end + 2
            continue
        out.append(char)
        index += 1
    # Trailing commas before a closing brace/bracket are common in hand-edited
    # OpenCode configs; strip them outside strings (the scan above kept strings
    # intact, but a comma+brace may still appear inside a string value).
    stripped = "".join(out)
    return _drop_trailing_commas(stripped)


def _drop_trailing_commas(text: str) -> str:
    out: list[str] = []
    in_string = False
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if in_string:
            out.append(char)
            if char == "\\" and index + 1 < length:
                out.append(text[index + 1])
                index += 2
                continue
            if char == '"':
                in_string = False
            index += 1
            continue
        if char == '"':
            in_string = True
            out.append(char)
            index += 1
            continue
        if char == ",":
            probe = index + 1
            while probe < length and text[probe] in " \t\r\n":
                probe += 1
            if probe < length and text[probe] in "}]":
                index += 1
                continue
        out.append(char)
        index += 1
    return "".join(out)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        try:
            data = json.loads(_strip_jsonc(text))
        except json.JSONDecodeError:
            return {}
    return data if isinstance(data, dict) else {}


def _resolve_env_reference(value: object) -> str:
    if not isinstance(value, str):
        return ""
    match = re.fullmatch(r"\{env:([A-Za-z_][A-Za-z0-9_]*)\}", value.strip())
    if match:
        return os.environ.get(match.group(1), "")
    return value


def host_api_key(
    *,
    home: Path | None = None,
    config_path: Path | None = None,
    auth_path: Path | None = None,
) -> str:
    """Read the OpenCode Go key from the host config at call time.

    Precedence: ``OPENCODE_GO_KEY`` in the environment (tests, explicit
    override), then ``provider.opencode-go.options.apiKey`` in the OpenCode
    config (``{env:NAME}`` references are resolved), then the ``opencode-go``
    entry of OpenCode's ``auth.json``. The value is never logged; errors only
    name the locations that were checked.
    """
    override = os.environ.get(KEY_ENV)
    if override:
        return override

    home = Path(home) if home is not None else Path.home()
    configs = (
        [Path(config_path)]
        if config_path is not None
        else [
            home / ".config" / "opencode" / "opencode.jsonc",
            home / ".config" / "opencode" / "opencode.json",
        ]
    )
    for path in configs:
        data = _read_json(path)
        provider = (data.get("provider") or {}).get(PROVIDER) or {}
        options = provider.get("options") or {}
        key = _resolve_env_reference(options.get("apiKey"))
        if key:
            return key

    auth = Path(auth_path) if auth_path is not None else home / ".local" / "share" / "opencode" / "auth.json"
    data = _read_json(auth)
    entry = data.get(PROVIDER) or {}
    key = entry.get("key")
    if isinstance(key, str) and key:
        return key

    looked = ", ".join(str(path) for path in [*configs, auth])
    raise ContainerError(
        f"no OpenCode Go API key found (checked {looked}); "
        f"set {KEY_ENV} or configure provider {PROVIDER}"
    )


# Key slots (E30): the supervisor switches new executor turns between the first
# OpenCode Go key and a second subscription's key without restarting hostd.

KEY_SLOT_FILE = Path("control") / "key_slot"
KEY2_RELATIVE = Path(".config") / "coordbench" / "go_key_2"


def read_key_slot(runs_root: Path) -> int:
    """Read ``<runs-root>/control/key_slot`` (``1`` or ``2``; missing means 1)."""
    path = Path(runs_root) / KEY_SLOT_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return 1
    except (OSError, UnicodeDecodeError) as exc:
        raise ContainerError(f"cannot read key slot file {path}") from exc
    value = text.strip()
    if value == "1":
        return 1
    if value == "2":
        return 2
    raise ContainerError(f"invalid key slot in {path}: expected 1 or 2")


def _key2_path(home: Path | None, key2_path: Path | None) -> Path:
    if key2_path is not None:
        return Path(key2_path)
    base = Path(home) if home is not None else Path.home()
    return base / KEY2_RELATIVE


def slot_api_key(
    slot: int,
    *,
    home: Path | None = None,
    key2_path: Path | None = None,
    config_path: Path | None = None,
    auth_path: Path | None = None,
) -> str:
    """Key for slot 1 (today's resolution) or slot 2 (``go_key_2`` file).

    ``OPENCODE_GO_KEY`` keeps top precedence for both slots. Slot 2 never falls
    back to slot 1: a missing, empty or unreadable file is a ContainerError
    naming the path.
    """
    if slot not in (1, 2):
        raise ContainerError(f"invalid key slot: {slot!r}")
    override = os.environ.get(KEY_ENV)
    if override:
        return override
    if slot == 1:
        return host_api_key(home=home, config_path=config_path, auth_path=auth_path)

    path = _key2_path(home, key2_path)
    try:
        text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as exc:
        raise ContainerError(f"slot 2 key file not found: {path}") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise ContainerError(f"cannot read slot 2 key file: {path}") from exc
    if not text:
        raise ContainerError(f"slot 2 key file is empty: {path}")
    return text


def configured_api_keys(
    *,
    home: Path | None = None,
    key2_path: Path | None = None,
    config_path: Path | None = None,
    auth_path: Path | None = None,
) -> list[str]:
    """All keys configured for leak scanning (slot 1, slot 2, env override).

    A missing slot-2 file is not an error. When no key can be resolved at all,
    the slot-1 resolution error is raised as before.
    """
    keys: list[str] = []
    override = os.environ.get(KEY_ENV)
    slot1_error: ContainerError | None = None
    if override:
        keys.append(override)
    else:
        try:
            keys.append(host_api_key(home=home, config_path=config_path, auth_path=auth_path))
        except ContainerError as exc:
            slot1_error = exc

    path = _key2_path(home, key2_path)
    try:
        text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        text = ""
    except (OSError, UnicodeDecodeError) as exc:
        raise ContainerError(f"cannot read slot 2 key file: {path}") from exc
    if text and text not in keys:
        keys.append(text)

    if not keys and slot1_error is not None:
        raise slot1_error
    return keys


# ------------------------------------------------------------------- argv pure


def opencode_config() -> dict[str, Any]:
    """Minimal container config: one provider, key by env reference only."""
    return {
        "autoupdate": False,
        "enabled_providers": [PROVIDER],
        "model": MODEL,
        "provider": {
            PROVIDER: {
                "name": "OpenCode Go",
                "npm": "@ai-sdk/openai-compatible",
                "options": {
                    "baseURL": BASE_URL,
                    "apiKey": "{env:" + KEY_ENV + "}",
                    "headers": {"User-Agent": "opencode/2.3.0"},
                },
                "models": {MODEL_ID: {"name": MODEL_ID}},
            }
        },
    }


def start_argv(
    run_dir: Path,
    image: str,
    cpus: str | int,
    memory: str,
    pids: str | int,
    host_ips: Mapping[str, Sequence[str]],
) -> list[str]:
    """Full `docker run` argv for one run container (no host state touched)."""
    run_dir = Path(run_dir)
    if not image:
        raise ContainerError("image is required")
    for value, flag in ((cpus, "--cpus"), (memory, "--memory"), (pids, "--pids-limit")):
        if str(value).strip() in ("", "0"):
            raise ContainerError(f"{flag} must be positive")
    ds = (run_dir / "ds").resolve()
    work = (run_dir / "work").resolve()

    return [
        "docker", "run", "-d",
        "--name", container_name(run_dir),
        "--network", egress.NETWORK_NAME,
        "--user", f"{os.getuid()}:{os.getgid()}",
        "--read-only",
        "--tmpfs", "/tmp:rw,size=128m,mode=1777",
        "--tmpfs", "/home/agent:rw,size=256m,mode=1777",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--init",
        "--env", "HOME=/home/agent",
        "--env", f"XDG_CONFIG_HOME={TMP_DIR_CONFIG}",
        "--env", "XDG_DATA_HOME=/home/agent/.local/share",
        "--cpus", str(cpus),
        "--memory", str(memory),
        "--pids-limit", str(pids),
        *egress.container_dns_args(host_ips),
        "--dns-opt", "timeout:1",
        "--dns-opt", "attempts:1",
        "-v", f"{ds}:/ds:rw",
        "-v", f"{work}:/work:ro",
        image,
        "sleep", "infinity",
    ]


def _timeout_prefix(timeout_s: float) -> list[str]:
    """`timeout -s KILL <s>` wrapper executed *inside* the container."""
    try:
        value = float(timeout_s)
    except (TypeError, ValueError) as exc:
        raise ContainerError(f"invalid timeout {timeout_s!r}") from exc
    if value <= 0:
        raise ContainerError(f"timeout must be positive, got {timeout_s!r}")
    duration = f"{value:g}s"
    return ["timeout", "-s", "KILL", duration]


def exec_argv(
    cid: str,
    cwd: str,
    prompt: str,
    session_id: str | None = None,
    *,
    opencode_bin: str = OPENCODE_BIN,
    timeout_s: float = CMD_TIMEOUT_S,
) -> list[str]:
    """`docker exec` argv for one `opencode run`; carries the key *name* only."""
    if not cid:
        raise ContainerError("container id is required")
    if not cwd.startswith("/"):
        raise ContainerError(f"cwd must be absolute inside the container, got {cwd!r}")
    argv = [
        "docker", "exec", "--workdir", cwd,
        "-e", KEY_ENV,
        *[item for name, value in DISABLE_ENV.items() for item in ("-e", f"{name}={value}")],
        cid,
        *_timeout_prefix(timeout_s),
        opencode_bin, "--standalone", "run", "--auto", "--format", "json",
        "--model", MODEL,
    ]
    if session_id:
        argv += ["--session", session_id]
    argv.append(prompt)
    return argv


def exec_cmd_argv(
    cid: str,
    cwd: str,
    argv: Sequence[str],
    timeout_s: float = CMD_TIMEOUT_S,
    env: Mapping[str, str] | None = None,
) -> list[str]:
    """`docker exec` argv for a visible-test command, killed inside on timeout.

    ``env`` is passed as ``-e NAME=value`` (used by the executor stub, which
    reads the prompt from ``CB_PROMPT``).
    """
    if not cid:
        raise ContainerError("container id is required")
    if not cwd.startswith("/"):
        raise ContainerError(f"cwd must be absolute inside the container, got {cwd!r}")
    if not argv:
        raise ContainerError("command argv is empty")
    extra = [item for name, value in (env or {}).items() for item in ("-e", f"{name}={value}")]
    return ["docker", "exec", "--workdir", cwd, *extra, cid, *_timeout_prefix(timeout_s), *argv]


def _config_write_argv(cid: str, config: Mapping[str, Any]) -> list[str]:
    content = json.dumps(config, indent=2, sort_keys=True) + "\n"
    writer = (
        "import os,sys;"
        "path=sys.argv[1];"
        "os.makedirs(os.path.dirname(path), exist_ok=True);"
        "open(path,'w',encoding='utf-8').write(sys.argv[2])"
    )
    return ["docker", "exec", cid, "python", "-c", writer, CONFIG_PATH, content]


# ------------------------------------------------------------------ allowlist


def _option(spec: Sequence[str], name: str) -> str | None:
    for index, token in enumerate(spec):
        if token == name and index + 1 < len(spec):
            return spec[index + 1]
    return None


def _pinned_ips(host_ips: Mapping[str, Sequence[str]]) -> list[str]:
    return sorted(
        {str(ipaddress.ip_address(ip)) for values in host_ips.values() for ip in values},
        key=ipaddress.ip_address,
    )


# Serialises read-merge-apply-check across threads in this process and, via
# flock, across hostd processes. Tests may override the path.
EGRESS_LOCK_PATH = "/tmp/coordbench-egress.lock"
_ALLOWLIST_THREAD_LOCK = threading.Lock()


def ensure_allowlist(
    iptables: egress.Runner,
    subnet: str,
    host_ips: Mapping[str, Sequence[str]],
    *,
    lock_path: Path | str | None = None,
) -> list[str]:
    """Apply and verify the egress allowlist for the pinned IPs; return the list.

    IPs already allowed for this subnet by earlier runs are kept, so starting a
    second run never widens traffic to anything but `opencode.ai`'s old and new
    addresses. The returned list is exactly what is installed and what the run
    manifest must record.

    The whole read-merge-apply-check sequence runs under a thread lock and an
    exclusive flock, so concurrent starts cannot interleave partial chains. If
    the merged list is already installed correctly, the chain is left untouched.
    """
    network = str(ipaddress.ip_network(subnet, strict=True))
    pinned = set(_pinned_ips(host_ips))
    path = Path(lock_path) if lock_path is not None else Path(EGRESS_LOCK_PATH)
    with _ALLOWLIST_THREAD_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a+", encoding="utf-8") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                merged = set(pinned)
                try:
                    for spec in egress.tagged_rules(iptables):
                        if _option(spec, "-s") != network:
                            continue
                        destination = _option(spec, "-d")
                        if not destination or not destination.endswith("/32"):
                            continue
                        try:
                            merged.add(str(ipaddress.ip_address(destination[:-3])))
                        except ValueError:
                            continue
                except egress.EgressError as exc:
                    raise ContainerError(f"egress allowlist failed: {exc}") from exc
                applied = sorted(merged, key=ipaddress.ip_address)

                try:
                    problems = egress.check_rules(iptables, subnet, applied)
                    if problems:
                        egress.apply_rules(iptables, subnet, applied)
                        problems = egress.check_rules(iptables, subnet, applied)
                except egress.EgressError as exc:
                    raise ContainerError(f"egress allowlist failed: {exc}") from exc
                if problems:
                    raise ContainerError("egress allowlist failed: " + "; ".join(problems))
                return applied
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def container_info_path(run_dir: Path) -> Path:
    """Small JSON next to the run: container id and the applied allowlist."""
    return Path(run_dir) / CONTAINER_INFO


def _write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp, path)


# ------------------------------------------------------------------ lifecycle


def _check(proc: tuple[int, str, str], what: str) -> str:
    code, stdout, stderr = proc
    if code != 0:
        detail = (stderr or stdout).strip()[:500]
        raise ContainerError(f"{what} failed: {detail or code}")
    return stdout


def start(
    run_dir: Path,
    image: str,
    cpus: str | int = CPUS_DEFAULT,
    memory: str = MEMORY_DEFAULT,
    pids: str | int = PIDS_DEFAULT,
    *,
    host_ips: Mapping[str, Sequence[str]] | None = None,
    docker: Docker | None = None,
    ip_runner: egress.Runner | None = None,
    iptables: egress.Runner | None = None,
) -> str:
    """Start the idle run container and return its id.

    `host_ips` is the resolved map used for `--add-host`; when omitted,
    `opencode.ai` is resolved exactly once. The same IPs are applied and checked
    in the `DOCKER-USER` allowlist before any container is created: if that
    fails, nothing is left behind. The applied list (current plus still-allowed
    older pins) is recorded in `<run_dir>/container.json`.
    """
    run_dir = Path(run_dir)
    driver = docker or egress.make_docker(timeout=300)
    ip_driver = ip_runner or egress.make_ip(egress.helper_image())
    ipt = iptables or egress.make_iptables(egress.helper_image())
    if not run_dir.is_dir():
        raise ContainerError(f"run directory does not exist: {run_dir}")
    for name, mode in (("ds", "rw"), ("work", "ro")):
        if not (run_dir / name).is_dir():
            raise ContainerError(f"missing bind source {run_dir / name} ({mode})")

    pins = host_ips if host_ips is not None else egress.resolve_hosts(egress.DEFAULT_HOSTS)
    if not pins:
        raise ContainerError("no host IPs to pin")

    egress.ensure_network(driver, egress.DEFAULT_SUBNET)
    egress.ensure_return_route(ip_driver, egress.DEFAULT_SUBNET)
    applied = ensure_allowlist(ipt, egress.DEFAULT_SUBNET, pins)
    argv = start_argv(run_dir, image, cpus, memory, pids, pins)
    cid = _check(driver(argv[1:]), f"docker run {container_name(run_dir)}").strip()
    if not cid:
        raise ContainerError("docker run returned an empty container id")

    info = {
        "container_id": cid,
        "name": container_name(run_dir),
        "image": image,
        "image_id": None,
        "network": egress.NETWORK_NAME,
        "subnet": egress.DEFAULT_SUBNET,
        "pinned_ips": _pinned_ips(pins),
        "allowlist_ips": applied,
        "cpus": str(cpus),
        "memory": str(memory),
        "pids": str(pids),
    }
    code, out, _ = driver(["image", "inspect", "--format", "{{.Id}}", image])
    if code == 0 and out.strip():
        info["image_id"] = out.strip()
    try:
        _check(
            driver(_config_write_argv(cid, opencode_config())[1:]),
            "writing the container opencode config",
        )
        _write_json_atomic(container_info_path(run_dir), info)
    except (ContainerError, RuntimeError, OSError):
        driver(["rm", "-f", cid])
        raise
    return cid


def _copy_data_dir(cid: str, dest: Path) -> None:
    """Copy DATA_DIR out of the container through a tar stream on stdout.

    `docker cp` resolves paths on the container rootfs and does not see tmpfs
    mounts, which is where HOME lives (`--read-only` container). A small Python
    tar stream inside the container is the only reliable way to get session
    data out; it uses the image's Python, no extra tools.
    """
    code = (
        "import os,sys,tarfile;"
        "root=sys.argv[1];"
        "sys.exit(f'not a directory: {root}') if not os.path.isdir(root) else None;"
        "t=tarfile.open(fileobj=sys.stdout.buffer,mode='w|');"
        "[t.add(os.path.join(root,n),arcname=n) for n in sorted(os.listdir(root))];"
        "t.close()"
    )
    argv = ["docker", "exec", cid, "python", "-c", code, DATA_DIR]
    process = subprocess.Popen(
        argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
    )
    assert process.stdout is not None
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    try:
        with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
            for member in archive:
                if member.issym() or member.islnk():
                    # OpenCode's data dir has no need for links; skip them so a
                    # crafted link cannot write outside logs_dir.
                    continue
                target = (dest / member.name).resolve()
                if target != root and root not in target.parents:
                    raise ContainerError(f"unsafe path in container archive: {member.name}")
                archive.extract(member, dest)
    finally:
        stderr = process.stderr.read() if process.stderr is not None else b""
        code_value = process.wait()
    if code_value != 0:
        raise ContainerError(
            f"copying {DATA_DIR} failed: {stderr.decode('utf-8', 'replace').strip()[:300]}"
        )


def stop(
    cid: str,
    logs_dir: Path,
    *,
    docker: Docker | None = None,
    copy_dir: Callable[[str, Path], None] | None = None,
) -> dict[str, Any]:
    """Copy OpenCode's data directory out, then remove the container.

    Idempotent: a missing container is not an error. The copy runs before the
    removal, so callers may invoke this from `finally` after an error or
    timeout. Never raises for a missing container; docker failures are
    reported in the returned dict. `copy_dir` is a test seam (defaults to the
    tar-stream copy above).
    """
    driver = docker or egress.make_docker(timeout=300)
    copier = copy_dir or _copy_data_dir
    logged = Path(logs_dir) / "deepseek"
    errors: list[str] = []
    copied = False
    removed = False

    inspected = driver(["inspect", "--format", "{{.Id}}", cid])
    if inspected[0] == 0:
        try:
            copier(cid, logged)
        except (ContainerError, OSError, tarfile.TarError) as exc:
            errors.append(str(exc))
        else:
            copied = True
        code, _, stderr = driver(["rm", "-f", cid])
        if code == 0:
            removed = True
        else:
            errors.append(f"docker rm -f failed: {stderr.strip()[:300]}")

    return {
        "container_id": cid,
        "logs_dir": str(logged),
        "copied": copied,
        "removed": removed,
        "errors": errors,
    }


def _run_capture(argv: Sequence[str], timeout_s: float) -> dict[str, Any]:
    started = time.monotonic()
    try:
        proc = subprocess.run(
            list(argv),
            capture_output=True,
            text=True,
            timeout=timeout_s,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return {
            "argv": list(argv),
            "exit_code": None,
            "stdout": exc.stdout or "",
            "stderr": exc.stderr or "",
            "timeout": True,
            "duration_s": round(time.monotonic() - started, 3),
        }
    except OSError as exc:
        raise ContainerError(f"cannot run {argv[0]}: {exc}") from exc
    return {
        "argv": list(argv),
        "exit_code": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "timeout": False,
        "duration_s": round(time.monotonic() - started, 3),
    }


def exec_cmd(
    cid: str,
    cwd: str,
    argv: Sequence[str],
    timeout_s: float = CMD_TIMEOUT_S,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Run a visible-test command in the container; bounded output.

    The command runs under `timeout -s KILL <s>` inside the container, so a
    timeout kills the process there and leaves the container (other sessions)
    alive. 124/137 mean the in-container timeout fired.
    """
    result = _run_capture(exec_cmd_argv(cid, cwd, argv, timeout_s, env), timeout_s)
    if result["exit_code"] in (124, 137):
        result["timeout"] = True
    return result


def exec_opencode(
    cid: str,
    cwd: str,
    prompt: str,
    session_id: str | None = None,
    timeout_s: float = CMD_TIMEOUT_S,
    *,
    raw_log: Path | None = None,
    opencode_bin: str = OPENCODE_BIN,
    api_key: str | None = None,
) -> dict[str, Any]:
    """Run one non-interactive OpenCode turn and parse its JSON event stream.

    Events are streamed to `raw_log` on the host (a temp file when omitted).
    The API key is read now, passed to `docker exec` through the docker CLI
    environment (never argv), and never written anywhere. OpenCode itself runs
    under `timeout -s KILL <s>` inside the container: a timeout kills only this
    turn, not the run's other sessions or the container. The local `docker exec`
    client is also killed as a backstop.
    """
    key = api_key if api_key is not None else host_api_key()
    if not key:
        raise ContainerError(f"empty {KEY_ENV}")

    if raw_log is None:
        handle, name = tempfile.mkstemp(prefix="cb-ds-events-", suffix=".jsonl")
        os.close(handle)
        raw_log = Path(name)
    raw_log = Path(raw_log)
    raw_log.parent.mkdir(parents=True, exist_ok=True)

    argv = exec_argv(
        cid, cwd, prompt, session_id, opencode_bin=opencode_bin, timeout_s=timeout_s
    )
    env = {**os.environ, KEY_ENV: key}
    started = time.monotonic()
    local_timeout = False
    sink = raw_log.open("w", encoding="utf-8")
    process = subprocess.Popen(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=env,
        start_new_session=True,
    )
    assert process.stdout is not None

    def pump() -> None:
        for line in process.stdout:
            # Defence in depth: even if a provider/library echo included the
            # key, it must not reach the raw log or the parsed report.
            sink.write(line.replace(key, REDACTED))
        sink.flush()

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    try:
        process.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        local_timeout = True
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
    finally:
        reader.join(timeout=30)
        sink.close()

    parsed = parse_events(raw_log, session_id)
    timed_out = local_timeout or process.returncode in (124, 137)
    parsed.update(
        {
            "raw_log": str(raw_log),
            "timeout": timed_out,
            "exit_code": process.returncode,
            "duration_s": round(time.monotonic() - started, 3),
        }
    )
    if timed_out:
        parsed["errors"] = [*parsed["errors"], f"timeout after {timeout_s:g}s"]
    return parsed


# --------------------------------------------------------------------- parsing


def _tokens(part: Mapping[str, Any]) -> dict[str, float]:
    tokens = part.get("tokens") or {}
    cache = tokens.get("cache") or {}
    return {
        "input": tokens.get("input") or 0,
        "output": tokens.get("output") or 0,
        "reasoning": tokens.get("reasoning") or 0,
        "cache_read": cache.get("read") or 0,
        "cache_write": cache.get("write") or 0,
    }


def parse_events(raw_log: Path, session_id: str | None = None) -> dict[str, Any]:
    """Parse an OpenCode `run --format json` stream (one JSON object per line)."""
    text: list[str] = []
    errors: list[str] = []
    steps: list[dict[str, Any]] = []
    usage: dict[str, float] = {
        "input": 0, "output": 0, "reasoning": 0, "cache_read": 0, "cache_write": 0, "cost": 0.0,
    }
    seen_session = session_id

    with Path(raw_log).open(encoding="utf-8", errors="replace") as source:
        for line in source:
            line = line.strip()
            if not line:
                continue
            if not line.startswith("{"):
                errors.append(line[:500])
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                errors.append(line[:500])
                continue
            if not isinstance(event, dict):
                errors.append(line[:500])
                continue
            seen_session = event.get("sessionID") or seen_session
            kind = event.get("type")
            part = event.get("part") or {}
            if kind == "text":
                time_info = part.get("time") or {}
                if time_info.get("end") and part.get("text"):
                    text.append(str(part["text"]).strip())
            elif kind == "error":
                error = event.get("error") or {}
                message = error.get("message") if isinstance(error, dict) else None
                errors.append(str(message or json.dumps(error))[:500])
            elif kind == "step_finish":
                tokens = _tokens(part)
                cost = float(part.get("cost") or 0)
                steps.append(
                    {
                        "reason": part.get("reason"),
                        "cost": cost,
                        **tokens,
                    }
                )
                for name, value in {**tokens, "cost": cost}.items():
                    usage[name] = usage.get(name, 0) + value

    return {
        "text": "\n\n".join(text).strip(),
        "errors": errors,
        "session_id": seen_session,
        "steps": steps,
        "usage": usage,
    }


__all__ = [
    "CONTAINER_INFO",
    "DATA_DIR",
    "DISABLE_ENV",
    "EGRESS_LOCK_PATH",
    "KEY_ENV",
    "MODEL",
    "REDACTED",
    "ContainerError",
    "container_info_path",
    "container_name",
    "ensure_allowlist",
    "exec_argv",
    "exec_cmd",
    "exec_cmd_argv",
    "exec_opencode",
    "configured_api_keys",
    "host_api_key",
    "read_key_slot",
    "slot_api_key",
    "opencode_config",
    "parse_events",
    "start",
    "start_argv",
    "stop",
]
