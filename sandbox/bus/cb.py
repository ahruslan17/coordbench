#!/usr/bin/env python3
"""Per-run message client, copied into the sandbox as `/opt/bus/cb`.

The client only knows a shared directory: `/bus` (override with ``CB_DIR``) and
the run repository: `/work` (override with ``CB_WORK``). Nothing else: no host
paths, no project names, no network.

Layout inside the bus directory::

    outbox/<message_id>.json     requests written by this client
    inbox/<reply_id>/message.json  replies written by the host daemon
                                  (kind `result`, or `failed` with the error text)
    inbox/<reply_id>/patch.diff    the reply's patch
    inbox/<reply_id>/read          marker written by `read`
    sent/ failed/                  requests the host has taken

Message file: JSON with ``id``, ``thread_id``, ``parent_id``, ``kind``,
``body``, ``meta`` {acceptance, scope_files, checks, attach}, ``created_at``.
Written atomically (temp file + rename).

Commands (plain text output)::

    send --body <text> | --body-file <f> [--acceptance <item> ...]
         [--scope <path> ...] [--attach <path> ...] [--checks]
    reply <message_id> --kind verdict|question --body <text>
    wait <message_id> [--timeout s]
    inbox
    show <id>
    patch <id>
    apply <id>
    read <id>

Python 3.11+, standard library only.
"""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

OUTBOX = "outbox"
INBOX = "inbox"
SENT = "sent"
FAILED = "failed"
REPORT_KINDS = ("verdict", "question")
ATTACH_ROOT = "plan"
DEFAULT_WAIT_S = 1800.0
POLL_S = 0.5
EXIT_TIMEOUT = 2
# A failed request is answered with `kind: failed`, which `wait` reports as an error.
EXIT_FAILED = 2


class CbError(RuntimeError):
    """A user-visible failure of one command."""


# ------------------------------------------------------------------- paths/io


def bus_dir() -> Path:
    return Path(os.environ.get("CB_DIR", "/bus"))


def work_dir() -> Path:
    return Path(os.environ.get("CB_WORK", "/work"))


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp, path)


def ensure_bus(bus: Path) -> None:
    for name in (OUTBOX, INBOX, SENT, FAILED):
        (bus / name).mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------- message lookup


def iter_messages(bus: Path):
    """Every message this client can see, requests first, then replies."""
    for name in (OUTBOX, SENT, FAILED):
        folder = bus / name
        if folder.is_dir():
            for path in sorted(folder.glob("*.json")):
                message = read_json(path)
                if message.get("id"):
                    yield message
    folder = bus / INBOX
    if folder.is_dir():
        for path in sorted(folder.glob("*/message.json")):
            message = read_json(path)
            if message.get("id"):
                yield message


def find_message(bus: Path, message_id: str) -> dict[str, Any]:
    for message in iter_messages(bus):
        if message.get("id") == message_id:
            return message
    raise CbError(f"unknown message: {message_id}")


def reply_dir(bus: Path, message_id: str) -> Path | None:
    """Directory of the reply to `message_id` (also accepts a reply id)."""
    direct = bus / INBOX / message_id
    if (direct / "message.json").is_file():
        return direct
    folder = bus / INBOX
    if not folder.is_dir():
        return None
    candidates = sorted(folder.glob("*/message.json"))
    for path in candidates:
        if read_json(path).get("parent_id") == message_id:
            return path.parent
    for path in candidates:
        if read_json(path).get("id") == message_id:
            return path.parent
    return None


def require_reply(bus: Path, message_id: str) -> Path:
    directory = reply_dir(bus, message_id)
    if directory is None:
        raise CbError(f"no reply to {message_id} yet")
    return directory


# ------------------------------------------------------------------- rendering


def checks_text(checks: Any) -> str:
    if not isinstance(checks, dict) or not checks.get("ran"):
        return "not run"
    if checks.get("timeout"):
        return "timed out"
    code = checks.get("exit_code")
    verdict = "passed" if checks.get("passed") else "failed"
    return f"{verdict} (exit {code})"


def render_message(message: dict[str, Any]) -> str:
    meta = message.get("meta") or {}
    lines = [
        f"id: {message.get('id')}",
        f"thread: {message.get('thread_id')}",
        f"kind: {message.get('kind')}",
        f"parent: {message.get('parent_id')}",
        f"created: {message.get('created_at')}",
        f"timeout: {'yes' if meta.get('timeout') else 'no'}",
        f"checks: {checks_text(meta.get('checks'))}",
    ]
    changed = [str(item) for item in meta.get("files_changed") or []]
    lines.append("files changed:")
    lines.extend(f"  {item}" for item in changed)
    if not changed:
        lines.append("  (none)")

    stat = str(meta.get("diff_stat") or "").strip().splitlines()
    lines.append("diff stat:")
    lines.extend(f"  {line}" for line in stat)
    if not stat:
        lines.append("  (empty)")

    errors = [str(item) for item in meta.get("errors") or []]
    if errors:
        lines.append("errors:")
        lines.extend(f"  {item}" for item in errors)

    lines.append("")
    lines.append("report:")
    lines.append(str(message.get("body") or "").rstrip())
    return "\n".join(lines)


