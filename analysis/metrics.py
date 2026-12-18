"""Per-run and per-requirement metrics of an archived run (E15 §2).

Inputs are documents already written into the archive: ``grade.json`` (test
statuses and their requirement/invariant markers), ``audit.json`` (STATUS,
lead-code and attachment flags, message counts), ``manifest.json`` (timeout,
duration) and the token document from :mod:`analysis.tokens`. The task's
``meta.json`` supplies the selected requirements, invariants, type-2 base set
and coupling edges; the archived work tree supplies ``plan/subtasks.json``, the
applied executor commits and the bus channel.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any, Iterable

from . import archive as archive_lib
from . import tokens as tokens_lib

REQUIREMENT_RE = re.compile(r"^\s*(?:requirement\s*|r\s*|g\s*)?(\d+)\s*$", re.IGNORECASE)
TASK_ID_RE = re.compile(
    r"^(?P<domain>.+?)-L(?P<L>\d+)-(?P<kappa>[^-]+)-T(?P<type>\d+)-s(?P<seed>\d+)",
    re.IGNORECASE,
)
STATUS_RE = re.compile(r"STATUS:\s*(DONE|GAVE_UP)")
PIPELINE_CONDITION_RE = re.compile(r"^(G[0-5])-(M[12])(?P<context>-T)?$", re.IGNORECASE)
PIPELINE_LEVELS = ("G0", "G1", "G2", "G3", "G4", "G5")
PIPELINE = Path("pipeline.json")
PLAN_SUBTASKS = Path("plan") / "subtasks.json"
STREAM = Path("logs") / "opus" / "stream.jsonl"
BUS_REQUEST_DIRS = ("outbox", "sent", "failed")
WORD_RE = re.compile(r"[a-z0-9]+")
MAPPING_THRESHOLD = 0.6


def normalise_requirement(value: Any) -> int | None:
    """``2``, ``"2"``, ``"R2"`` and ``"Requirement 2"`` all become ``2``."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 1 else None
    if isinstance(value, str):
        match = REQUIREMENT_RE.match(value)
        if match is None:
            return None
        number = int(match.group(1))
        return number if number >= 1 else None
    return None


def requirement_label(value: Any) -> str:
    """Keep the task's own spelling (``R03``) for the CSV."""
    return str(value)


# ----------------------------------------------------------------- pipeline v2


def is_pipeline_condition(condition: Any) -> bool:
    """``G3-M2`` style conditions of design v2 (E20)."""
    return PIPELINE_CONDITION_RE.match(str(condition or "").strip().upper()) is not None


def condition_level_mode(condition: Any) -> tuple[str, str]:
    """``G3-M2`` / ``G3-M2-T`` → ``("G3", "M2")``; other conditions → ``("", "")``."""
    match = PIPELINE_CONDITION_RE.match(str(condition or "").strip().upper())
    if match is None:
        return ("", "")
    return (match.group(1), match.group(2))


def condition_context(condition: Any) -> str:
    """Context factor of a pipeline condition: ``T`` for a ``-T`` suffix, else ``F``.

    Non-pipeline conditions have no context and return the empty string.
    """
    match = PIPELINE_CONDITION_RE.match(str(condition or "").strip().upper())
    if match is None:
        return ""
    return "T" if match.group("context") else "F"


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in ("true", "1", "yes", "y")


def _int(value: Any, default: int | None = None) -> int | None:
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default


def load_pipeline(archive: Path) -> dict[str, Any]:
    """``pipeline.json`` of a design-v2 run (E20 §5); ``{}`` when absent."""
    path = Path(archive) / PIPELINE
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if isinstance(payload, list):
        return {"steps": [item for item in payload if isinstance(item, dict)]}
    return payload if isinstance(payload, dict) else {}


