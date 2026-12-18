"""E12.1 unit tests: Opus sandbox argv, HOME prep, hosts file and egress rules.

Pure: no bwrap, no sudo, no ``exp`` user, no network. The integration part of E12.1 is
run by the reviewer inside the cage.
"""
from __future__ import annotations

import ipaddress
import json
import os
import pwd
import re
import shlex
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
OPUS_DIR = ROOT / "sandbox" / "opus"
sys.path.insert(0, str(OPUS_DIR))

import opus_sandbox as sb  # noqa: E402

TOKEN = "sk-ant-oat01-FAKE-TOKEN-0123456789abcdef"
CLAUDE_DIR = "/opt/claude-code/2.1.325"
SANDBOX_CMD = ["/opt/claude-code/bin/claude.exe", "-p", "hello"]
BIND_OPS = {"--ro-bind", "--bind", "--symlink"}
FORBIDDEN = ["/home", "/home/cage", "/home/ruslan", "/var/lib/exp", "/run", "/mnt", "/root"]


# --------------------------------------------------------------------------- helpers


def make_cfg(tmp_path, *, env=None, command=None):
    meta = tmp_path / "meta"
    return sb.SandboxConfig(
        work_dir=str(tmp_path / "work"),
        bus_dir=str(tmp_path / "bus"),
        home_dir=str(tmp_path / "home"),
        claude_dir=CLAUDE_DIR,
        hosts_file=str(meta / "hosts"),
        resolv_file=str(meta / "resolv.conf"),
        env={"CLAUDE_CODE_OAUTH_TOKEN": TOKEN, "DISABLE_TELEMETRY": "1"}
        if env is None
        else env,
        command=SANDBOX_CMD if command is None else command,
    )


def binds(argv):
    """(op, source, target) for every --ro-bind/--bind/--symlink in argv."""
    pairs = []
    i = 0
    while i < len(argv):
        op = argv[i]
        if op in BIND_OPS:
            pairs.append((op, argv[i + 1], argv[i + 2]))
            i += 3
        elif op == "--setenv":
            i += 3
        else:
            i += 1
    return pairs


def setenv_pairs(argv):
    pairs = []
    i = 0
    while i < len(argv):
        if argv[i] == "--setenv":
            pairs.append((argv[i + 1], argv[i + 2]))
            i += 3
        elif argv[i] in BIND_OPS:
            i += 3
        else:
            i += 1
    return pairs


def token_file(tmp_path, mode=0o600):
    path = tmp_path / "token"
    path.write_text(TOKEN + "\n", encoding="utf-8")
    path.chmod(mode)
    return path


def addrinfo(ip, port=443):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]


def fake_resolver(ip):
    return lambda *args, **kwargs: addrinfo(ip)


