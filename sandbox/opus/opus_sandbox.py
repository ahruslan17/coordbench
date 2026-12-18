"""E12.1: Opus sandbox inside the cage VM (bubblewrap + user ``exp`` + egress rules).

This module is pure host/cage-side Python: it builds the bubblewrap command for one run,
prepares the fresh HOME, resolves the hosts file, runs the command and collects the
Claude Code session files. Unit tests never need bwrap, sudo, the ``exp`` user or network.

Paths of the generated ``passwd``/``group`` files are derived from ``cfg.hosts_file``:
the CLI writes ``hosts``, ``resolv.conf``, ``passwd`` and ``group`` into one metadata
directory, and ``hosts_file`` names the first of those files.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import shlex
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

HERE = Path(__file__).resolve().parent
EGRESS_TXT = HERE / "egress.txt"
EGRESS_SH = HERE / "egress.sh"

SANDBOX_USER = "exp"
AGENT_USER = "agent"
AGENT_UID = 999
AGENT_GID = 987
AGENT_HOME = "/home/agent"
SANDBOX_PATH = "/opt/claude-code/bin:/usr/bin:/bin"
# Pinned version from the cage facts (E12.1); the binary is bin/claude.exe inside.
DEFAULT_CLAUDE_DIR = "/opt/claude-code/2.1.325"
HOME_ROOT = Path("/var/tmp/cb-home")
META_ROOT = Path("/var/tmp/cb-meta")

# Symlinks that make the merged-/usr layout look normal inside the sandbox.
USR_SYMLINKS = (
    ("usr/bin", "/bin"),
    ("usr/lib", "/lib"),
    ("usr/lib64", "/lib64"),
    ("usr/sbin", "/sbin"),
)

# Read-only bind of the bus client (E12.3 `cb`), installed by `install_cage.sh`.
BUS_BIN_DIR = "/opt/bus"

BASE_ENV = {
    "HOME": AGENT_HOME,
    "USER": AGENT_USER,
    "PATH": SANDBOX_PATH,
    "LANG": "C.UTF-8",
    # commits made by the sandboxed agent, independent of any host git config
    "GIT_AUTHOR_NAME": "lead",
    "GIT_AUTHOR_EMAIL": "lead@localhost",
    "GIT_COMMITTER_NAME": "lead",
    "GIT_COMMITTER_EMAIL": "lead@localhost",
    # /work is an sshfs bind whose files belong to uid 1000 while the sandbox runs as 999:
    # without this git refuses the repository with "detected dubious ownership"
    "GIT_CONFIG_COUNT": "1",
    "GIT_CONFIG_KEY_0": "safe.directory",
    "GIT_CONFIG_VALUE_0": "/work",
}

# Env that switches off everything except inference.
DISABLE_ENV = {
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "DISABLE_AUTOUPDATER": "1",
    "DISABLE_TELEMETRY": "1",
    "DISABLE_ERROR_REPORTING": "1",
}

# Settings used for an unattended run when the caller does not supply one.
DEFAULT_SETTINGS = {"permissions": {"defaultMode": "acceptEdits"}}
DEFAULT_HOSTS = ["api.anthropic.com"]


@dataclass(frozen=True)
class SandboxConfig:
    """Everything one sandboxed run needs; ``build_argv`` is a pure function of this."""

    work_dir: str
    bus_dir: str
    home_dir: str
    claude_dir: str
    hosts_file: str
    resolv_file: str
    env: Mapping[str, str] = field(default_factory=dict)
    command: Sequence[str] = ()


def meta_dir(cfg: SandboxConfig) -> Path:
    """Directory holding the generated hosts/resolv/passwd/group files."""
    return Path(cfg.hosts_file).parent


def build_argv(cfg: SandboxConfig) -> list[str]:
    """Return the full argv (``sudo -n -u exp bwrap …``) for one run. Pure."""
    meta = meta_dir(cfg)
    argv: list[str] = ["sudo", "-n", "-u", SANDBOX_USER, "bwrap"]

    # read-only system view
    argv += ["--ro-bind", "/usr", "/usr"]
    for target, link in USR_SYMLINKS:
        argv += ["--symlink", target, link]
    for path in ("/etc/ssl", "/etc/ca-certificates"):
        argv += ["--ro-bind", path, path]
    argv += ["--ro-bind", str(meta / "passwd"), "/etc/passwd"]
    argv += ["--ro-bind", str(meta / "group"), "/etc/group"]
    argv += ["--ro-bind", cfg.hosts_file, "/etc/hosts"]
    argv += ["--ro-bind", cfg.resolv_file, "/etc/resolv.conf"]
    argv += ["--ro-bind", cfg.claude_dir, "/opt/claude-code"]
    argv += ["--ro-bind", BUS_BIN_DIR, BUS_BIN_DIR]

    # read-write run directories
    argv += ["--bind", cfg.work_dir, "/work"]
    argv += ["--bind", cfg.bus_dir, "/bus"]
    argv += ["--bind", cfg.home_dir, AGENT_HOME]

    # fresh kernel filesystems
    argv += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]

    # isolation flags
    argv += [
        "--unshare-pid",
        "--unshare-ipc",
        "--unshare-uts",
        "--unshare-cgroup",
        "--die-with-parent",
        "--new-session",
    ]

    # environment: nothing inherited, then exactly the allowed names
    argv += ["--clearenv"]
    env: dict[str, str] = dict(cfg.env)
    env.update(BASE_ENV)
    for name, value in env.items():
        argv += ["--setenv", name, value]

    argv += ["--chdir", "/work"]

    # The tmpfs root of bwrap is writable by default; make it read-only after every bind.
    # /work, /bus, the agent HOME and /tmp stay writable, everything else does not.
    argv += ["--remount-ro", "/"]

    argv += [str(part) for part in cfg.command]
    return argv


def passwd_content() -> str:
    """Tiny /etc/passwd: only root and the sandbox user."""
    return (
        "root:x:0:0:root:/root:/bin/sh\n"
        f"{AGENT_USER}:x:{AGENT_UID}:{AGENT_GID}:{AGENT_USER}:{AGENT_HOME}:/bin/sh\n"
    )


def group_content() -> str:
    """Tiny /etc/group: only root and the sandbox user."""
    return f"root:x:0:\n{AGENT_USER}:x:{AGENT_GID}:\n"


def read_egress_cidrs(path: Path = EGRESS_TXT) -> list[str]:
    """CIDRs from ``egress.txt``, comments and blank lines dropped."""
    cidrs = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            cidrs.append(line)
    return cidrs


def allowed_networks(
    cidrs: Iterable[str] | None = None,
) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    """Networks the sandboxed user may reach (default: ``egress.txt``)."""
    raw = list(cidrs) if cidrs is not None else read_egress_cidrs()
    if not raw:
        raise ValueError("empty egress allowlist")
    return [ipaddress.ip_network(item, strict=False) for item in raw]


def hosts_for(
    names: Sequence[str],
    *,
    cidrs: Iterable[str] | None = None,
    resolver: Callable[..., list] | None = None,
) -> str:
    """Resolve ``names`` on the cage and render /etc/hosts; reject IPs outside the allowlist."""
    networks = allowed_networks(cidrs)
    resolve = resolver or socket.getaddrinfo
    lines = ["# generated by sandbox/opus/opus_sandbox.py"]
    for name in names:
        ips: list[str] = []
        for info in resolve(name, 443, type=socket.SOCK_STREAM):
            ip = str(info[4][0])
            address = ipaddress.ip_address(ip)
            if not any(address.version == net.version and address in net for net in networks):
                raise ValueError(f"{name} resolved to {ip}, outside the egress allowlist")
            if ip not in ips:
                ips.append(ip)
        if not ips:
            raise ValueError(f"{name} did not resolve")
        for ip in ips:
            lines.append(f"{ip} {name}")
    return "\n".join(lines) + "\n"


def write_run_files(
    directory: str | Path,
    *,
    hosts_text: str,
    resolv_text: str = "",
) -> dict[str, str]:
    """Write the sandbox metadata files and return their paths by name."""
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True, mode=0o755)
    contents = {
        "passwd": passwd_content(),
        "group": group_content(),
        "hosts": hosts_text,
        "resolv.conf": resolv_text,
    }
    paths: dict[str, str] = {}
    for name, text in contents.items():
        path = target / name
        path.write_text(text, encoding="utf-8")
        path.chmod(0o644)
        paths[name] = str(path)
    return paths


def read_token(token_file: str | Path) -> str:
    """Read the OAuth token from a file outside the sandbox."""
    path = Path(token_file)
    token = path.read_text(encoding="utf-8").strip()
    if not token:
        raise ValueError(f"empty token file: {path}")
    mode = path.stat().st_mode
    if mode & 0o077:
        raise ValueError(f"token file {path} is readable by group/other; expected mode 600")
    return token


def _own_home(home: Path) -> None:
    """Hand the HOME and its .claude dir to ``exp`` (mode 700) via sudo install -d."""
    for path in (home, home / ".claude"):
        subprocess.run(
            [
                "sudo",
                "-n",
                "install",
                "-d",
                "-o",
                SANDBOX_USER,
                "-g",
                SANDBOX_USER,
                "-m",
                "700",
                str(path),
            ],
            check=True,
        )


def prepare_home(
    home_dir: str | Path,
    token_file: str | Path,
    settings: Mapping[str, object],
    *,
    own: Callable[[Path], None] | None = None,
) -> dict[str, str]:
    """Create the fresh HOME with only ``.claude/settings.json`` and return the run env.

    The token is read from ``token_file`` and returned as ``CLAUDE_CODE_OAUTH_TOKEN``;
    it is never written inside the HOME. ``own`` is the ownership step and is injectable
    so tests can run without sudo.
    """
    home = Path(home_dir)
    if home.exists():
        raise FileExistsError(f"HOME already exists: {home}")
    token = read_token(token_file)

    home.mkdir(mode=0o700, parents=False)
    home.chmod(0o700)
    claude = home / ".claude"
    claude.mkdir(mode=0o700)
    claude.chmod(0o700)
    settings_file = claude / "settings.json"
    settings_file.write_text(
        json.dumps(dict(settings), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    settings_file.chmod(0o644)

    (own or _own_home)(home)

    env = dict(DISABLE_ENV)
    env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    return env


def run_argv(
    argv: Sequence[str],
    timeout_s: float,
    *,
    popen: Callable[..., subprocess.Popen] | None = None,
) -> dict:
    """Run ``argv`` in its own process group; kill the group on timeout."""
    started = time.monotonic()
    proc = (popen or subprocess.Popen)(list(argv), start_new_session=True)
    timed_out = False
    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
    return {
        "exit_code": proc.returncode,
        "timeout": timed_out,
        "duration_s": round(time.monotonic() - started, 3),
    }


def run(cfg: SandboxConfig, timeout_s: float) -> dict:
    """Run one sandboxed command; see ``build_argv`` for the exact command."""
    return run_argv(build_argv(cfg), timeout_s)


def _delete_home(home: Path) -> None:
    subprocess.run(["sudo", "-n", "rm", "-rf", str(home)], check=True)


def _run_privileged(argv: Sequence[str]) -> subprocess.CompletedProcess:
    """Run a command that needs sudo (``check=False``: callers inspect the code)."""
    return subprocess.run(list(argv), check=False)


def _run_pipeline(
    producer: Sequence[str],
    consumer: Sequence[str],
    *,
    popen: Callable[..., subprocess.Popen] | None = None,
) -> tuple[int, int]:
    """Run ``producer | consumer`` and return both exit codes."""
    start = popen or subprocess.Popen
    first = start(list(producer), stdout=subprocess.PIPE)
    second = start(list(consumer), stdin=first.stdout)
    first.stdout.close()
    consumer_rc = second.wait()
    producer_rc = first.wait()
    return producer_rc, consumer_rc


def _copy_projects(
    run_priv: Callable[[Sequence[str]], subprocess.CompletedProcess],
    home: Path,
    target: Path,
    *,
    pipe: Callable[[Sequence[str], Sequence[str]], tuple[int, int]] | None = None,
) -> None:
    """Copy ``HOME/.claude/projects`` into ``target/projects`` with sudo tar.

    The HOME is mode 700 and owned by ``exp``, so the cage user cannot read it: tar runs
    under sudo. Extraction runs as the calling user with ``--no-same-owner`` and
    ``--no-same-permissions``, because the logs directory may be an sshfs mount that
    refuses to preserve ownership. A missing ``projects/`` is normal (no session files).
    """
    source = home / ".claude" / "projects"
    probe = run_priv(["sudo", "-n", "test", "-d", str(source)])
    if probe.returncode != 0:
        return

    producer = ["sudo", "-n", "tar", "-C", str(home / ".claude"), "-cf", "-", "projects"]
    consumer = [
        "tar",
        "-C",
        str(target),
        "-xf",
        "-",
        "--no-same-owner",
        "--no-same-permissions",
    ]
    producer_rc, consumer_rc = (pipe or _run_pipeline)(producer, consumer)
    if producer_rc != 0 or consumer_rc != 0:
        print(
            f"opus_sandbox: warning: could not copy {source} "
            f"(tar exits {producer_rc}/{consumer_rc})",
            file=sys.stderr,
        )


def collect(
    home_dir: str | Path,
    logs_dir: str | Path,
    *,
    meta_dir: str | Path | None = None,
    priv: Callable[[Sequence[str]], subprocess.CompletedProcess] | None = None,
    pipe: Callable[[Sequence[str], Sequence[str]], tuple[int, int]] | None = None,
) -> Path:
    """Copy the session files to ``logs_dir/opus/projects``, then wipe HOME and metadata.

    Both the HOME (mode 700, owned by ``exp``) and ``meta_dir`` are removed with sudo.
    A missing ``projects/`` directory never raises; deletion happens even if copying fails.
    """
    home = Path(home_dir)
    target = Path(logs_dir) / "opus"
    target.mkdir(parents=True, exist_ok=True)
    run_priv = priv or _run_privileged

    try:
        _copy_projects(run_priv, home, target, pipe=pipe)
    finally:
        failures = []
        for path in (home, Path(meta_dir) if meta_dir is not None else None):
            if path is None:
                continue
            try:
                result = run_priv(["sudo", "-n", "rm", "-rf", str(path)])
                if result.returncode != 0:
                    failures.append(RuntimeError(f"sudo rm -rf {path} failed"))
            except OSError as exc:  # sudo itself is missing
                failures.append(exc)
        if failures:
            raise failures[0]
    return target


def egress_check_ok(
    priv: Callable[[Sequence[str]], subprocess.CompletedProcess] | None = None,
) -> bool:
    """Run ``sudo -n /bin/bash egress.sh --check``; the CLI refuses to start otherwise.

    The check itself needs root: ``iptables -S`` fails for a normal user, so running the
    script unprivileged would always report a mismatch.
    """
    run_priv = priv or _run_privileged
    try:
        proc = run_priv(["sudo", "-n", "/bin/bash", str(EGRESS_SH), "--check"])
    except OSError:
        return False
    return proc.returncode == 0


def parse_cli_args(argv: Sequence[str]) -> tuple[argparse.Namespace, list[str]]:
    """Split ``-- <command…>`` off, then parse the options."""
    argv = list(argv)
    if "--" in argv:
        split = argv.index("--")
        options, command = argv[:split], argv[split + 1 :]
    else:
        options, command = argv, []
    parser = argparse.ArgumentParser(
        prog="opus_sandbox.py",
        description="Run one Claude Code command inside the E12.1 bubblewrap sandbox.",
    )
    parser.add_argument("--run-dir", required=True, help="live/<run_id>")
    parser.add_argument("--token-file", default=None, help="OAuth token file outside the sandbox")
    parser.add_argument("--timeout", type=float, required=True, help="wall-clock timeout, seconds")
    parser.add_argument("--print-argv", action="store_true", help="print the argv and exit")
    parser.add_argument("--settings", default=None, help="JSON file with the sandbox settings")
    parser.add_argument(
        "--claude-dir",
        default=DEFAULT_CLAUDE_DIR,
        help="host directory of the Claude Code version to bind read-only",
    )
    parser.add_argument(
        "--host",
        action="append",
        default=None,
        help="hostname to put into the sandbox /etc/hosts (repeatable)",
    )
    args = parser.parse_args(options)
    return args, command


def _load_settings(path: str | None) -> dict:
    if path is None:
        return dict(DEFAULT_SETTINGS)
    loaded = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError("settings must be a JSON object")
    return loaded


def make_config(
    run_dir: str | Path,
    *,
    env: Mapping[str, str],
    command: Sequence[str],
    claude_dir: str = DEFAULT_CLAUDE_DIR,
    meta: str | Path | None = None,
) -> SandboxConfig:
    """Build the config for one run; metadata and HOME live outside the run dir."""
    run_path = Path(run_dir)
    meta_dir_path = Path(meta) if meta is not None else META_ROOT / run_path.name
    return SandboxConfig(
        work_dir=str(run_path / "work"),
        bus_dir=str(run_path / "bus"),
        home_dir=str(HOME_ROOT / run_path.name),
        claude_dir=claude_dir,
        hosts_file=str(meta_dir_path / "hosts"),
        resolv_file=str(meta_dir_path / "resolv.conf"),
        env=dict(env),
        command=list(command),
    )


def main(argv: Sequence[str] | None = None) -> int:
    args, command = parse_cli_args(sys.argv[1:] if argv is None else argv)
    run_path = Path(args.run_dir).resolve()

    if args.print_argv:
        # No token is read here: the printed argv must be safe to paste into a report.
        preview = dict(DISABLE_ENV)
        preview["CLAUDE_CODE_OAUTH_TOKEN"] = "<token>"
        cfg = make_config(
            run_path, env=preview, command=command, claude_dir=args.claude_dir
        )
        print(shlex.join(build_argv(cfg)))
        return 0

    if not command:
        print("opus_sandbox.py: missing command after --", file=sys.stderr)
        return 2
    if not args.token_file:
        print("opus_sandbox.py: --token-file is required", file=sys.stderr)
        return 2

    for name in ("work", "bus", "logs"):
        (run_path / name).mkdir(parents=True, exist_ok=True)
    HOME_ROOT.mkdir(parents=True, exist_ok=True)

    if not egress_check_ok():
        print(
            f"opus_sandbox.py: {EGRESS_SH} --check failed; refusing to run",
            file=sys.stderr,
        )
        return 3

    meta = META_ROOT / run_path.name
    hosts = args.host or list(DEFAULT_HOSTS)
    write_run_files(meta, hosts_text=hosts_for(hosts))

    home = HOME_ROOT / run_path.name
    if home.exists():
        _delete_home(home)
    env = prepare_home(home, args.token_file, _load_settings(args.settings))
    cfg = make_config(
        run_path, env=env, command=command, claude_dir=args.claude_dir, meta=meta
    )

    result: dict | None = None
    try:
        result = run(cfg, args.timeout)
    finally:
        logs = collect(home, run_path / "logs", meta_dir=meta)
        if result is not None:
            (logs / "run.json").write_text(
                json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )

    ok = result is not None and result["exit_code"] == 0 and not result["timeout"]
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