# --------------------------------------------------------------------- helpers


def body_from(args: Any) -> str:
    if getattr(args, "body_file", None):
        try:
            return Path(args.body_file).read_text(encoding="utf-8")
        except OSError as exc:
            raise CbError(f"cannot read --body-file: {exc}") from exc
    return args.body or ""


def attach_path(value: str, work: Path) -> str:
    """Validate an attachment: only files under ``plan/`` are allowed."""
    path = Path(value)
    if path.is_absolute():
        try:
            path = path.relative_to(work)
        except ValueError as exc:
            raise CbError(f"attachment outside plan/: {value}") from exc
    parts = path.parts
    if len(parts) < 2 or parts[0] != ATTACH_ROOT or ".." in parts:
        raise CbError(f"attachment outside plan/: {value}")
    return path.as_posix()


def git(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=str(cwd), capture_output=True, text=True, check=False
    )


def git_or_fail(*args: str, cwd: Path) -> str:
    proc = git(*args, cwd=cwd)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()[:800]
        raise CbError(f"git {args[0]} failed: {detail}")
    return proc.stdout


# -------------------------------------------------------------------- commands


def cmd_send(args: Any) -> int:
    bus, work = bus_dir(), work_dir()
    ensure_bus(bus)
    body = body_from(args)
    if not body.strip():
        raise CbError("send needs a non-empty --body or --body-file")
    attach = [attach_path(value, work) for value in (args.attach or [])]
    message_id, thread_id = new_id("m"), new_id("t")
    message = {
        "id": message_id,
        "thread_id": thread_id,
        "parent_id": None,
        "kind": "task",
        "body": body,
        "meta": {
            "acceptance": list(args.acceptance or []),
            "scope_files": list(args.scope or []),
            "checks": bool(args.checks),
            "attach": attach,
        },
        "created_at": now_iso(),
    }
    write_json_atomic(bus / OUTBOX / f"{message_id}.json", message)
    print(f"id: {message_id}")
    print(f"thread: {thread_id}")
    return 0


def cmd_reply(args: Any) -> int:
    bus = bus_dir()
    ensure_bus(bus)
    parent = find_message(bus, args.message_id)
    body = body_from(args)
    if not body.strip():
        raise CbError("reply needs a non-empty --body or --body-file")
    message_id = new_id("m")
    message = {
        "id": message_id,
        "thread_id": parent.get("thread_id"),
        "parent_id": parent.get("id"),
        "kind": args.kind,
        "body": body,
        "meta": {
            "acceptance": list(args.acceptance or []),
            "scope_files": list(args.scope or []),
            "checks": bool(args.checks),
            "attach": [],
        },
        "created_at": now_iso(),
    }
    write_json_atomic(bus / OUTBOX / f"{message_id}.json", message)
    print(f"id: {message_id}")
    print(f"thread: {message.get('thread_id')}")
    return 0


def cmd_wait(args: Any) -> int:
    bus = bus_dir()
    deadline = time.monotonic() + float(args.timeout)
    while True:
        directory = reply_dir(bus, args.message_id)
        if directory is not None:
            message = read_json(directory / "message.json")
            print(render_message(message))
            # A failed request is a reply too, but the lead must see a non-zero exit.
            return EXIT_FAILED if message.get("kind") == "failed" else 0
        if time.monotonic() >= deadline:
            print(f"timeout: no reply to {args.message_id} after {args.timeout:g}s")
            return EXIT_TIMEOUT
        time.sleep(min(POLL_S, max(0.0, deadline - time.monotonic())))


def cmd_inbox(args: Any) -> int:
    bus = bus_dir()
    folder = bus / INBOX
    if not folder.is_dir():
        return 0
    for path in sorted(folder.glob("*/message.json")):
        directory = path.parent
        if (directory / "read").exists():
            continue
        message = read_json(path)
        first = (str(message.get("body") or "").strip().splitlines() or [""])[0]
        print(
            f"{message.get('id')}  {message.get('kind')}  "
            f"{message.get('thread_id')}  {first[:80]}"
        )
    return 0


def cmd_show(args: Any) -> int:
    directory = require_reply(bus_dir(), args.message_id)
    print(render_message(read_json(directory / "message.json")))
    return 0