def exp_uid():
    """Numeric uid of the cage user `exp`, or None where it does not exist (host tests)."""
    try:
        out = subprocess.run(
            ["id", "-u", "exp"], capture_output=True, text=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    uid = out.stdout.strip()
    return uid or None


# ----------------------------------------------------------------------- argv: binds


def test_argv_is_sudo_exp_bwrap(tmp_path):
    argv = sb.build_argv(make_cfg(tmp_path))
    assert argv[:5] == ["sudo", "-n", "-u", "exp", "bwrap"]


def test_argv_has_every_required_bind_once(tmp_path):
    cfg = make_cfg(tmp_path)
    argv = sb.build_argv(cfg)
    meta = tmp_path / "meta"
    expected = [
        ("--ro-bind", "/usr", "/usr"),
        ("--symlink", "usr/bin", "/bin"),
        ("--symlink", "usr/lib", "/lib"),
        ("--symlink", "usr/lib64", "/lib64"),
        ("--symlink", "usr/sbin", "/sbin"),
        ("--ro-bind", "/etc/ssl", "/etc/ssl"),
        ("--ro-bind", "/etc/ca-certificates", "/etc/ca-certificates"),
        ("--ro-bind", str(meta / "passwd"), "/etc/passwd"),
        ("--ro-bind", str(meta / "group"), "/etc/group"),
        ("--ro-bind", cfg.hosts_file, "/etc/hosts"),
        ("--ro-bind", cfg.resolv_file, "/etc/resolv.conf"),
        ("--ro-bind", CLAUDE_DIR, "/opt/claude-code"),
        ("--ro-bind", "/opt/bus", "/opt/bus"),
        ("--bind", cfg.work_dir, "/work"),
        ("--bind", cfg.bus_dir, "/bus"),
        ("--bind", cfg.home_dir, "/home/agent"),
    ]
    pairs = binds(argv)
    for item in expected:
        assert pairs.count(item) == 1, item
    # exactly these binds: nothing else is mounted or symlinked
    assert sorted(pairs) == sorted(expected)
    # every target appears once
    targets = [target for _, _, target in pairs]
    assert len(targets) == len(set(targets))

    # ro vs rw modes
    assert ("--ro-bind", cfg.work_dir, "/work") not in pairs
    assert ("--ro-bind", cfg.bus_dir, "/bus") not in pairs
    assert ("--ro-bind", cfg.home_dir, "/home/agent") not in pairs
    assert ("--bind", CLAUDE_DIR, "/opt/claude-code") not in pairs
    for path in ("/usr", "/etc/ssl", "/etc/ca-certificates", "/etc/passwd", "/etc/group",
                 "/etc/hosts", "/etc/resolv.conf", "/opt/claude-code", "/opt/bus"):
        assert any(op == "--ro-bind" and target == path for op, _, target in pairs)


def test_argv_binds_nothing_forbidden(tmp_path):
    argv = sb.build_argv(make_cfg(tmp_path))
    for op, source, target in binds(argv):
        for side in (source, target):
            for bad in FORBIDDEN:
                assert side != bad, f"{op} uses forbidden path {side}"
                if side.startswith(bad + "/"):
                    assert side == "/home/agent", f"{op} reaches {side} under {bad}"
    # the only /home path in the whole argv is the sandbox HOME
    home_paths = {
        part for _, source, target in binds(argv) for part in (source, target)
        if part == "/home" or part.startswith("/home/")
    }
    assert home_paths == {"/home/agent"}


def test_argv_namespaces_and_fresh_kernel_filesystems(tmp_path):
    argv = sb.build_argv(make_cfg(tmp_path))
    for flag in (
        "--unshare-pid",
        "--unshare-ipc",
        "--unshare-uts",
        "--unshare-cgroup",
        "--die-with-parent",
        "--new-session",
    ):
        assert argv.count(flag) == 1, flag
    for op, target in (("--proc", "/proc"), ("--dev", "/dev"), ("--tmpfs", "/tmp")):
        assert argv.count(op) == 1, op
        assert argv[argv.index(op) + 1] == target
    # fresh filesystems are mounted before the command runs, /tmp is not a host bind
    assert ("--bind", "/tmp", "/tmp") not in binds(argv)
    assert argv[-len(SANDBOX_CMD):] == SANDBOX_CMD
    assert argv[argv.index("--chdir") + 1] == "/work"
    assert argv.index("--chdir") < len(argv) - len(SANDBOX_CMD)


def test_root_is_remounted_read_only_after_every_bind(tmp_path):
    argv = sb.build_argv(make_cfg(tmp_path))

    assert argv.count("--remount-ro") == 1
    index = argv.index("--remount-ro")
    assert argv[index + 1] == "/"
    # it is the last bwrap option: only the command follows it
    assert argv[index + 2 :] == SANDBOX_CMD
    assert argv[-len(SANDBOX_CMD):] == SANDBOX_CMD
    # everything that mounts or configures the sandbox comes before the remount
    assert argv[argv.index("--chdir") + 1] == "/work"
    for op in BIND_OPS | {"--setenv", "--chdir", "--tmpfs", "--proc", "--dev"}:
        assert argv.index(op) < index, op
    # the writable directories stay writable binds
    pairs = binds(argv)
    assert ("--bind", str(tmp_path / "work"), "/work") in pairs
    assert ("--bind", str(tmp_path / "bus"), "/bus") in pairs
    assert ("--bind", str(tmp_path / "home"), "/home/agent") in pairs


# ------------------------------------------------------------------------- argv: env


def test_clearenv_and_only_allowed_env_names(tmp_path):
    cfg = make_cfg(tmp_path, env={"CLAUDE_CODE_OAUTH_TOKEN": TOKEN, "FOO": "bar"})
    argv = sb.build_argv(cfg)
    assert argv.count("--clearenv") == 1
    assert argv.index("--clearenv") < argv.index("--setenv")

    names = [name for name, _ in setenv_pairs(argv)]
    assert len(names) == len(set(names)), names
    assert set(names) == {
        "CLAUDE_CODE_OAUTH_TOKEN", "FOO", "HOME", "USER", "PATH", "LANG",
        "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL",
        "GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0",
    }

    env = dict(setenv_pairs(argv))
    assert env["HOME"] == "/home/agent"
    assert env["USER"] == "agent"
    assert env["PATH"] == "/opt/claude-code/bin:/usr/bin:/bin"
    assert env["LANG"] == "C.UTF-8"
    assert env["FOO"] == "bar"
    assert env["GIT_AUTHOR_NAME"] == "lead"
    assert env["GIT_AUTHOR_EMAIL"] == "lead@localhost"
    assert env["GIT_COMMITTER_NAME"] == "lead"
    assert env["GIT_COMMITTER_EMAIL"] == "lead@localhost"

    # the token value appears exactly once, as the value of CLAUDE_CODE_OAUTH_TOKEN
    token_index = argv.index("CLAUDE_CODE_OAUTH_TOKEN") + 1
    assert [i for i, arg in enumerate(argv) if TOKEN in arg] == [token_index]
    assert argv[token_index] == TOKEN


def test_fixed_env_wins_over_caller_env(tmp_path):
    cfg = make_cfg(
        tmp_path,
        env={
            "HOME": "/evil",
            "USER": "root",
            "PATH": "/evil/bin",
            "GIT_AUTHOR_NAME": "ruslan",
            "GIT_COMMITTER_EMAIL": "ruslan@example.com",
        },
    )
    env = dict(setenv_pairs(sb.build_argv(cfg)))
    assert env["HOME"] == "/home/agent"
    assert env["USER"] == "agent"
    assert env["PATH"] == "/opt/claude-code/bin:/usr/bin:/bin"
    # the git identity of the sandboxed lead can never be taken from the caller
    assert env["GIT_AUTHOR_NAME"] == "lead"
    assert env["GIT_COMMITTER_EMAIL"] == "lead@localhost"


def test_git_safe_directory_is_always_set_and_never_overridable(tmp_path):
    # /work is an sshfs mount owned by uid 1000 while the sandbox runs as uid 999, so git
    # needs the explicit safe.directory; a caller must not be able to switch it off.
    hostile = {
        "GIT_CONFIG_COUNT": "2",
        "GIT_CONFIG_KEY_0": "safe.directory",
        "GIT_CONFIG_VALUE_0": "/elsewhere",
        "GIT_CONFIG_KEY_1": "safe.directory",
        "GIT_CONFIG_VALUE_1": "*",
    }
    argv = sb.build_argv(make_cfg(tmp_path, env=hostile))
    env = dict(setenv_pairs(argv))

    assert env["GIT_CONFIG_COUNT"] == "1"
    assert env["GIT_CONFIG_KEY_0"] == "safe.directory"
    assert env["GIT_CONFIG_VALUE_0"] == "/work"
    # git reads exactly GIT_CONFIG_COUNT entries, so the caller's extra pairs are inert
    effective = {
        env[f"GIT_CONFIG_KEY_{index}"]: env[f"GIT_CONFIG_VALUE_{index}"]
        for index in range(int(env["GIT_CONFIG_COUNT"]))
    }
    assert effective == {"safe.directory": "/work"}
    for name in hostile:
        assert [pair_name for pair_name, _ in setenv_pairs(argv)].count(name) == 1, name
    assert "/elsewhere" not in argv


def test_bus_client_is_mounted_read_only(tmp_path):
    pairs = binds(sb.build_argv(make_cfg(tmp_path)))
    assert ("--ro-bind", "/opt/bus", "/opt/bus") in pairs
    assert ("--bind", "/opt/bus", "/opt/bus") not in pairs


# ------------------------------------------------------------------- prepare_home


def test_prepare_home_writes_only_settings_and_returns_env(tmp_path):
    home = tmp_path / "home"
    settings = {"permissions": {"defaultMode": "acceptEdits"}}
    env = sb.prepare_home(home, token_file(tmp_path), settings, own=lambda path: None)

    assert home.is_dir()
    assert home.stat().st_mode & 0o777 == 0o700
    files = sorted(str(p.relative_to(home)) for p in home.rglob("*") if p.is_file())
    dirs = sorted(str(p.relative_to(home)) for p in home.rglob("*") if p.is_dir())
    assert files == [".claude/settings.json"]
    assert dirs == [".claude"]
    assert json.loads((home / ".claude/settings.json").read_text()) == settings

    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == TOKEN
    for name in (
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
        "DISABLE_AUTOUPDATER",
        "DISABLE_TELEMETRY",
        "DISABLE_ERROR_REPORTING",
    ):
        assert env[name] == "1"


def test_prepare_home_never_writes_the_token(tmp_path):
    home = tmp_path / "home"
    sb.prepare_home(home, token_file(tmp_path), {}, own=lambda path: None)
    for path in [home, *home.rglob("*")]:
        if path.is_file():
            assert TOKEN not in path.read_text(encoding="utf-8", errors="replace")
            assert TOKEN.encode() not in path.read_bytes()
    assert TOKEN not in (home / ".claude/settings.json").read_text()
    # nothing named after the token file is created inside the HOME
    assert not any("token" in str(p.relative_to(home)) for p in home.rglob("*"))


def test_prepare_home_refuses_existing_home(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    with pytest.raises(FileExistsError):
        sb.prepare_home(home, token_file(tmp_path), {}, own=lambda path: None)


def test_prepare_home_hands_home_to_exp_via_sudo_install(tmp_path, monkeypatch):
    recorded = []
    monkeypatch.setattr(sb.subprocess, "run", lambda argv, **kwargs: recorded.append(list(argv)))
    home = tmp_path / "home"
    sb.prepare_home(home, token_file(tmp_path), {}, own=None)

    assert [argv[-1] for argv in recorded] == [str(home), str(home / ".claude")]
    for argv in recorded:
        assert argv[:4] == ["sudo", "-n", "install", "-d"]
        assert argv[argv.index("-o") + 1] == "exp"
        assert argv[argv.index("-g") + 1] == "exp"
        assert argv[argv.index("-m") + 1] == "700"


def test_read_token_rejects_loose_permissions(tmp_path):
    with pytest.raises(ValueError):
        sb.read_token(token_file(tmp_path, mode=0o644))
    assert sb.read_token(token_file(tmp_path)) == TOKEN


# ------------------------------------------------------------- passwd / group files


def test_generated_passwd_and_group_contain_only_root_and_agent(tmp_path):
    paths = sb.write_run_files(
        tmp_path / "meta", hosts_text="160.79.104.10 api.anthropic.com\n"
    )
    passwd = Path(paths["passwd"]).read_text().splitlines()
    group = Path(paths["group"]).read_text().splitlines()

    assert [line.split(":")[0] for line in passwd] == ["root", "agent"]
    assert [line.split(":")[0] for line in group] == ["root", "agent"]

    agent = passwd[1].split(":")
    assert agent[2] == "999"
    assert agent[3] == "987"
    assert agent[5] == "/home/agent"
    assert group[1].split(":")[2] == "987"

    assert sb.passwd_content() == Path(paths["passwd"]).read_text()
    assert sb.group_content() == Path(paths["group"]).read_text()
    assert Path(paths["resolv.conf"]).read_text() == ""
    assert Path(paths["hosts"]).read_text() == "160.79.104.10 api.anthropic.com\n"
    for name in ("passwd", "group", "hosts", "resolv.conf"):
        assert Path(paths[name]).stat().st_mode & 0o444, name


# -------------------------------------------------------------------------- hosts_for


def test_hosts_for_allows_ips_inside_egress(monkeypatch):
    monkeypatch.setattr(sb.socket, "getaddrinfo", fake_resolver("160.79.104.10"))
    text = sb.hosts_for(["api.anthropic.com"])
    assert text.splitlines() == [
        "# generated by sandbox/opus/opus_sandbox.py",
        "160.79.104.10 api.anthropic.com",
    ]


def test_hosts_for_deduplicates_repeated_ips():
    resolver = lambda *a, **k: addrinfo("160.79.104.10") + addrinfo("160.79.104.10")  # noqa: E731
    text = sb.hosts_for(["api.anthropic.com"], resolver=resolver)
    assert text.count("160.79.104.10 api.anthropic.com") == 1


def test_hosts_for_rejects_ip_outside_egress(monkeypatch):
    monkeypatch.setattr(sb.socket, "getaddrinfo", fake_resolver("10.1.2.3"))
    with pytest.raises(ValueError, match="outside the egress allowlist"):
        sb.hosts_for(["api.anthropic.com"])


def test_hosts_for_rejects_ip_outside_custom_cidrs():
    with pytest.raises(ValueError):
        sb.hosts_for(
            ["api.anthropic.com"],
            cidrs=["192.0.2.0/24"],
            resolver=fake_resolver("160.79.104.10"),
        )


def test_hosts_for_rejects_empty_resolution():
    with pytest.raises(ValueError, match="did not resolve"):
        sb.hosts_for(["api.anthropic.com"], resolver=lambda *a, **k: [])


# ------------------------------------------------------------------ egress allowlist


def test_egress_allowlist_parses_to_networks():
    cidrs = sb.read_egress_cidrs()
    assert cidrs
    for cidr in cidrs:
        ipaddress.ip_network(cidr, strict=False)
    assert "160.79.104.0/23" in cidrs
    networks = sb.allowed_networks()
    assert ipaddress.ip_address("160.79.104.10") in networks[0]
    assert ipaddress.ip_address("1.1.1.1") not in networks[0]


def test_egress_txt_records_the_source():
    text = sb.EGRESS_TXT.read_text()
    assert "Anthropic" in text
    assert "checked" in text.lower()
    assert any(line.startswith("#") for line in text.splitlines())


# ------------------------------------------------------------------------ egress.sh


def egress_rules():
    proc = subprocess.run(
        ["bash", str(OPUS_DIR / "egress.sh"), "--rules"],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.splitlines()


def test_egress_rules_are_accept_443_per_cidr_then_reject():
    lines = egress_rules()
    cidrs = sb.read_egress_cidrs()
    assert lines[0] == "chain CB_EXP"
    reject_at = lines.index("-j REJECT")
    accepts = [line for line in lines if line.endswith("-j ACCEPT")]
    assert len(accepts) == len(cidrs)
    for cidr, line in zip(cidrs, accepts):
        assert line == f"-d {cidr} -p tcp --dport 443 -j ACCEPT"
        assert lines.index(line) < reject_at
    # the ipv4 chain ends with REJECT and nothing follows it in that chain
    assert lines[reject_at + 1] == "chain CB_EXP6"
    assert lines[lines.index("chain CB_EXP6") + 1] == "-j REJECT"


def test_egress_hooks_only_match_the_exp_user():
    hooks = [line for line in egress_rules() if line.startswith("output-hook ")]
    assert len(hooks) == 2
    pattern = re.compile(
        r"^output-hook ipv([46]) -m owner --uid-owner (\S+) -j CB_EXP([46]?)$"
    )
    parsed = [pattern.match(line) for line in hooks]
    assert all(parsed), hooks
    assert [match.group(1) for match in parsed] == ["4", "6"]
    assert parsed[1].group(3) == "6"
    owners = {match.group(2) for match in parsed}
    assert len(owners) == 1
    owner = owners.pop()
    uid = exp_uid()
    if uid is not None:
        assert owner == uid, "the hook must use the numeric uid"
    else:
        assert owner.isdigit() or owner == "exp"


def test_egress_sh_matches_hooks_by_numeric_uid():
    text = (OPUS_DIR / "egress.sh").read_text()
    # the owner is resolved once with id(1) and every match uses the number
    assert 'uid="$(id -u "${OWNER}"' in text
    assert 'OWNER_UID="$(resolve_owner_uid)"' in text
    assert 'HOOK_SPEC="-m owner --uid-owner ${OWNER_UID} -j ${CHAIN4}"' in text
    assert 'HOOK_SPEC6="-m owner --uid-owner ${OWNER_UID} -j ${CHAIN6}"' in text
    # `iptables -S` prints the uid, so no command may grep for the user name
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith(("iptables", "ip6tables", '"${bin}"')):
            continue
        assert "--uid-owner ${OWNER}" not in stripped, stripped


def test_egress_sh_only_touches_rules_for_exp():
    text = (OPUS_DIR / "egress.sh").read_text()
    # never change the OUTPUT policy or add a rule for all users
    assert "-P OUTPUT" not in text
    assert "OUTPUT ACCEPT" not in text

    # every mutating OUTPUT operation lives in hook_once, which uses HOOK_SPEC
    start = text.index("hook_once() {")
    end = text.index("\n}\n", start)
    hook_body = text[start:end]
    for line in text.splitlines():
        stripped = line.strip()
        if " OUTPUT" not in stripped:
            continue
        if not stripped.startswith(("iptables", "ip6tables", '"${bin}"')):
            continue
        before_output = stripped.split(" OUTPUT", 1)[0]
        if any(f" {flag} " in before_output for flag in ("-A", "-I", "-D", "-R", "-P", "-F")):
            assert stripped in hook_body, stripped


def test_egress_check_mode_does_not_need_root_to_report():
    # --check only reads: it exits 0 on a matching cage and 1 otherwise, never crash-loop
    proc = subprocess.run(
        ["bash", str(OPUS_DIR / "egress.sh"), "--check"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode in (0, 1)
    assert proc.stdout or proc.stderr


def test_egress_rules_use_the_numeric_uid_when_the_owner_resolves():
    name = pwd.getpwuid(os.getuid()).pw_name
    proc = subprocess.run(
        ["bash", str(OPUS_DIR / "egress.sh"), "--rules"],
        env={**os.environ, "CB_OWNER": name},
        capture_output=True,
        text=True,
        check=True,
    )
    hooks = [line for line in proc.stdout.splitlines() if line.startswith("output-hook ")]
    assert len(hooks) == 2
    for line in hooks:
        assert f"--uid-owner {os.getuid()} " in line, line


def test_egress_apply_fails_when_the_owner_cannot_be_resolved(fake_iptables):
    env = dict(fake_iptables["env"])
    env["CB_OWNER"] = "cb-user-that-does-not-exist"
    proc = subprocess.run(
        ["bash", str(OPUS_DIR / "egress.sh")],
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    assert "cannot resolve a numeric uid" in proc.stderr


# ------------------------------------------------------- egress.sh with a fake iptables
#
# The real `iptables -S` prints the numeric uid, never the user name. These tests run the
# script twice against a stateful fake iptables/ip6tables on PATH and check the resulting
# chains, so the name-vs-uid bug cannot come back.

FAKE_IPTABLES = '''#!/usr/bin/env python3
"""Minimal stateful iptables stand-in: just enough for sandbox/opus/egress.sh."""
import json
import os
import sys

STATE_DIR = os.environ["CB_FAKE_STATE"]
STATE = os.path.join(STATE_DIR, os.path.basename(sys.argv[0]) + ".json")


def load():
    try:
        with open(STATE, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {}


def save(state):
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump(state, fh)


def main(argv):
    state = load()
    op = argv[0]
    if op == "-S":
        chain = argv[1]
        if chain not in state:
            print("%s: chain %s not found" % (os.path.basename(sys.argv[0]), chain),
                  file=sys.stderr)
            return 1
        print("-N " + chain)
        for rule in state[chain]:
            print("-A " + chain + " " + " ".join(rule))
        return 0
    if op == "-N":
        if argv[1] in state:
            return 1
        state[argv[1]] = []
    elif op == "-F":
        state.setdefault(argv[1], [])
        state[argv[1]] = []
    elif op == "-A":
        state.setdefault(argv[1], []).append(argv[2:])
    elif op == "-I":
        state.setdefault(argv[1], []).insert(int(argv[2]) - 1, argv[3:])
    elif op == "-D":
        rules = state.get(argv[1], [])
        for index, rule in enumerate(rules):
            if rule == argv[2:]:
                del rules[index]
                break
        else:
            return 1
    elif op == "-C":
        return 0 if argv[2:] in state.get(argv[1], []) else 1
    else:
        print("fake iptables: unsupported %r" % (argv,), file=sys.stderr)
        return 2
    save(state)
    return 0


sys.exit(main(sys.argv[1:]))
'''

FOREIGN_RULE = ["-s", "198.51.100.0/24", "-j", "ACCEPT"]


@pytest.fixture()
def fake_iptables(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name in ("iptables", "ip6tables"):
        shim = bindir / name
        shim.write_text(FAKE_IPTABLES, encoding="utf-8")
        shim.chmod(0o755)

    state = tmp_path / "state"
    state.mkdir()
    for name in ("iptables", "ip6tables"):
        (state / f"{name}.json").write_text(
            json.dumps({"OUTPUT": [list(FOREIGN_RULE)]}), encoding="utf-8"
        )

    env = dict(os.environ)
    env["PATH"] = f"{bindir}{os.pathsep}{env['PATH']}"
    env["CB_FAKE_STATE"] = str(state)
    env["CB_EGRESS_ALLOW_NONROOT"] = "1"
    env["CB_OWNER"] = "999"
    return {"env": env, "state": state}


def run_egress(fake, *args):
    return subprocess.run(
        ["bash", str(OPUS_DIR / "egress.sh"), *args],
        env=fake["env"],
        capture_output=True,
        text=True,
    )


def chain_state(fake, family="iptables"):
    return json.loads((fake["state"] / f"{family}.json").read_text())


def hooks_for(fake, family="iptables", chain="CB_EXP"):
    rules = chain_state(fake, family).get("OUTPUT", [])
    return [
        rule
        for rule in rules
        if rule[:4] == ["-m", "owner", "--uid-owner", "999"] and rule[-1] == chain
    ]


def test_egress_apply_is_idempotent_with_numeric_uid(fake_iptables):
    for _ in range(2):
        proc = run_egress(fake_iptables)
        assert proc.returncode == 0, proc.stdout + proc.stderr

    assert len(hooks_for(fake_iptables, "iptables", "CB_EXP")) == 1
    assert len(hooks_for(fake_iptables, "ip6tables", "CB_EXP6")) == 1
    # the pre-existing rule of another source survives untouched
    assert FOREIGN_RULE in chain_state(fake_iptables)["OUTPUT"]

    rules4 = chain_state(fake_iptables)["CB_EXP"]
    cidrs = sb.read_egress_cidrs()
    assert rules4[: len(cidrs)] == [
        ["-d", cidr, "-p", "tcp", "--dport", "443", "-j", "ACCEPT"] for cidr in cidrs
    ]
    assert rules4[-1] == ["-j", "REJECT"]
    assert chain_state(fake_iptables, "ip6tables")["CB_EXP6"] == [["-j", "REJECT"]]

    check = run_egress(fake_iptables, "--check")
    assert check.returncode == 0, check.stdout + check.stderr


def test_egress_apply_repairs_duplicate_hooks(fake_iptables):
    proc = run_egress(fake_iptables)
    assert proc.returncode == 0, proc.stdout + proc.stderr

    state = chain_state(fake_iptables)
    hook = ["-m", "owner", "--uid-owner", "999", "-j", "CB_EXP"]
    state["OUTPUT"].insert(0, list(hook))
    (fake_iptables["state"] / "iptables.json").write_text(json.dumps(state))

    failed = run_egress(fake_iptables, "--check")
    assert failed.returncode == 1
    assert "FAIL ipv4 OUTPUT hook count 2" in failed.stdout

    repaired = run_egress(fake_iptables)
    assert repaired.returncode == 0, repaired.stdout + repaired.stderr
    assert len(hooks_for(fake_iptables)) == 1
    assert run_egress(fake_iptables, "--check").returncode == 0


# ------------------------------------------------------------------------ run/collect


def test_run_argv_reports_a_clean_exit():
    result = sb.run_argv([sys.executable, "-c", "pass"], 30)
    assert result["exit_code"] == 0
    assert result["timeout"] is False
    assert result["duration_s"] >= 0


def test_run_argv_kills_the_process_group_on_timeout():
    result = sb.run_argv(
        [sys.executable, "-c", "import time; time.sleep(60)"], 0.5
    )
    assert result["timeout"] is True
    assert result["exit_code"] == -9
    assert result["duration_s"] < 30


def test_run_uses_the_built_argv(tmp_path, monkeypatch):
    recorded = []

    class FakeProc:
        pid = 4242
        returncode = 7

        def wait(self, timeout=None):
            return self.returncode

    def fake_popen(argv, **kwargs):
        recorded.append(list(argv))
        return FakeProc()

    monkeypatch.setattr(sb.subprocess, "Popen", fake_popen)
    cfg = make_cfg(tmp_path)
    result = sb.run(cfg, 5)
    assert recorded == [sb.build_argv(cfg)]
    assert result["exit_code"] == 7
    assert result["timeout"] is False


class FakePriv:
    """Stand-in for the privileged runner of ``collect`` (no sudo in unit tests)."""

    def __init__(self, *, projects=True, rm_ok=True):
        self.projects = projects
        self.rm_ok = rm_ok
        self.calls = []

    def __call__(self, argv):
        argv = list(argv)
        self.calls.append(argv)
        rest = argv[2:]  # drop "sudo -n"
        if rest[:2] == ["test", "-d"]:
            return subprocess.CompletedProcess(argv, 0 if self.projects else 1)
        if rest[:2] == ["rm", "-rf"]:
            if self.rm_ok:
                shutil.rmtree(rest[2], ignore_errors=True)
                return subprocess.CompletedProcess(argv, 0)
            return subprocess.CompletedProcess(argv, 1)
        raise AssertionError(f"unexpected privileged command: {argv}")


class FakeTarPipe:
    """Stand-in for the sudo-tar | tar pipeline of ``collect``."""

    def __init__(self, *, producer_rc=0, consumer_rc=0, copy=True):
        self.producer_rc = producer_rc
        self.consumer_rc = consumer_rc
        self.copy = copy
        self.calls = []

    def __call__(self, producer, consumer):
        producer, consumer = list(producer), list(consumer)
        self.calls.append((producer, consumer))
        if self.producer_rc == 0 and self.consumer_rc == 0 and self.copy:
            source = Path(producer[producer.index("-C") + 1])
            target = Path(consumer[consumer.index("-C") + 1])
            shutil.copytree(source / "projects", target / "projects", dirs_exist_ok=True)
        return self.producer_rc, self.consumer_rc


def make_home(tmp_path):
    home = tmp_path / "home"
    project = home / ".claude" / "projects" / "-work"
    project.mkdir(parents=True)
    (project / "session.jsonl").write_text('{"message": "hi"}\n')
    (home / ".claude" / "settings.json").write_text("{}")
    return home


def test_collect_copies_sessions_with_sudo_tar_and_deletes_home_and_meta(tmp_path):
    home = make_home(tmp_path)
    meta = tmp_path / "meta"
    meta.mkdir()
    priv = FakePriv()
    pipe = FakeTarPipe()

    target = sb.collect(home, tmp_path / "logs", meta_dir=meta, priv=priv, pipe=pipe)

    assert target == tmp_path / "logs" / "opus"
    assert (target / "projects" / "-work" / "session.jsonl").read_text() == '{"message": "hi"}\n'

    # the privileged tar reads the exp-owned HOME; extraction never preserves ownership
    assert len(pipe.calls) == 1
    producer, consumer = pipe.calls[0]
    assert producer[:5] == ["sudo", "-n", "tar", "-C", str(home / ".claude")]
    assert producer[-2:] == ["-cf", "-"] or producer[-1] == "projects"
    assert "projects" in producer
    assert consumer[0] == "tar"
    assert consumer[consumer.index("-C") + 1] == str(target)
    assert "--no-same-owner" in consumer
    assert "--no-same-permissions" in consumer
    assert not any("chown" in call for call in priv.calls)

    verbs = [call[2:] for call in priv.calls]
    assert ["test", "-d", str(home / ".claude" / "projects")] in verbs
    assert ["rm", "-rf", str(home)] in verbs
    assert ["rm", "-rf", str(meta)] in verbs
    assert not home.exists()
    assert not meta.exists()


def test_collect_tolerates_a_home_without_sessions(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    meta = tmp_path / "meta"
    meta.mkdir()
    priv = FakePriv(projects=False)
    pipe = FakeTarPipe()

    target = sb.collect(home, tmp_path / "logs", meta_dir=meta, priv=priv, pipe=pipe)

    assert target.is_dir()
    assert pipe.calls == []
    assert ["rm", "-rf", str(home)] in [call[2:] for call in priv.calls]
    assert not home.exists()


def test_collect_deletes_home_even_if_copying_fails(tmp_path):
    home = make_home(tmp_path)
    meta = tmp_path / "meta"
    meta.mkdir()
    priv = FakePriv()
    pipe = FakeTarPipe(producer_rc=2)

    target = sb.collect(home, tmp_path / "logs", meta_dir=meta, priv=priv, pipe=pipe)

    assert target.is_dir()
    assert len(pipe.calls) == 1
    verbs = [call[2:] for call in priv.calls]
    assert ["rm", "-rf", str(home)] in verbs
    assert ["rm", "-rf", str(meta)] in verbs
    assert not home.exists()


def test_collect_treats_a_consumer_failure_as_a_copy_failure(tmp_path):
    home = make_home(tmp_path)
    meta = tmp_path / "meta"
    meta.mkdir()
    priv = FakePriv()
    pipe = FakeTarPipe(consumer_rc=2)

    target = sb.collect(home, tmp_path / "logs", meta_dir=meta, priv=priv, pipe=pipe)

    assert len(pipe.calls) == 1
    assert ["rm", "-rf", str(home)] in [call[2:] for call in priv.calls]
    assert not home.exists()


def test_collect_attempts_both_deletions_and_reports_failure(tmp_path):
    home = make_home(tmp_path)
    meta = tmp_path / "meta"
    meta.mkdir()
    priv = FakePriv(rm_ok=False)

    with pytest.raises(RuntimeError, match="rm -rf"):
        sb.collect(
            home, tmp_path / "logs", meta_dir=meta, priv=priv, pipe=FakeTarPipe()
        )

    verbs = [call[2:] for call in priv.calls]
    assert ["rm", "-rf", str(home)] in verbs
    assert ["rm", "-rf", str(meta)] in verbs


# ------------------------------------------------------------------------------- CLI


def test_cli_print_argv_is_safe_and_matches_the_config(tmp_path):
    run_dir = Path(tmp_path / "live" / "run-1").resolve()
    missing_token = tmp_path / "token-not-read"
    proc = subprocess.run(
        [
            sys.executable,
            str(OPUS_DIR / "opus_sandbox.py"),
            "--run-dir",
            str(run_dir),
            "--token-file",
            str(missing_token),
            "--timeout",
            "60",
            "--print-argv",
            "--",
            *SANDBOX_CMD,
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == ""
    assert proc.stdout.count("\n") == 1

    argv = shlex.split(proc.stdout)
    assert argv[:5] == ["sudo", "-n", "-u", "exp", "bwrap"]
    assert argv[-len(SANDBOX_CMD):] == SANDBOX_CMD

    pairs = binds(argv)
    assert ("--bind", str(run_dir / "work"), "/work") in pairs
    assert ("--bind", str(run_dir / "bus"), "/bus") in pairs
    assert ("--bind", "/var/tmp/cb-home/run-1", "/home/agent") in pairs
    assert ("--ro-bind", "/var/tmp/cb-meta/run-1/hosts", "/etc/hosts") in pairs
    assert ("--ro-bind", "/var/tmp/cb-meta/run-1/resolv.conf", "/etc/resolv.conf") in pairs
    assert ("--ro-bind", "/var/tmp/cb-meta/run-1/passwd", "/etc/passwd") in pairs
    assert ("--ro-bind", "/var/tmp/cb-meta/run-1/group", "/etc/group") in pairs
    assert ("--ro-bind", sb.DEFAULT_CLAUDE_DIR, "/opt/claude-code") in pairs

    env = dict(setenv_pairs(argv))
    assert env["HOME"] == "/home/agent"
    assert env["PATH"] == "/opt/claude-code/bin:/usr/bin:/bin"
    # the real token is never read or printed
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "<token>"
    assert TOKEN not in proc.stdout


def test_egress_check_runs_with_sudo():
    recorded = []

    def fake_priv(argv):
        recorded.append(list(argv))
        return subprocess.CompletedProcess(list(argv), 0)

    assert sb.egress_check_ok(priv=fake_priv) is True
    assert recorded == [["sudo", "-n", "/bin/bash", str(sb.EGRESS_SH), "--check"]]

    failing = lambda argv: subprocess.CompletedProcess(list(argv), 1)  # noqa: E731
    assert sb.egress_check_ok(priv=failing) is False

    def missing(argv):
        raise OSError("sudo is missing")

    assert sb.egress_check_ok(priv=missing) is False


def test_cli_runs_the_egress_check_through_the_privileged_runner(tmp_path, monkeypatch):
    recorded = []

    def fake_priv(argv):
        recorded.append(list(argv))
        return subprocess.CompletedProcess(list(argv), 3)  # not root / rules mismatch

    monkeypatch.setattr(sb, "_run_privileged", fake_priv)
    code = sb.main(
        [
            "--run-dir",
            str(tmp_path / "live" / "run-4"),
            "--token-file",
            str(token_file(tmp_path)),
            "--timeout",
            "5",
            "--",
            *SANDBOX_CMD,
        ]
    )
    assert code == 3
    assert recorded[0] == ["sudo", "-n", "/bin/bash", str(sb.EGRESS_SH), "--check"]


def test_cli_refuses_to_run_when_egress_check_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(sb, "egress_check_ok", lambda: False)
    run_dir = tmp_path / "live" / "run-2"
    code = sb.main(
        [
            "--run-dir",
            str(run_dir),
            "--token-file",
            str(token_file(tmp_path)),
            "--timeout",
            "5",
            "--",
            *SANDBOX_CMD,
        ]
    )
    assert code == 3
    assert not (run_dir / "logs" / "run.json").exists()


def test_cli_requires_a_token_file_and_a_command(tmp_path):
    run_dir = tmp_path / "live" / "run-3"
    assert sb.main(["--run-dir", str(run_dir), "--timeout", "5", "--", *SANDBOX_CMD]) == 2
    assert sb.main(["--run-dir", str(run_dir), "--timeout", "5"]) == 2