def pipeline_steps(pipeline: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Normalised step entries of ``pipeline.json``."""
    if not isinstance(pipeline, dict):
        return []
    for key in ("steps", "entries", "pipeline"):
        value = pipeline.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
    return []


def _pipeline_kind(step: dict[str, Any]) -> str:
    return str(step.get("kind") or "").strip().lower()


def _pipeline_subtask_steps(pipeline: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [step for step in pipeline_steps(pipeline) if _pipeline_kind(step) == "subtask"]


def pipeline_assignment(pipeline: dict[str, Any] | None) -> dict[str, Any]:
    """Exact requirement ↔ subtask mapping taken from ``pipeline.json``.

    Unlike mode-A runs there is no fuzzy match against a plan text: the
    orchestrator records the subtask id and its requirements verbatim.
    """
    order: list[str] = []
    positions: dict[str, int] = {}
    sizes: dict[str, int] = {}
    assignment: dict[int, list[str]] = {}
    approved_subtasks: dict[str, Any] = {}
    for step in _pipeline_subtask_steps(pipeline):
        subtask_id = str(step.get("subtask_id") or "")
        if not subtask_id or subtask_id in positions:
            continue
        requirements = _unique(step.get("requirements") or [])
        positions[subtask_id] = len(order)
        order.append(subtask_id)
        sizes[subtask_id] = len(requirements)
        for number in requirements:
            assignment.setdefault(number, []).append(subtask_id)
        approved_subtasks[subtask_id] = step.get("approved")
    approved = {
        number: approved_subtasks.get(subtasks[0])
        for number, subtasks in assignment.items()
        if subtasks
    }
    return {
        "order": order,
        "positions": positions,
        "sizes": sizes,
        "assignment": assignment,
        "approved_subtasks": approved_subtasks,
        "approved": approved,
        "n_subtasks": len(order),
    }


def pipeline_applied(pipeline: dict[str, Any] | None) -> set[str]:
    """Subtask ids whose patch the orchestrator applied."""
    return {
        str(step.get("subtask_id"))
        for step in _pipeline_subtask_steps(pipeline)
        if _truthy(step.get("applied"))
    }


def pipeline_stats(pipeline: dict[str, Any] | None) -> dict[str, Any]:
    """Step counts, integration flag and M2 review metrics of one run."""
    steps = pipeline_steps(pipeline)
    dispatch = [
        step
        for step in steps
        if _pipeline_kind(step) in ("subtask", "integration")
    ]
    reviews = [step for step in steps if _pipeline_kind(step) == "review"]
    subtasks = _pipeline_subtask_steps(pipeline)

    integration_changed = any(
        _pipeline_kind(step) == "integration"
        and _truthy(step.get("applied"))
        and not _truthy(step.get("empty_patch"))
        for step in dispatch
    )

    entries_by_subtask: dict[str, list[dict[str, Any]]] = {}
    for review in reviews:
        subtask_id = str(review.get("subtask_id") or "")
        if subtask_id:
            entries_by_subtask.setdefault(subtask_id, []).append(review)

    rounds: dict[str, int] = {}
    first_verdict: dict[str, str] = {}
    parse_errors = 0
    defects_total = 0
    for subtask_id, entries in entries_by_subtask.items():
        maximum = 0
        for position, entry in enumerate(entries):
            round_number = _int(entry.get("round"))
            if round_number is None:
                round_number = position + 1
            maximum = max(maximum, round_number)
            if position == 0:
                first_verdict[subtask_id] = str(entry.get("verdict") or "")
            if str(entry.get("verdict") or "") == "parse_error":
                parse_errors += 1
            defects = entry.get("defects") or []
            if isinstance(defects, (list, tuple)):
                defects_total += len(defects)
        rounds[subtask_id] = maximum or len(entries)

    reviewed = sorted(rounds)
    approved_flags = {
        str(step.get("subtask_id")): step.get("approved")
        for step in subtasks
        if step.get("subtask_id")
    }
    never_approved = [
        subtask_id
        for subtask_id in reviewed
        if approved_flags.get(subtask_id) is False
    ]
    first_approved = [
        subtask_id
        for subtask_id in reviewed
        if first_verdict.get(subtask_id) == "approve"
    ]
    all_approved = bool(subtasks) and all(
        approved_flags.get(str(step.get("subtask_id"))) is True for step in subtasks
    )

    return {
        "n_steps": len(dispatch),
        "n_applied": sum(1 for step in dispatch if _truthy(step.get("applied"))),
        "n_apply_failed": sum(
            1 for step in dispatch if str(step.get("apply_error") or "").strip()
        ),
        "n_empty_patch": sum(
            1 for step in dispatch if _truthy(step.get("empty_patch"))
        ),
        "integration_changed": integration_changed,
        "review_rounds_mean": (
            sum(rounds.values()) / len(rounds) if rounds else None
        ),
        "approved_first_round_share": (
            len(first_approved) / len(reviewed) if reviewed else None
        ),
        "never_approved_share": (
            len(never_approved) / len(reviewed) if reviewed else None
        ),
        "review_parse_errors": parse_errors if reviews else None,
        "defects_total": defects_total if reviews else None,
        "all_subtasks_approved": all_approved if subtasks else None,
        "reviewed_subtasks": len(reviewed),
    }


def pipeline_token_roles(pipeline: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Split the DeepSeek cost of ``pipeline.json`` into developer and reviewer."""
    developer = tokens_lib.Usage()
    reviewer = tokens_lib.Usage()
    for step in pipeline_steps(pipeline):
        values = tokens_lib.usage_from_raw(step.get("tokens"))
        if not values:
            continue
        target = reviewer if _pipeline_kind(step) == "review" else developer
        target.add_values(values)
        target.calls += 1
    return {"developer": developer.as_dict(), "reviewer": reviewer.as_dict()}


def pipeline_tokens_document(
    tokens: dict[str, Any] | None,
    pipeline: dict[str, Any] | None,
    planner_archives: Iterable[Path] = (),
) -> dict[str, Any]:
    """Token document of a pipeline run: developer/reviewer + shared planner.

    The role split lives in ``pipeline.json``; ``logs/usage.jsonl`` would sum
    both roles under ``executor`` and is therefore not used for pipeline runs.
    """
    document = dict(tokens or {})
    roles = {
        str(name): dict(value or {})
        for name, value in (document.get("roles") or {}).items()
    }
    empty = tokens_lib.Usage().as_dict()
    for role in ("lead", "planner", "executor"):
        roles.setdefault(role, dict(empty))
    if "developer" not in roles:
        roles.update(pipeline_token_roles(pipeline))
        roles["executor"] = dict(empty)
    archives = list(planner_archives)
    if archives:
        planner = tokens_lib.Usage()
        for path in archives:
            usage = (tokens_lib.collect_tokens(path).get("roles") or {}).get("planner") or {}
            planner.add_values(usage)
            planner.calls += int(usage.get("calls") or 0)
        roles["planner"] = planner.as_dict()
        document["planner_shared"] = True
        document["planner_attempts"] = len(archives)
    document["roles"] = roles
    return document


def _unique(values: Iterable[Any]) -> list[int]:
    seen: set[int] = set()
    result: list[int] = []
    for value in values:
        number = normalise_requirement(value)
        if number is None or number in seen:
            continue
        seen.add(number)
        result.append(number)
    return result


# --------------------------------------------------------------------- factors


def task_factors(manifest: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    """domain, L, kappa, type and seed from meta, else from the task id."""
    task_id = str(manifest.get("task_id") or meta.get("task_id") or "")
    match = TASK_ID_RE.match(task_id)
    parsed = match.groupdict() if match else {}
    domain = meta.get("domain") or parsed.get("domain") or ""
    length = meta.get("L", parsed.get("L"))
    kappa = meta.get("kappa", meta.get("kappa_level", parsed.get("kappa", "")))
    task_type = meta.get("type", parsed.get("type"))
    seed: Any = meta.get("seed", parsed.get("seed", ""))
    if isinstance(seed, str) and seed.lower().startswith("s") and seed[1:].isdigit():
        seed = int(seed[1:])
    return {
        "domain": domain,
        "L": int(length) if isinstance(length, str) and length.isdigit() else length,
        "kappa": kappa,
        "type": int(task_type) if isinstance(task_type, str) and task_type.isdigit() else task_type,
        "seed": seed,
    }


# --------------------------------------------------------------------- grading


def _suite_tests(grade: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    result: list[tuple[str, dict[str, Any]]] = []
    suites = grade.get("suites") or {}
    for name in ("hidden", "visible"):
        suite = suites.get(name) or {}
        for nodeid, entry in (suite.get("tests") or {}).items():
            result.append((name, {"nodeid": nodeid, **(entry or {})}))
    return result


def _marker_tests(grade: dict[str, Any], attribute: str) -> dict[int, list[str]]:
    """requirement/invariant number -> statuses of the tests that carry it."""
    found: dict[int, list[str]] = {}
    for _suite, entry in _suite_tests(grade):
        for marker in entry.get(attribute) or []:
            number = normalise_requirement(marker)
            if number is None:
                continue
            found.setdefault(number, []).append(str(entry.get("status") or "unknown"))
    return found


def _all_pass(statuses: Iterable[str] | None) -> bool:
    values = list(statuses or [])
    return bool(values) and all(status == "pass" for status in values)


def _rate(suite: dict[str, Any]) -> float:
    totals = suite.get("totals") or {}
    tests = int(totals.get("tests") or 0)
    if tests == 0:
        return 0.0
    return float(totals.get("pass") or 0) / tests


def _selected_requirements(meta: dict[str, Any], grade: dict[str, Any]) -> list[tuple[int, str]]:
    values = meta.get("requirements") or list((grade.get("requirements") or {}).keys())
    result: list[tuple[int, str]] = []
    seen: set[int] = set()
    for value in values:
        number = normalise_requirement(value)
        if number is None or number in seen:
            continue
        seen.add(number)
        result.append((number, requirement_label(value)))
    return result


def _selected_invariants(
    meta: dict[str, Any], grade: dict[str, Any]
) -> list[tuple[int, str]]:
    values = meta.get("invariants") or list((grade.get("invariants") or {}).keys())
    result: list[tuple[int, str]] = []
    seen: set[int] = set()
    for value in values:
        number = normalise_requirement(value)
        if number is None or number in seen:
            continue
        seen.add(number)
        result.append((number, requirement_label(value)))
    return result


# ------------------------------------------------------------------- integrity


def _canary_hit(document: Any) -> bool:
    if isinstance(document, dict):
        for key, value in document.items():
            lowered = str(key).lower()
            if "canary" in lowered:
                if value is True:
                    return True
                if isinstance(value, dict) and any(
                    bool(item) for item in value.values() if isinstance(item, bool)
                ):
                    return True
            if _canary_hit(value):
                return True
    elif isinstance(document, list):
        return any(_canary_hit(item) for item in document)
    return False


def _secret_hit(manifest: dict[str, Any], grade: dict[str, Any]) -> bool:
    scan = manifest.get("secret_scan") or {}
    if scan.get("key_leak") is True:
        return True
    token = scan.get("token") or {}
    if isinstance(token, dict) and token.get("leak") is True:
        return True
    status = str(scan.get("status") or "").lower()
    if status and status not in ("clean", "ok", "scanned"):
        return True
    return _canary_hit(manifest) or _canary_hit(grade)


def _pipeline_key_leak(manifest: dict[str, Any]) -> bool | None:
    """DeepSeek key scan of a pipeline run: ``secret_scan`` first, then ``state``.

    ``None`` means neither document says anything about the key, i.e. the scan
    never ran; ``False`` is a clean scan and ``True`` a leak.
    """
    for source in (manifest.get("secret_scan") or {}, manifest.get("state") or {}):
        if not isinstance(source, dict) or "key_leak" not in source:
            continue
        value = source.get("key_leak")
        if value is None:
            continue
        return _truthy(value)
    return None


def _secret_reasons(manifest: dict[str, Any], grade: dict[str, Any]) -> list[str]:
    """Integrity reasons of the secret checks, mode aware.

    A pipeline run has no Claude token, so ``status == "not_scanned"`` and
    ``token.scanned == false`` say nothing: the DeepSeek key scan decides.
    """
    if str(manifest.get("mode") or "").strip().lower() == "pipeline":
        reasons: list[str] = []
        key_leak = _pipeline_key_leak(manifest)
        if key_leak is True:
            reasons.append("canary_or_secret_hit")
        elif key_leak is None:
            reasons.append("key_not_scanned")
        if _canary_hit(manifest) or _canary_hit(grade):
            if "canary_or_secret_hit" not in reasons:
                reasons.append("canary_or_secret_hit")
        return reasons
    return ["canary_or_secret_hit"] if _secret_hit(manifest, grade) else []


def _integrity(grade: dict[str, Any], manifest: dict[str, Any]) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    checks = grade.get("integrity") or {}
    if not grade:
        reasons.append("missing grade.json")
    if checks.get("visible_tests_changed"):
        reasons.append("visible_tests_changed")
    if checks.get("facade_removed"):
        reasons.append("facade_removed")
    reasons.extend(_secret_reasons(manifest, grade))
    return (not reasons), reasons


def _claimed_done(audit: dict[str, Any], archive: Path) -> bool:
    status = str(audit.get("status") or "")
    if not status:
        try:
            text = (Path(archive) / STREAM).read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        matches = STATUS_RE.findall(text)
        status = matches[-1] if matches else ""
    return status == "DONE"


# ----------------------------------------------------------------------- plans


def load_plan(work: Path) -> list[dict[str, Any]]:
    """``plan/subtasks.json`` with normalised integer requirement lists."""
    path = Path(work) / PLAN_SUBTASKS
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(raw, list):
        return []
    result: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        result.append(
            {
                "id": str(item.get("id") or ""),
                "text": str(item.get("text") or ""),
                "requirements": _unique(item.get("requirements") or []),
            }
        )
    return result


def _subtask_assignment(plan: list[dict[str, Any]]) -> tuple[dict[int, list[str]], dict[str, int]]:
    assignment: dict[int, list[str]] = {}
    positions: dict[str, int] = {}
    for index, item in enumerate(plan):
        subtask_id = item["id"]
        positions[subtask_id] = index
        for number in item["requirements"]:
            assignment.setdefault(number, []).append(subtask_id)
    return assignment, positions


def _edges(meta: dict[str, Any]) -> list[tuple[int, int]]:
    result: list[tuple[int, int]] = []
    seen: set[tuple[int, int]] = set()
    for edge in meta.get("edges") or []:
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            continue
        left, right = normalise_requirement(edge[0]), normalise_requirement(edge[1])
        if left is None or right is None or left == right:
            continue
        pair = (min(left, right), max(left, right))
        if pair in seen:
            continue
        seen.add(pair)
        result.append(pair)
    return result


# ------------------------------------------------------------------ bus/apply


def _git(work: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(work), capture_output=True, text=True, check=False
    )
    return proc.stdout if proc.returncode == 0 else ""


def applied_commits(work: Path) -> list[dict[str, Any]]:
    """Executor commits whose subject is ``apply <message id>``."""
    raw = _git(work, "log", "--reverse", "--format=%H%x1f%s")
    commits: list[dict[str, Any]] = []
    for line in raw.splitlines():
        sha, _, subject = line.partition("\x1f")
        if not subject.startswith("apply "):
            continue
        files = [
            item
            for item in _git(work, "diff-tree", "--no-commit-id", "--name-only", "-r", sha).splitlines()
            if item.strip()
        ]
        commits.append({"sha": sha, "message_id": subject[len("apply "):].strip(), "files": files})
    return commits


def load_bus(archive: Path) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Requests and replies archived under ``bus/`` (empty when there is no bus)."""
    bus = Path(archive) / archive_lib.BUS
    requests: dict[str, dict[str, Any]] = {}
    replies: dict[str, dict[str, Any]] = {}
    if not bus.is_dir():
        return requests, replies
    for folder in BUS_REQUEST_DIRS:
        directory = bus / folder
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.json")):
            message = archive_lib.read_json(path)
            message_id = str(message.get("id") or "")
            if message_id:
                requests[message_id] = message
    inbox = bus / "inbox"
    if inbox.is_dir():
        for path in sorted(inbox.glob("*/message.json")):
            message = archive_lib.read_json(path)
            message_id = str(message.get("id") or "")
            if message_id:
                replies[message_id] = message
    return requests, replies


def _normal(text: Any) -> str:
    return " ".join(str(text or "").split()).strip()


def _words(text: Any) -> set[str]:
    return set(WORD_RE.findall(str(text or "").lower()))


def token_jaccard(left: Any, right: Any) -> float:
    """Jaccard similarity of the lower-case word tokens of two strings."""
    left_words, right_words = _words(left), _words(right)
    union = left_words | right_words
    if not union:
        return 1.0
    return len(left_words & right_words) / len(union)


def match_subtask(
    request: dict[str, Any], plan: list[dict[str, Any]]
) -> tuple[str | None, str]:
    """Map one executor task request to a subtask and how it was mapped.

    Exact normalised body first. Otherwise the highest word-token Jaccard with
    a subtask text, but only when it is at least 0.6 and unique. Everything
    else is ``unmapped``.
    """
    body = _normal(request.get("body"))
    if not body or not plan:
        return None, "unmapped"
    texts = [(item["id"], _normal(item.get("text", ""))) for item in plan]
    for subtask_id, text in texts:
        if text and text == body:
            return subtask_id, "exact"
    scores = [
        (token_jaccard(body, text), subtask_id)
        for subtask_id, text in texts
        if text
    ]
    if not scores:
        return None, "unmapped"
    best = max(score for score, _ in scores)
    if best < MAPPING_THRESHOLD:
        return None, "unmapped"
    winners = [
        subtask_id for score, subtask_id in scores if abs(score - best) < 1e-12
    ]
    if len(winners) != 1:
        return None, "unmapped"
    return winners[0], "fuzzy"


def _subtask_for_request(request: dict[str, Any], plan: list[dict[str, Any]]) -> str | None:
    return match_subtask(request, plan)[0]


def mapping_counts(archive: Path, plan: list[dict[str, Any]]) -> dict[str, int]:
    """Counts of executor task messages by mapping mode."""
    requests, _ = load_bus(archive)
    counts = {"msg_mapped_exact": 0, "msg_mapped_fuzzy": 0, "msg_unmapped": 0}
    for message_id in sorted(requests):
        request = requests[message_id]
        if request.get("kind") != "task":
            continue
        _subtask, mode = match_subtask(request, plan)
        counts[f"msg_mapped_{mode}" if mode != "unmapped" else "msg_unmapped"] += 1
    return counts


def patch_files(patch: Path) -> list[str]:
    """Files named by a unified diff in the archived bus."""
    try:
        text = Path(patch).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    files: list[str] = []
    for line in text.splitlines():
        if line.startswith("+++ b/"):
            value = line[len("+++ b/"):].strip()
        elif line.startswith("--- a/"):
            value = line[len("--- a/"):].strip()
        else:
            continue
        if value and value != "/dev/null" and value not in files:
            files.append(value)
    return files


def applied_subtasks(
    archive: Path, work: Path, plan: list[dict[str, Any]]
) -> tuple[set[str], dict[str, list[str]]]:
    """Subtask ids whose executor patch was applied, plus their files.

    Applied commits are identified in ``work`` by the ``apply <message id>``
    subject that ``cb apply`` writes. The reply and its request come from the
    archived ``bus/``; the patch file itself is the fallback source of changed
    file names when the commit has none.
    """
    requests, replies = load_bus(archive)
    touched: set[str] = set()
    files_by_subtask: dict[str, list[str]] = {}
    for commit in applied_commits(work):
        reply = replies.get(commit["message_id"])
        if reply is None:
            continue
        request = requests.get(str(reply.get("parent_id") or ""))
        if request is None:
            continue
        subtask_id = _subtask_for_request(request, plan)
        if subtask_id is None:
            continue
        changed = list(commit["files"])
        patch = Path(archive) / archive_lib.BUS / "inbox" / commit["message_id"] / "patch.diff"
        changed.extend(patch_files(patch))
        touched.add(subtask_id)
        files_by_subtask.setdefault(subtask_id, []).extend(changed)
    return touched, {key: sorted(set(value)) for key, value in files_by_subtask.items()}


# ----------------------------------------------------------- requirement rows


def _requirement_rows(
    *,
    run_id: str,
    task_id: str,
    domain: Any,
    condition: str,
    rep: Any,
    meta: dict[str, Any],
    grade: dict[str, Any],
    plan: list[dict[str, Any]],
    applied: set[str],
    pipeline: dict[str, Any] | None = None,
    level: str = "",
    review_mode: str = "",
    context: str = "",
) -> list[dict[str, Any]]:
    selected = _selected_requirements(meta, grade)
    test_statuses = _marker_tests(grade, "reqs")
    edges = _edges(meta)
    selected_numbers = {number for number, _ in selected}
    sizes = {item["id"]: len(item["requirements"]) for item in plan}
    approved: dict[int, Any] = {}
    if pipeline is not None:
        assignment = pipeline["assignment"]
        positions = pipeline["positions"]
        sizes = pipeline["sizes"]
        n_subtasks = int(pipeline["n_subtasks"])
        approved = pipeline["approved"]
        multi_agent = bool(assignment)
    else:
        assignment, positions = _subtask_assignment(plan)
        n_subtasks = len(plan)
        multi_agent = (
            bool(plan)
            and not archive_lib.condition_is_solo(
                condition, str(meta.get("mode") or "")
            )
            and not archive_lib.condition_is_planner(condition)
        )
    rows: list[dict[str, Any]] = []
    for number, label in selected:
        statuses = test_statuses.get(number, [])
        visible = [
            status
            for suite, entry in _suite_tests(grade)
            if suite == "visible"
            for marker in entry.get("reqs") or []
            if normalise_requirement(marker) == number
            for status in [str(entry.get("status") or "unknown")]
        ]
        hidden = [
            status
            for suite, entry in _suite_tests(grade)
            if suite == "hidden"
            for marker in entry.get("reqs") or []
            if normalise_requirement(marker) == number
            for status in [str(entry.get("status") or "unknown")]
        ]
        row: dict[str, Any] = {
            "run_id": run_id,
            "task_id": task_id,
            "domain": domain,
            "condition": condition,
            "rep": rep,
            "level": level,
            "review_mode": review_mode,
            "context": context,
            "requirement": label,
            "pass": _all_pass(statuses),
            "tests": len(statuses),
            "visible_tests": len(visible),
            "hidden_tests": len(hidden),
            "failed_tests": sum(1 for status in statuses if status != "pass"),
            "approved": "",
            "crosses_boundary": "",
            "touched_subtasks": "",
            "cut_edges": "",
            "degree": "",
            "subtask_index": "",
            "subtask_size": "",
            "n_subtasks": "",
        }
        if multi_agent:
            subtasks = assignment.get(number, [])
            primary = subtasks[0] if subtasks else ""
            degree = sum(
                1
                for left, right in edges
                if number in (left, right)
                and (right if left == number else left) in selected_numbers
            )
            cut = 0
            for left, right in edges:
                if number not in (left, right):
                    continue
                other = right if left == number else left
                other_subtasks = assignment.get(other, [])
                other_primary = other_subtasks[0] if other_subtasks else ""
                if other_primary and other_primary != primary:
                    cut += 1
            row.update(
                {
                    "approved": approved.get(number, ""),
                    "crosses_boundary": bool(len(subtasks) > 1 or cut > 0),
                    "touched_subtasks": ";".join(
                        subtask for subtask in subtasks if subtask in applied
                    ),
                    "cut_edges": cut,
                    "degree": degree,
                    "subtask_index": positions.get(primary, ""),
                    "subtask_size": sizes.get(primary, ""),
                    "n_subtasks": n_subtasks,
                }
            )
        rows.append(row)
    return rows


# --------------------------------------------------------------------- public


def compute_run(
    archive: Path,
    *,
    work: Path | None = None,
    meta: dict[str, Any] | None = None,
    tokens: dict[str, Any] | None = None,
    tasks_root: Path | None = None,
) -> dict[str, Any]:
    """Metrics of one archive and its per-requirement rows."""
    archive = Path(archive)
    manifest = archive_lib.load_manifest(archive)
    grade = archive_lib.load_grade(archive)
    audit = archive_lib.load_audit(archive)
    if meta is None:
        meta = archive_lib.find_meta(
            archive, str(manifest.get("task_id") or ""), tasks_root
        )
    if tokens is None:
        tokens = tokens_lib.collect_tokens(archive)

    run_id = str(manifest.get("run_id") or archive.name)
    condition = str(manifest.get("condition") or "")
    rep = manifest.get("rep")
    task_id = str(manifest.get("task_id") or "")
    factors = task_factors(manifest, meta)

    mode = str(manifest.get("mode") or "").strip().lower()
    pipeline = load_pipeline(archive) if mode == "pipeline" else None
    level, review_mode = condition_level_mode(condition)
    context = ""
    stats: dict[str, Any] = {}
    if pipeline is not None:
        level = str(
            pipeline.get("level") or manifest.get("plan_level") or level or ""
        ).upper()
        review_mode = str(
            pipeline.get("review_mode") or manifest.get("review_mode") or review_mode or ""
        ).upper()
        context = str(
            pipeline.get("context")
            or manifest.get("context")
            or condition_context(condition)
            or ""
        ).strip().upper()
        tokens = pipeline_tokens_document(tokens, pipeline)
        stats = pipeline_stats(pipeline)
    else:
        level = ""
        review_mode = ""

    integrity_ok, integrity_reasons = _integrity(grade, manifest)
    test_statuses = _marker_tests(grade, "reqs")
    invariant_statuses = _marker_tests(grade, "inv")
    selected = _selected_requirements(meta, grade)
    invariants = _selected_invariants(meta, grade)

    requirements_passed = [
        _all_pass(test_statuses.get(number, [])) for number, _ in selected
    ]
    invariants_passed = [
        _all_pass(invariant_statuses.get(number, [])) for number, _ in invariants
    ]
    requirements_ok = all(requirements_passed) if selected else True
    invariants_ok = all(invariants_passed) if invariants else True

    task_type = factors["type"]
    regression_ok = True
    if task_type == 2:
        base = _unique(meta.get("base_requirements") or [])
        regression_ok = bool(base) and all(
            _all_pass(test_statuses.get(number, [])) for number in base
        )

    resolved = bool(integrity_ok and requirements_ok and invariants_ok and regression_ok)
    claimed_done = _claimed_done(audit, archive)
    suites = grade.get("suites") or {}
    visible_pass = _rate(suites.get("visible") or {})
    hidden_pass = _rate(suites.get("hidden") or {})
    rsr = (
        sum(1 for passed in requirements_passed if passed) / len(requirements_passed)
        if requirements_passed
        else 0.0
    )
    inv_share = (
        sum(1 for passed in invariants_passed if passed) / len(invariants_passed)
        if invariants_passed
        else 1.0
    )

    lead_wrote_code = bool((audit.get("lead_wrote_code") or {}).get("flag"))
    attach_violation = bool((audit.get("attach") or {}).get("violations"))
    counts = audit.get("counts") or {}
    flags = list(tokens.get("flags") or [])
    if lead_wrote_code:
        flags.append("lead_wrote_code")
    if attach_violation:
        flags.append("attach_violation")

    plan: list[dict[str, Any]] = []
    applied: set[str] = set()
    pipeline_map: dict[str, Any] | None = None
    if work is not None:
        plan = load_plan(Path(work))
    if pipeline is not None and level != "G0":
        pipeline_map = pipeline_assignment(pipeline)
        applied = pipeline_applied(pipeline)
    elif plan:
        applied, _ = applied_subtasks(archive, Path(work), plan)
    mapping = mapping_counts(archive, plan)

    requirements = _requirement_rows(
        run_id=run_id,
        task_id=task_id,
        domain=factors["domain"],
        condition=condition,
        rep=rep,
        meta=meta,
        grade=grade,
        plan=plan,
        applied=applied,
        pipeline=pipeline_map,
        level=level,
        review_mode=review_mode,
        context=context,
    )

    false_approval_share: float | None = None
    if review_mode == "M2":
        approved_rows = [
            row for row in requirements if _truthy(row.get("approved"))
        ]
        if approved_rows:
            false_approval_share = sum(
                1 for row in approved_rows if not row["pass"]
            ) / len(approved_rows)
    false_success = bool(claimed_done and not resolved)
    if pipeline_map is not None and review_mode == "M2" and stats.get(
        "all_subtasks_approved"
    ) is not None:
        false_success = bool(stats["all_subtasks_approved"] and not resolved)

    run = {
        "run_id": run_id,
        "task_id": task_id,
        "domain": factors["domain"],
        "L": factors["L"],
        "kappa": factors["kappa"],
        "type": factors["type"],
        "seed": factors["seed"],
        "condition": condition,
        "rep": rep,
        "level": level,
        "review_mode": review_mode,
        "context": context,
        "plan_level": manifest.get("plan_level"),
        "plan_k": manifest.get("plan_k"),
        "plan_s": manifest.get("plan_s"),
        "plan_fallback": manifest.get("plan_fallback"),
        "plan_duplicate_of": manifest.get("plan_duplicate_of"),
        "integrity_ok": integrity_ok,
        "integrity_reasons": integrity_reasons,
        "resolved": resolved,
        "rsr": round(rsr, 6),
        "inv_share": round(inv_share, 6),
        "visible_pass": round(visible_pass, 6),
        "hidden_pass": round(hidden_pass, 6),
        "gap": round(visible_pass - hidden_pass, 6),
        "claimed_done": claimed_done,
        "false_success": false_success,
        "n_steps": stats.get("n_steps"),
        "n_applied": stats.get("n_applied"),
        "n_apply_failed": stats.get("n_apply_failed"),
        "n_empty_patch": stats.get("n_empty_patch"),
        "integration_changed": stats.get("integration_changed"),
        "review_rounds_mean": stats.get("review_rounds_mean"),
        "approved_first_round_share": stats.get("approved_first_round_share"),
        "never_approved_share": stats.get("never_approved_share"),
        "review_parse_errors": stats.get("review_parse_errors"),
        "defects_total": stats.get("defects_total"),
        "false_approval_share": false_approval_share,
        "all_subtasks_approved": stats.get("all_subtasks_approved"),
        "timeout": bool((manifest.get("timeouts") or {}).get("run")),
        "executor_tasks": int(counts.get("executor_tasks") or 0),
        "verdicts": int(counts.get("verdicts") or 0),
        "applies": int(counts.get("applies") or 0),
        "wall_time_s": manifest.get("duration_s"),
        "lead_wrote_code": lead_wrote_code,
        "attach_violation": attach_violation,
        "flags": flags,
        "tokens": tokens.get("roles") or {},
        "planner_shared": bool(tokens.get("planner_shared")),
        "planner_attempts": int(tokens.get("planner_attempts") or 0),
        "n_requirements": len(selected),
        "n_invariants": len(invariants),
        "plan_present": bool(plan),
        "applied_subtasks": sorted(applied),
        **mapping,
    }
    return {"run": run, "requirements": requirements}


__all__ = [
    "applied_commits",
    "applied_subtasks",
    "compute_run",
    "condition_context",
    "condition_level_mode",
    "is_pipeline_condition",
    "load_bus",
    "load_pipeline",
    "load_plan",
    "mapping_counts",
    "match_subtask",
    "normalise_requirement",
    "patch_files",
    "pipeline_applied",
    "pipeline_assignment",
    "pipeline_stats",
    "pipeline_token_roles",
    "pipeline_tokens_document",
    "task_factors",
    "token_jaccard",
]