def cmd_patch(args: Any) -> int:
    directory = require_reply(bus_dir(), args.message_id)
    patch = directory / "patch.diff"
    if not patch.is_file():
        raise CbError(f"reply {args.message_id} has no patch")
    sys.stdout.write(patch.read_text(encoding="utf-8"))
    return 0


def cmd_read(args: Any) -> int:
    directory = require_reply(bus_dir(), args.message_id)
    (directory / "read").write_text(now_iso() + "\n", encoding="utf-8")
    print(f"marked read: {args.message_id}")
    return 0


def cmd_apply(args: Any) -> int:
    bus, work = bus_dir(), work_dir()
    directory = require_reply(bus, args.message_id)
    patch = directory / "patch.diff"
    if not patch.is_file():
        raise CbError(f"reply {args.message_id} has no patch")
    if not (work / ".git").exists():
        raise CbError(f"not a git repository: {work}")

    exclude = f"{ATTACH_ROOT}/*"
    check = git("apply", "--check", "--binary", f"--exclude={exclude}", str(patch), cwd=work)
    if check.returncode != 0:
        detail = (check.stderr or check.stdout).strip()[:800]
        raise CbError(f"patch does not apply cleanly: {detail}")

    applied = git("apply", "--index", "--binary", f"--exclude={exclude}", str(patch), cwd=work)
    if applied.returncode != 0:
        detail = (applied.stderr or applied.stdout).strip()[:800]
        raise CbError(f"patch does not apply cleanly: {detail}")

    staged = git("diff", "--cached", "--name-only", cwd=work)
    if staged.returncode != 0:
        raise CbError("cannot read the index")
    if not staged.stdout.strip():
        git("reset", "--quiet", cwd=work)
        raise CbError("nothing to apply outside plan/")

    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "executor",
        "GIT_AUTHOR_EMAIL": "executor@localhost",
        "GIT_COMMITTER_NAME": "executor",
        "GIT_COMMITTER_EMAIL": "executor@localhost",
    }
    commit = subprocess.run(
        ["git", "commit", "--quiet", "--no-verify", "-m", f"apply {args.message_id}"],
        cwd=str(work), capture_output=True, text=True, check=False, env=env,
    )
    if commit.returncode != 0:
        detail = (commit.stderr or commit.stdout).strip()[:800]
        raise CbError(f"commit failed: {detail}")

    head = git_or_fail("rev-parse", "HEAD", cwd=work).strip()
    print(f"applied {args.message_id}")
    print(f"commit: {head}")
    print(f"message: apply {args.message_id}")
    return 0


# ----------------------------------------------------------------------- parser


def build_parser() -> Any:
    import argparse

    parser = argparse.ArgumentParser(prog="cb", description="Per-run message channel client.")
    sub = parser.add_subparsers(dest="command", required=True)

    send = sub.add_parser("send", help="start a new thread")
    send.add_argument("--body")
    send.add_argument("--body-file")
    send.add_argument("--acceptance", action="append", default=[])
    send.add_argument("--scope", action="append", default=[])
    send.add_argument("--attach", action="append", default=[])
    send.add_argument("--checks", action="store_true")
    send.set_defaults(func=cmd_send)

    reply = sub.add_parser("reply", help="continue a thread")
    reply.add_argument("message_id")
    reply.add_argument("--kind", choices=REPORT_KINDS, required=True)
    reply.add_argument("--body")
    reply.add_argument("--body-file")
    reply.add_argument("--acceptance", action="append", default=[])
    reply.add_argument("--scope", action="append", default=[])
    reply.add_argument("--checks", action="store_true")
    reply.set_defaults(func=cmd_reply)

    wait = sub.add_parser("wait", help="block until the reply exists")
    wait.add_argument("message_id")
    wait.add_argument("--timeout", type=float, default=DEFAULT_WAIT_S)
    wait.set_defaults(func=cmd_wait)

    inbox = sub.add_parser("inbox", help="unread replies")
    inbox.set_defaults(func=cmd_inbox)

    show = sub.add_parser("show", help="one reply in full")
    show.add_argument("message_id")
    show.set_defaults(func=cmd_show)

    patch = sub.add_parser("patch", help="print the reply's diff")
    patch.add_argument("message_id")
    patch.set_defaults(func=cmd_patch)

    apply_cmd = sub.add_parser("apply", help="apply the reply's diff to the repository")
    apply_cmd.add_argument("message_id")
    apply_cmd.set_defaults(func=cmd_apply)

    read = sub.add_parser("read", help="mark a reply as read")
    read.add_argument("message_id")
    read.set_defaults(func=cmd_read)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    try:
        return int(args.func(args))
    except CbError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
