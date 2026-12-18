"""Clone search over archived solutions (E15 §3).

Every ``*.py`` file outside ``tests/`` and ``plan/`` is tokenised, comments and
docstrings are dropped while identifiers are kept, and the token stream is
winnowed with ``k = 25`` and window ``40``. The union of fingerprints is the
solution's fingerprint. Pairwise Jaccard similarity is reported for archives of
the same task (different conditions/reps) and for archives of different tasks
in the same domain. No threshold decision is made here.
"""

from __future__ import annotations

import hashlib
import io
import tokenize
from pathlib import Path
from typing import Any, Iterable

K = 25
WINDOW = 40
SKIP_PARTS = {"tests", "plan", "hidden", "__pycache__"}


def _skip(relative: Path) -> bool:
    return any(
        part in SKIP_PARTS or part.startswith(".") for part in relative.parts
    )


def normalise_tokens(source: str) -> list[str]:
    """Token strings without comments, layout and docstrings."""
    result: list[str] = []
    previous = None
    try:
        stream = tokenize.generate_tokens(io.StringIO(source).readline)
        for token in stream:
            kind, text = token.type, token.string
            if kind in (
                tokenize.ENCODING,
                tokenize.NL,
                tokenize.NEWLINE,
                tokenize.INDENT,
                tokenize.DEDENT,
                tokenize.ENDMARKER,
                tokenize.COMMENT,
            ):
                # Comments and layout are not tokens; an INDENT still marks the
                # first statement of a block so its docstring can be recognised.
                if kind in (tokenize.INDENT, tokenize.DEDENT):
                    previous = token
                continue
            if kind == tokenize.STRING and (
                previous is None
                or previous.type in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
            ):
                previous = token
                continue
            result.append(text)
            previous = token
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return []
    return result


def _digest(tokens: Iterable[str]) -> bytes:
    return hashlib.blake2b(
        "\x1f".join(tokens).encode("utf-8", "surrogatepass"), digest_size=8
    ).digest()


def winnow(tokens: list[str], *, k: int = K, window: int = WINDOW) -> set[bytes]:
    """Winnowing fingerprints of one token stream."""
    if not tokens:
        return set()
    if len(tokens) < k:
        return {_digest(tokens)}
    grams = [_digest(tokens[index:index + k]) for index in range(len(tokens) - k + 1)]
    if len(grams) <= window:
        return set(grams)
    fingerprints: set[bytes] = set()
    for start in range(len(grams) - window + 1):
        fingerprints.add(min(grams[start:start + window]))
    return fingerprints


def fingerprint_file(path: Path) -> set[bytes]:
    try:
        source = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return set()
    return winnow(normalise_tokens(source))


def fingerprint_work(work: Path) -> set[bytes]:
    """Fingerprint every solution Python file of one archived ``work`` tree."""
    work = Path(work)
    fingerprints: set[bytes] = set()
    for path in sorted(work.rglob("*.py")):
        if not path.is_file():
            continue
        relative = path.relative_to(work)
        if _skip(relative):
            continue
        fingerprints.update(fingerprint_file(path))
    return fingerprints


def jaccard(left: set[bytes], right: set[bytes]) -> float:
    if not left and not right:
        return 1.0
    union = left | right
    if not union:
        return 1.0
    return len(left & right) / len(union)


def compare_runs(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """All required pairs; ``records`` need run_id/task_id/domain/fingerprints."""
    ordered = sorted(records, key=lambda item: item["run_id"])
    pairs: list[dict[str, Any]] = []
    for index, left in enumerate(ordered):
        for right in ordered[index + 1:]:
            if left["task_id"] == right["task_id"]:
                kind = "same_task"
            elif left.get("domain") and left.get("domain") == right.get("domain"):
                kind = "same_domain"
            else:
                continue
            pairs.append(
                {
                    "run_a": left["run_id"],
                    "run_b": right["run_id"],
                    "task_a": left["task_id"],
                    "task_b": right["task_id"],
                    "domain": left.get("domain") or right.get("domain") or "",
                    "kind": kind,
                    "jaccard": round(
                        jaccard(left["fingerprints"], right["fingerprints"]), 6
                    ),
                }
            )
    return pairs


def top_pairs(pairs: list[dict[str, Any]], limit: int = 20) -> list[dict[str, Any]]:
    return sorted(
        pairs, key=lambda item: (-item["jaccard"], item["run_a"], item["run_b"])
    )[:limit]


__all__ = [
    "K",
    "WINDOW",
    "compare_runs",
    "fingerprint_file",
    "fingerprint_work",
    "jaccard",
    "normalise_tokens",
    "top_pairs",
    "winnow",
]
