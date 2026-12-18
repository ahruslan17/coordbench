#!/usr/bin/env python3
"""Fit the granularity theory and predict out of sample (E19, E23).

    python -m analysis.theory --results <dir> --tasks-root <tasks_out> \
        --plans-root <plans> --out <dir> [--design v2] [--fit-L 16,8] [--predict-L 24] \
        [--context F|T]

Design v1 is the mode-A model of ``theory-granularity.md`` §2 at the level of
one behavioural requirement:

    P(pass_j) = exp(-eta_j)
    eta_j = a_dom + lambda_k * u_j + h0_c * b_j + h1_c * e_j + delta_c

where ``c`` is D or GC (S0 rows have ``b = e = delta = 0``).  Design v2 (E23)
replaces the condition family with the review mode M1 / M2 and adds a plan
information term:

    eta_j = a_dom + lambda_k * u_j + h0_m * b_j + h1_m * e_j
            + delta_plan * [level != G0] + delta_M2 * [mode = M2]

G0 rows play the role of S0 (``u = (L + 1) / 2``, ``b = e = 0``, no family and
no plan term).  The module fits the parameters by maximum likelihood with a
projected Newton method, derives the attention/handoff ratios, the plan
granularity ``gamma`` and the theory's optimal subtask sizes, and predicts
L = 24 task × condition × level RSR from a fit on L = 16 rows.  Stdlib only; no
model is called.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

BOOTSTRAP_B = 1000
BOOTSTRAP_SEED = 20270331
START_VALUE = 0.05
ETA_FLOOR = 1e-9
FAMILIES = ("D", "GC")
FAMILIES_V2 = ("M1", "M2")
DESIGNS = ("v1", "v2")
CONTEXTS = ("F", "T")
LEVEL_RE = re.compile(r"^s(\d+)$")
PIPELINE_LEVEL_RE = re.compile(r"^G([0-5])$")
PIPELINE_CONDITION_RE = re.compile(r"^(G[0-5])-(M[12])(?P<context>-T)?$", re.IGNORECASE)
REQUIREMENT_RE = re.compile(r"^\s*(?:requirement\s*|r\s*|g\s*)?(\d+)\s*$", re.IGNORECASE)

# Order used by the unconstrained part of the parameter vector.
FREE_PARAMETERS = ("lambda_k", "h0_D", "h0_GC", "h1_D", "h1_GC", "delta_GC")
FREE_PARAMETERS_V2 = (
    "lambda_k",
    "h0_M1",
    "h0_M2",
    "h1_M1",
    "h1_M2",
    "delta_plan",
    "delta_M2",
)
FITTED_CONDITIONS = ("S0", "A-D", "A-GC")

# Plan directories of E16/E17 per pipeline level (G1 = whole plan).
PIPELINE_LEVEL_DIRS = {
    "G1": ("all", "whole", "sall"),
    "G2": ("s8", "all"),
    "G3": ("s4",),
    "G4": ("s2",),
    "G5": ("s1", "fine"),
}
PIPELINE_LEVEL_SIZES = {"G1": None, "G2": 8, "G3": 4, "G4": 2, "G5": 1}


# --------------------------------------------------------------------- helpers


def _text(value: Any) -> str:
    return str(value or "").strip()


def _float(value: Any, default: float = math.nan) -> float:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _int(value: Any, default: int | None = None) -> int | None:
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default


def _bool(value: Any) -> bool:
    return str(value).strip().lower() in ("true", "1", "yes", "y", "pass")


def _requirement_number(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 1 else None
    match = REQUIREMENT_RE.match(str(value))
    if match is None:
        return None
    number = int(match.group(1))
    return number if number >= 1 else None


def _normalise_edges(raw: Any) -> list[tuple[int, int]]:
    edges: list[tuple[int, int]] = []
    seen: set[tuple[int, int]] = set()
    for edge in raw or []:
        if not isinstance(edge, (list, tuple)) or len(edge) != 2:
            continue
        left, right = _requirement_number(edge[0]), _requirement_number(edge[1])
        if left is None or right is None or left == right:
            continue
        pair = (min(left, right), max(left, right))
        if pair not in seen:
            seen.add(pair)
            edges.append(pair)
    return edges


def _condition_family(condition: Any) -> str | None:
    value = _text(condition).upper()
    if value.startswith("A-GC"):
        return "GC"
    if value.startswith("A-D"):
        return "D"
    return None


def _condition_is_s0(condition: Any) -> bool:
    return _text(condition).upper() == "S0"


def _normalise_design(design: Any) -> str:
    value = _text(design).lower() or "v1"
    if value not in DESIGNS:
        raise ValueError(f"unknown design {design!r}; expected one of {DESIGNS}")
    return value


def _pipeline_parts(condition: Any) -> tuple[str, str] | None:
    """``G3-M2`` / ``G3-M2-T`` → ``("G3", "M2")``; other conditions → ``None``."""
    match = PIPELINE_CONDITION_RE.match(_text(condition).upper())
    if match is None:
        return None
    return (match.group(1), match.group(2))


def _condition_context(condition: Any) -> str:
    """Context factor of a pipeline condition: ``T`` for ``-T``, else ``F``."""
    match = PIPELINE_CONDITION_RE.match(_text(condition).upper())
    if match is None:
        return ""
    return "T" if match.group("context") else "F"


def _normalise_context(value: Any) -> str:
    context = _text(value).upper() or "F"
    if context not in CONTEXTS:
        raise ValueError(f"unknown context {value!r}; expected one of {CONTEXTS}")
    return context


def _context_keeps(wanted: str, row_context: str, level: str) -> bool:
    """Whether a v2 row belongs to the selected design context.

    ``F`` keeps the full-context rows only; ``T`` keeps the ticket rows plus
    G0/G1, which are the shared full-context references of the T design.
    """
    if wanted == "T":
        return row_context == "T" or level in ("G0", "G1")
    return row_context != "T"


def _level_from_run(run: dict[str, Any]) -> str:
    level = _text(run.get("plan_level"))
    if level:
        return level
    condition = _text(run.get("condition"))
    if "@" in condition:
        return condition.rsplit("@", 1)[1].strip()
    if _condition_is_s0(condition):
        return "solo"
    return "free"


def _level_from_run_v2(run: dict[str, Any]) -> str:
    level = _text(run.get("level")).upper()
    if PIPELINE_LEVEL_RE.match(level):
        return level
    parts = _pipeline_parts(run.get("condition"))
    return parts[0] if parts is not None else ""


def _read_csv(path: Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_csv(path: Path, fields: Sequence[str], rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as sink:
        writer = csv.DictWriter(sink, fieldnames=list(fields), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: _cell(row.get(field)) for field in fields})


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if math.isinf(value):
            return "inf" if value > 0 else "-inf"
        if math.isnan(value):
            return ""
        return round(value, 6)
    return value


def _fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        if math.isinf(value):
            return "inf" if value > 0 else "-inf"
        if math.isnan(value):
            return "—"
        return f"{value:.{digits}f}"
    return str(value)


def _json_value(value: Any) -> Any:
    if isinstance(value, float):
        if math.isinf(value):
            return "inf" if value > 0 else "-inf"
        if math.isnan(value):
            return None
        return value
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


# ----------------------------------------------------------- requirement rows


@dataclass(frozen=True)
class Row:
    """One requirement of one integrity-ok run, in the model's parametrisation."""

    run_id: str
    task_id: str
    domain: str
    condition: str
    family: str | None
    level: str
    L: int
    kappa: float
    passed: bool
    u: float
    b: float
    e: float
    context: str = "F"


@dataclass
class Task:
    task_id: str
    domain: str
    L: int
    kappa: float
    edges: list[tuple[int, int]] = field(default_factory=list)
    rows: list[Row] = field(default_factory=list)


@dataclass
class Dataset:
    rows: list[Row]
    tasks: dict[str, Task]
    runs: dict[str, dict[str, Any]]
    domains: list[str]
    skipped: int = 0


def load_dataset(
    results_dir: Path, tasks_root: Path, *, design: str = "v1", context: str = "F"
) -> Dataset:
    """Read ``runs.csv`` + ``requirements.csv`` and build model rows.

    L and the numeric coupling ``kappa`` are taken from each task's
    ``meta.json``; the CSV is only a fallback when the task tree is incomplete.
    ``design="v2"`` keeps the requirement rows of integrity-ok pipeline runs
    (``G<k>-M<m>`` and ``G<k>-M<m>-T``) and treats G0 as the solo (S0) role.
    ``context`` selects the v2 factor: ``F`` keeps full-context rows only,
    ``T`` keeps ticket rows plus the G0/G1 full-context references.
    """
    design = _normalise_design(design)
    context = _normalise_context(context)
    results_dir = Path(results_dir)
    tasks_root = Path(tasks_root)
    run_rows = _read_csv(results_dir / "runs.csv")
    requirement_rows = _read_csv(results_dir / "requirements.csv")

    runs: dict[str, dict[str, Any]] = {}
    for raw in run_rows:
        run_id = _text(raw.get("run_id"))
        if not run_id or not _bool(raw.get("integrity_ok")):
            continue
        runs[run_id] = dict(raw)

    meta_cache: dict[str, dict[str, Any]] = {}

    def meta_for(task_id: str) -> dict[str, Any]:
        if task_id not in meta_cache:
            path = tasks_root / task_id / "meta.json"
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                payload = {}
            meta_cache[task_id] = payload if isinstance(payload, dict) else {}
        return meta_cache[task_id]

    rows: list[Row] = []
    tasks: dict[str, Task] = {}
    skipped = 0
    domains: set[str] = set()

    for raw in requirement_rows:
        run_id = _text(raw.get("run_id"))
        run = runs.get(run_id)
        if run is None:
            continue
        condition = _text(raw.get("condition") or run.get("condition"))

        if design == "v2":
            parts = _pipeline_parts(condition)
            if parts is None:
                skipped += 1
                continue
            level, review_mode = parts
            family = None if level == "G0" else review_mode
            s0_like = level == "G0"
            row_context = _text(raw.get("context")).upper() or _condition_context(
                condition
            )
            if not _context_keeps(context, row_context, level):
                continue
        else:
            family = _condition_family(condition)
            if family is None and not _condition_is_s0(condition):
                skipped += 1
                continue
            level = _level_from_run(run)
            s0_like = family is None
            row_context = ""

        task_id = _text(raw.get("task_id") or run.get("task_id"))
        meta = meta_for(task_id)
        domain = _text(meta.get("domain") or raw.get("domain") or run.get("domain"))
        L_value = meta.get("L", run.get("L"))
        L = _int(L_value)
        if L is None or L <= 0:
            skipped += 1
            continue
        kappa_value = meta.get("kappa", run.get("kappa"))
        kappa = _float(kappa_value)
        passed = _bool(raw.get("pass"))

        if s0_like:
            u = (L + 1) / 2.0
            b = 0.0
            e = 0.0
        else:
            subtask_size = _int(raw.get("subtask_size"))
            subtask_index = _int(raw.get("subtask_index"))
            cut_edges = _int(raw.get("cut_edges"))
            if subtask_size is None or subtask_index is None or cut_edges is None:
                skipped += 1
                continue
            u = (subtask_size + 1) / 2.0
            b = 1.0 / subtask_size if subtask_index > 0 else 0.0
            e = cut_edges / 2.0

        row = Row(
            run_id=run_id,
            task_id=task_id,
            domain=domain,
            condition=condition,
            family=family,
            level=level,
            L=L,
            kappa=kappa,
            passed=passed,
            u=u,
            b=b,
            e=e,
            context=row_context,
        )
        rows.append(row)
        domains.add(domain)
        task = tasks.get(task_id)
        if task is None:
            task = Task(
                task_id=task_id,
                domain=domain,
                L=L,
                kappa=kappa,
                edges=_normalise_edges(meta.get("edges")),
            )
            tasks[task_id] = task
        task.rows.append(row)

    selected_runs: dict[str, dict[str, Any]] = {}
    for run_id, run in runs.items():
        task_id = _text(run.get("task_id"))
        if task_id not in tasks:
            continue
        meta = meta_for(task_id)
        run["L"] = _int(meta.get("L", run.get("L")))
        kappa = _float(meta.get("kappa", run.get("kappa")))
        run["kappa"] = kappa
        run["domain"] = _text(meta.get("domain") or run.get("domain"))
        if design == "v2":
            parts = _pipeline_parts(run.get("condition"))
            if parts is None:
                continue
            level, review_mode = parts
            run_context = _text(run.get("context")).upper() or _condition_context(
                run.get("condition")
            )
            if not _context_keeps(context, run_context, level):
                continue
            run["context"] = run_context
            run["level"] = _level_from_run_v2(run) or level
            run["family"] = None if level == "G0" else review_mode
        else:
            run["family"] = _condition_family(run.get("condition"))
            run["level"] = _level_from_run(run)
        selected_runs[run_id] = run

    ordered_domains = sorted(domains)
    return Dataset(
        rows=rows,
        tasks=tasks,
        runs=selected_runs,
        domains=ordered_domains,
        skipped=skipped,
    )


# ------------------------------------------------------------------ fitting


@dataclass
class FitResult:
    names: list[str]
    values: list[float]
    iterations: int
    gradient_norm: float
    loglik: float
    n_rows: int

    def parameters(self) -> dict[str, float]:
        return {name: value for name, value in zip(self.names, self.values)}


def _design(row: Row, domains: Sequence[str], design: str = "v1") -> list[float]:
    design = _normalise_design(design)
    parameters = FREE_PARAMETERS_V2 if design == "v2" else FREE_PARAMETERS
    vector = [0.0] * (len(domains) + len(parameters))
    if row.domain in domains:
        vector[domains.index(row.domain)] = 1.0
    offset = len(domains)
    vector[offset + 0] = row.u
    if design == "v2":
        if row.family == "M1":
            vector[offset + 1] = row.b
            vector[offset + 3] = row.e
        elif row.family == "M2":
            vector[offset + 2] = row.b
            vector[offset + 4] = row.e
            vector[offset + 6] = 1.0
        if row.family is not None and row.level != "G0":
            vector[offset + 5] = 1.0
        return vector
    if row.family == "D":
        vector[offset + 1] = row.b
        vector[offset + 3] = row.e
    elif row.family == "GC":
        vector[offset + 2] = row.b
        vector[offset + 4] = row.e
        vector[offset + 5] = 1.0
    return vector


def _names_for(domains: Sequence[str], design: str = "v1") -> list[str]:
    parameters = FREE_PARAMETERS_V2 if _normalise_design(design) == "v2" else FREE_PARAMETERS
    return [f"a_{domain}" for domain in domains] + list(parameters)


def _families_for(design: str) -> tuple[str, ...]:
    return FAMILIES_V2 if _normalise_design(design) == "v2" else FAMILIES


def _solve_linear(matrix: list[list[float]], rhs: list[float]) -> list[float] | None:
    """Gaussian elimination with partial pivoting for a small dense system."""
    size = len(rhs)
    if size == 0:
        return []
    augmented = [list(matrix[row]) + [rhs[row]] for row in range(size)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-14:
            return None
        if pivot != column:
            augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        diagonal = augmented[column][column]
        for row in range(column + 1, size):
            factor = augmented[row][column] / diagonal
            if factor == 0.0:
                continue
            for item in range(column, size + 1):
                augmented[row][item] -= factor * augmented[column][item]
    solution = [0.0] * size
    for row in range(size - 1, -1, -1):
        total = augmented[row][size]
        for column in range(row + 1, size):
            total -= augmented[row][column] * solution[column]
        solution[row] = total / augmented[row][row]
    return solution


def _objective_and_derivatives(
    values: Sequence[float],
    vectors: Sequence[Sequence[float]],
    outcomes: Sequence[float],
) -> tuple[float, list[float], list[list[float]]]:
    size = len(values)
    gradient = [0.0] * size
    hessian = [[0.0] * size for _ in range(size)]
    loglik = 0.0
    for vector, outcome in zip(vectors, outcomes):
        raw = 0.0
        for coefficient, feature in zip(values, vector):
            raw += coefficient * feature
        if raw < ETA_FLOOR:
            # The likelihood is clipped at ETA_FLOOR and therefore flat here.
            loglik += -ETA_FLOOR if outcome else math.log1p(-math.exp(-ETA_FLOOR))
            continue
        eta = raw
        if outcome:
            loglik -= eta
            for index, feature in enumerate(vector):
                if feature:
                    gradient[index] -= feature
        else:
            exp_negative = math.exp(-eta)
            loglik += math.log1p(-exp_negative)
            ratio = 1.0 / math.expm1(eta) if eta < 50.0 else 0.0
            weight = ratio * (1.0 + ratio)
            for left, feature_left in enumerate(vector):
                if not feature_left:
                    continue
                gradient[left] += feature_left * ratio
                for right in range(left, size):
                    feature_right = vector[right]
                    if feature_right:
                        hessian[left][right] += weight * feature_left * feature_right
    for left in range(size):
        for right in range(left + 1, size):
            hessian[right][left] = hessian[left][right]
    return loglik, gradient, hessian


def _loglik(
    values: Sequence[float], vectors: Sequence[Sequence[float]], outcomes: Sequence[float]
) -> float:
    total = 0.0
    for vector, outcome in zip(vectors, outcomes):
        raw = 0.0
        for coefficient, feature in zip(values, vector):
            raw += coefficient * feature
        eta = max(raw, ETA_FLOOR)
        if outcome:
            total -= eta
        else:
            total += math.log1p(-math.exp(-eta))
    return total


def fit_vectors(
    vectors: Sequence[Sequence[float]],
    outcomes: Sequence[float],
    names: Sequence[str],
    *,
    bounded: Sequence[bool] | None = None,
    max_iter: int = 200,
    tolerance: float = 1e-8,
) -> FitResult:
    """Projected Newton fit of the Bernoulli likelihood."""
    size = len(names)
    if not vectors or size == 0:
        return FitResult(list(names), [0.0] * size, 0, 0.0, 0.0, len(vectors))
    if bounded is None:
        bounded = [not name.startswith("delta") for name in names]
    values = [START_VALUE] * size
    loglik, gradient, hessian = _objective_and_derivatives(values, vectors, outcomes)
    iterations = 0
    gradient_norm = 0.0

    for iteration in range(1, max_iter + 1):
        iterations = iteration
        projected = [
            (0.0 if (bounded[index] and values[index] <= 1e-12 and gradient[index] <= 0) else gradient[index])
            for index in range(size)
        ]
        gradient_norm = max((abs(item) for item in projected), default=0.0)
        if gradient_norm <= tolerance:
            break

        free = [
            index
            for index in range(size)
            if not bounded[index] or values[index] > 1e-12 or gradient[index] > 0.0
        ]
        if not free:
            gradient_norm = 0.0
            break

        reduced = [[hessian[row][column] for column in free] for row in free]
        direction: list[float] | None = None
        for attempt in range(6):
            ridge = 1e-10 * (10.0**attempt)
            scaled = [list(line) for line in reduced]
            for index in range(len(free)):
                scaled[index][index] += ridge * (1.0 + abs(reduced[index][index]))
            direction = _solve_linear(scaled, [gradient[index] for index in free])
            if direction is not None and all(math.isfinite(item) for item in direction):
                break
            direction = None
        if direction is None:
            direction = [gradient[index] for index in free]

        full = [0.0] * size
        for position, index in enumerate(free):
            full[index] = direction[position]
        # A bounded coordinate already at its bound with an outward direction
        # is active: drop its step component so the limit does not force alpha=0
        # and the iteration can continue on the remaining free coordinates.
        for index in range(size):
            if bounded[index] and values[index] <= 1e-12 and full[index] < 0.0:
                full[index] = 0.0
        slope = sum(gradient[index] * full[index] for index in range(size))
        if slope <= 0.0 or not math.isfinite(slope):
            full = [gradient[index] if index in free else 0.0 for index in range(size)]

        alpha = 1.0
        for index in range(size):
            if bounded[index] and full[index] < 0.0:
                alpha = min(alpha, values[index] / -full[index])
        if alpha <= 1e-14:
            break

        accepted = False
        for _ in range(60):
            candidate = [
                max(0.0, values[index] + alpha * full[index]) if bounded[index] else values[index] + alpha * full[index]
                for index in range(size)
            ]
            candidate_loglik = _loglik(candidate, vectors, outcomes)
            if math.isfinite(candidate_loglik) and candidate_loglik > loglik + 1e-12:
                values = candidate
                loglik, gradient, hessian = _objective_and_derivatives(values, vectors, outcomes)
                accepted = True
                break
            alpha *= 0.5
        if not accepted:
            break

    projected = [
        (0.0 if (bounded[index] and values[index] <= 1e-12 and gradient[index] <= 0) else gradient[index])
        for index in range(size)
    ]
    gradient_norm = max((abs(item) for item in projected), default=0.0)
    return FitResult(list(names), values, iterations, gradient_norm, loglik, len(vectors))


def fit_model(
    rows: Sequence[Row],
    *,
    domains: Sequence[str] | None = None,
    design: str = "v1",
    max_iter: int = 200,
    tolerance: float = 1e-8,
) -> FitResult:
    design = _normalise_design(design)
    ordered_domains = list(domains) if domains is not None else sorted({row.domain for row in rows})
    names = _names_for(ordered_domains, design)
    vectors = [_design(row, ordered_domains, design) for row in rows]
    outcomes = [1.0 if row.passed else 0.0 for row in rows]
    return fit_vectors(vectors, outcomes, names, max_iter=max_iter, tolerance=tolerance)


# ---------------------------------------------------------------- derivations


def ratio(numerator: float, denominator: float) -> float | None:
    if denominator == 0.0 or not math.isfinite(denominator):
        return None
    return numerator / denominator


def theta_values(
    parameters: dict[str, float], families: Sequence[str] = FAMILIES
) -> dict[str, float | None]:
    first, second = families[0], families[1]
    return {
        "theta0": ratio(parameters.get(f"h0_{second}", math.nan), parameters.get(f"h0_{first}", math.nan)),
        "theta1": ratio(parameters.get(f"h1_{second}", math.nan), parameters.get(f"h1_{first}", math.nan)),
    }


def s_star(h0: float, h1: float, lambda_k: float, gamma: float, kappa: float) -> float:
    """Theory T1: optimal subtask size, or ``inf`` when splitting never helps."""
    denominator = lambda_k - gamma * kappa * h1
    if denominator <= 0.0:
        return math.inf
    return math.sqrt(2.0 * h0 / denominator)


def kappa_critical(h1: float, lambda_k: float, gamma: float) -> float:
    """Theory T3: coupling above which no split beats a single executor."""
    denominator = gamma * h1
    if denominator <= 0.0:
        return math.inf
    return lambda_k / denominator


# --------------------------------------------------------------------- plans


def load_plan_subtasks(plan_dir: Path) -> list[dict[str, Any]]:
    path = Path(plan_dir) / "subtasks.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(payload, list):
        return []
    result: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        requirements = [
            number
            for number in (_requirement_number(value) for value in item.get("requirements") or [])
            if number is not None
        ]
        result.append(
            {
                "id": _text(item.get("id")),
                "requirements": requirements,
            }
        )
    return result


def cut_edges(plan: Sequence[dict[str, Any]], edges: Sequence[tuple[int, int]]) -> int:
    """Number of meta edges whose two ends land in different subtasks."""
    assignment: dict[int, int] = {}
    for position, subtask in enumerate(plan):
        for number in subtask.get("requirements") or []:
            assignment.setdefault(int(number), position)
    total = 0
    for left, right in edges:
        if left not in assignment or right not in assignment:
            continue
        if assignment[left] != assignment[right]:
            total += 1
    return total


def level_size(level: str, L: int, plan: Sequence[dict[str, Any]]) -> int | None:
    match = LEVEL_RE.match(_text(level))
    if match:
        return int(match.group(1))
    if _text(level).lower() in ("all", "whole"):
        return L
    sizes = [len(subtask.get("requirements") or []) for subtask in plan]
    if sizes and len(set(sizes)) == 1:
        return sizes[0]
    return None


def plan_gamma(
    plan: Sequence[dict[str, Any]],
    edges: Sequence[tuple[int, int]],
    kappa: float,
    L: int,
    s: int,
) -> float | None:
    """``cut(plan) / (kappa * L * (L - s) / 2)`` when the denominator is positive."""
    if not math.isfinite(kappa) or kappa <= 0.0 or L <= 0 or s >= L:
        return None
    denominator = kappa * L * (L - s) / 2.0
    if denominator <= 0.0:
        return None
    return cut_edges(plan, edges) / denominator


@dataclass
class GammaTable:
    by_task: dict[str, dict[str, float]] = field(default_factory=dict)
    mean_by_level: dict[str, float] = field(default_factory=dict)

    def values(self) -> dict[str, dict[str, float]]:
        return {task: dict(levels) for task, levels in self.by_task.items()}


def gamma_table(dataset: Dataset, plans_root: Path) -> GammaTable:
    """Measure gamma for every (task, level) plan that exists on disk."""
    plans_root = Path(plans_root)
    by_task: dict[str, dict[str, float]] = {}
    per_level: dict[str, list[float]] = {}
    for task_id in sorted(dataset.tasks):
        task = dataset.tasks[task_id]
        task_dir = plans_root / task_id
        if not task_dir.is_dir():
            continue
        values: dict[str, float] = {}
        for level_dir in sorted(task_dir.iterdir()):
            if not level_dir.is_dir():
                continue
            level = level_dir.name
            if level == "fine":
                continue
            plan = load_plan_subtasks(level_dir)
            if not plan:
                continue
            s = level_size(level, task.L, plan)
            if s is None:
                continue
            value = plan_gamma(plan, task.edges, task.kappa, task.L, s)
            if value is None or not math.isfinite(value):
                continue
            values[level] = value
            per_level.setdefault(level, []).append(value)
        if values:
            by_task[task_id] = values
    means = {
        level: statistics.fmean(values)
        for level, values in sorted(per_level.items())
        if values
    }
    return GammaTable(by_task=by_task, mean_by_level=means)


def gamma_table_v2(dataset: Dataset, plans_root: Path) -> GammaTable:
    """Gamma per (task, pipeline level G1–G5) from the E16 plan directory.

    Level G1 uses the whole plan (``all``), G2…G5 the ``s8``/``s4``/``s2``/``s1``
    plans.  When a coarser plan equals the whole plan (L = 8: G2 == G1, E20
    ``plan_duplicate_of``) the level has ``s == L`` and therefore no boundary,
    so it contributes no gamma.
    """
    plans_root = Path(plans_root)
    by_task: dict[str, dict[str, float]] = {}
    per_level: dict[str, list[float]] = {}
    for task_id in sorted(dataset.tasks):
        task = dataset.tasks[task_id]
        task_dir = plans_root / task_id
        if not task_dir.is_dir():
            continue
        values: dict[str, float] = {}
        for level, directories in PIPELINE_LEVEL_DIRS.items():
            plan = None
            for name in directories:
                candidate = task_dir / name
                if candidate.is_dir():
                    loaded = load_plan_subtasks(candidate)
                    if loaded:
                        plan = loaded
                        break
            if plan is None:
                continue
            configured = PIPELINE_LEVEL_SIZES[level]
            s = task.L if configured is None else min(configured, task.L)
            value = plan_gamma(plan, task.edges, task.kappa, task.L, s)
            if value is None or not math.isfinite(value):
                continue
            values[level] = value
            per_level.setdefault(level, []).append(value)
        if values:
            by_task[task_id] = values
    means = {
        level: statistics.fmean(values)
        for level, values in sorted(per_level.items())
        if values
    }
    return GammaTable(by_task=by_task, mean_by_level=means)


def mean_kappa(dataset: Dataset, task_ids: Sequence[str] | None = None) -> float | None:
    ids = list(task_ids) if task_ids is not None else sorted(dataset.tasks)
    values = [
        dataset.tasks[task_id].kappa
        for task_id in ids
        if task_id in dataset.tasks and math.isfinite(dataset.tasks[task_id].kappa)
    ]
    return statistics.fmean(values) if values else None


def derived_quantities(
    parameters: dict[str, float],
    gamma_mean: dict[str, float],
    kappa: float,
    levels: Sequence[str] | None = None,
    families: Sequence[str] = FAMILIES,
) -> dict[str, Any]:
    theta = theta_values(parameters, families)
    lambda_k = parameters.get("lambda_k", math.nan)
    chosen_levels = list(levels) if levels is not None else sorted(gamma_mean)
    s_values: dict[str, dict[str, float]] = {}
    critical: dict[str, dict[str, float]] = {}
    for level in chosen_levels:
        gamma = gamma_mean.get(level)
        if gamma is None:
            continue
        s_values[level] = {
            family: s_star(
                parameters.get(f"h0_{family}", math.nan),
                parameters.get(f"h1_{family}", math.nan),
                lambda_k,
                gamma,
                kappa,
            )
            for family in families
        }
        critical[level] = {
            family: kappa_critical(parameters.get(f"h1_{family}", math.nan), lambda_k, gamma)
            for family in families
        }
    return {"theta": theta, "s_star": s_values, "kappa_c": critical, "kappa": kappa}


# ------------------------------------------------------------------ bootstrap


@dataclass
class BootstrapResult:
    parameters: dict[str, list[float]]
    theta0: list[float | None]
    theta1: list[float | None]
    s_star: dict[str, dict[str, list[float]]]
    kappa_c: dict[str, dict[str, list[float]]]
    fits: list[dict[str, float]]
    failures: int
    B: int
    seed: int

    @property
    def B_effective(self) -> int:
        return len(self.fits)


def bootstrap(
    dataset: Dataset,
    *,
    rows: Sequence[Row] | None = None,
    gamma: GammaTable | None = None,
    domains: Sequence[str] | None = None,
    families: Sequence[str] | None = None,
    design: str = "v1",
    B: int = BOOTSTRAP_B,
    seed: int = BOOTSTRAP_SEED,
    max_iter: int = 200,
) -> BootstrapResult:
    """Resample tasks with replacement and refit the model."""
    design = _normalise_design(design)
    family_names = tuple(families or _families_for(design))
    source = list(rows if rows is not None else dataset.rows)
    task_ids = sorted({row.task_id for row in source})
    if not task_ids:
        return BootstrapResult({}, [], [], {}, {}, [], 0, B, seed)
    ordered_domains = list(domains) if domains is not None else sorted({row.domain for row in source})
    names = _names_for(ordered_domains, design)
    vectors_by_task: dict[str, list[list[float]]] = {}
    outcomes_by_task: dict[str, list[float]] = {}
    for row in source:
        vectors_by_task.setdefault(row.task_id, []).append(_design(row, ordered_domains, design))
        outcomes_by_task.setdefault(row.task_id, []).append(1.0 if row.passed else 0.0)

    gamma = gamma or GammaTable()
    rng = random.Random(seed)
    parameter_samples: dict[str, list[float]] = {name: [] for name in names}
    theta0: list[float | None] = []
    theta1: list[float | None] = []
    s_samples: dict[str, dict[str, list[float]]] = {}
    c_samples: dict[str, dict[str, list[float]]] = {}
    fits: list[dict[str, float]] = []
    failures = 0

    for _ in range(B):
        chosen = [task_ids[rng.randrange(len(task_ids))] for _ in range(len(task_ids))]
        vectors: list[list[float]] = []
        outcomes: list[float] = []
        for task_id in chosen:
            vectors.extend(vectors_by_task[task_id])
            outcomes.extend(outcomes_by_task[task_id])
        fit = fit_vectors(vectors, outcomes, names, max_iter=max_iter)
        did_not_move = all(value == START_VALUE for value in fit.values)
        if did_not_move or fit.gradient_norm > 1e-8:
            failures += 1
            continue
        parameters = fit.parameters()
        fits.append(parameters)
        for name in names:
            parameter_samples[name].append(parameters[name])
        theta = theta_values(parameters, family_names)
        theta0.append(theta["theta0"])
        theta1.append(theta["theta1"])

        kappa_values = [
            dataset.tasks[task_id].kappa
            for task_id in chosen
            if task_id in dataset.tasks and math.isfinite(dataset.tasks[task_id].kappa)
        ]
        kappa = statistics.fmean(kappa_values) if kappa_values else math.nan
        for level in sorted(gamma.mean_by_level):
            values = [
                gamma.by_task[task_id][level]
                for task_id in chosen
                if task_id in gamma.by_task and level in gamma.by_task[task_id]
            ]
            if not values or not math.isfinite(kappa):
                continue
            gamma_value = statistics.fmean(values)
            for family in family_names:
                s_value = s_star(
                    parameters.get(f"h0_{family}", math.nan),
                    parameters.get(f"h1_{family}", math.nan),
                    parameters.get("lambda_k", math.nan),
                    gamma_value,
                    kappa,
                )
                c_value = kappa_critical(
                    parameters.get(f"h1_{family}", math.nan),
                    parameters.get("lambda_k", math.nan),
                    gamma_value,
                )
                s_samples.setdefault(level, {}).setdefault(family, []).append(s_value)
                c_samples.setdefault(level, {}).setdefault(family, []).append(c_value)

    return BootstrapResult(
        parameters=parameter_samples,
        theta0=theta0,
        theta1=theta1,
        s_star=s_samples,
        kappa_c=c_samples,
        fits=fits,
        failures=failures,
        B=B,
        seed=seed,
    )


def percentile(values: Sequence[float], probability: float) -> float:
    """Linear-interpolation percentile; infinite values keep their rank."""
    data = sorted(values)
    if not data:
        return math.nan
    if len(data) == 1:
        return data[0]
    position = (len(data) - 1) * probability
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return data[lower]
    fraction = position - lower
    left, right = data[lower], data[upper]
    if math.isinf(left) or math.isinf(right):
        return left if fraction < 0.5 else right
    return left + (right - left) * fraction


def interval(values: Sequence[float]) -> list[float] | None:
    if not values:
        return None
    return [percentile(values, 0.025), percentile(values, 0.975)]


# -------------------------------------------------------------- out of sample


def _fit_lengths(fit_L: int | Sequence[int]) -> tuple[int, ...]:
    if isinstance(fit_L, (list, tuple, set)):
        values = [int(item) for item in fit_L]
    else:
        values = [int(fit_L)]
    ordered = sorted({value for value in values if value > 0})
    if not ordered:
        raise ValueError("fit-L must name at least one positive task length")
    return tuple(ordered)


def fit_mask(rows: Sequence[Row], fit_L: int | Sequence[int]) -> list[Row]:
    """Rows of the fit lengths, plus solo-like rows of every length (lambda_k)."""
    lengths = set(_fit_lengths(fit_L))
    return [row for row in rows if row.L in lengths or row.family is None]


def predict_eta(
    parameters: dict[str, float], row: Row, domains: Sequence[str], design: str = "v1"
) -> float:
    design = _normalise_design(design)
    total = 0.0
    total += parameters.get(f"a_{row.domain}", 0.0)
    total += parameters.get("lambda_k", 0.0) * row.u
    if design == "v2":
        if row.family == "M1":
            total += parameters.get("h0_M1", 0.0) * row.b
            total += parameters.get("h1_M1", 0.0) * row.e
        elif row.family == "M2":
            total += parameters.get("h0_M2", 0.0) * row.b
            total += parameters.get("h1_M2", 0.0) * row.e
            total += parameters.get("delta_M2", 0.0)
        if row.family is not None and row.level != "G0":
            total += parameters.get("delta_plan", 0.0)
        return total
    if row.family == "D":
        total += parameters.get("h0_D", 0.0) * row.b
        total += parameters.get("h1_D", 0.0) * row.e
    elif row.family == "GC":
        total += parameters.get("h0_GC", 0.0) * row.b
        total += parameters.get("h1_GC", 0.0) * row.e
        total += parameters.get("delta_GC", 0.0)
    return total


def predict_probability(
    parameters: dict[str, float], row: Row, domains: Sequence[str], design: str = "v1"
) -> float:
    eta = predict_eta(parameters, row, domains, design)
    return math.exp(-max(eta, ETA_FLOOR))


@dataclass
class PredictionRow:
    task_id: str
    domain: str
    condition: str
    family: str | None
    level: str
    L: int
    n_runs: int
    n_requirements: int
    predicted: float
    observed: float | None
    ci_low: float | None = None
    ci_high: float | None = None

    def error(self) -> float | None:
        if self.observed is None:
            return None
        return abs(self.predicted - self.observed)


def _group_key(run_or_row: dict[str, Any] | Row) -> tuple[str, str, str]:
    if isinstance(run_or_row, Row):
        return (run_or_row.task_id, run_or_row.condition, run_or_row.level)
    return (
        _text(run_or_row.get("task_id")),
        _text(run_or_row.get("condition")),
        _text(run_or_row.get("level")),
    )


def build_predictions(
    dataset: Dataset,
    parameters: dict[str, float],
    predict_L: int,
    *,
    design: str = "v1",
    bootstrap_fits: Sequence[dict[str, float]] | None = None,
) -> list[PredictionRow]:
    design = _normalise_design(design)
    none_label = "G0" if design == "v2" else "S0"
    domains = dataset.domains
    rows_by_key: dict[tuple[str, str, str], list[Row]] = {}
    for row in dataset.rows:
        if row.L != predict_L:
            continue
        rows_by_key.setdefault(_group_key(row), []).append(row)

    runs_by_key: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for run in dataset.runs.values():
        if run.get("L") != predict_L:
            continue
        family = run.get("family")
        if design == "v2":
            if _pipeline_parts(run.get("condition")) is None:
                continue
        elif family is None and not _condition_is_s0(run.get("condition")):
            continue
        key = _group_key(run)
        if key not in rows_by_key:
            continue
        runs_by_key.setdefault(key, []).append(run)

    predictions: list[PredictionRow] = []
    samples_by_key: dict[tuple[str, str, str], list[float]] = {}
    for key in sorted(rows_by_key):
        rows = rows_by_key[key]
        task_id, condition, level = key
        predicted = statistics.fmean(
            predict_probability(parameters, row, domains, design) for row in rows
        )
        runs = runs_by_key.get(key, [])
        observed_values = [
            _float(run.get("rsr"))
            for run in runs
            if _float(run.get("rsr")) == _float(run.get("rsr"))
        ]
        observed = statistics.fmean(observed_values) if observed_values else None
        if bootstrap_fits:
            samples_by_key[key] = [
                statistics.fmean(
                    predict_probability(fit, row, domains, design) for row in rows
                )
                for fit in bootstrap_fits
            ]
        predictions.append(
            PredictionRow(
                task_id=task_id,
                domain=rows[0].domain,
                condition=condition,
                family=rows[0].family,
                level=level,
                L=predict_L,
                n_runs=len(runs),
                n_requirements=len(rows),
                predicted=predicted,
                observed=observed,
            )
        )

    # The CI of the prediction belongs to the reported (condition family,
    # level) mean, not to a single task: for every bootstrap fit average the
    # per-task predictions over the tasks of that group, then take percentiles.
    if bootstrap_fits and samples_by_key:
        keys_by_group: dict[tuple[str, str], list[tuple[str, str, str]]] = {}
        families = {key: next(row.family for row in rows_by_key[key]) for key in rows_by_key}
        for key in sorted(samples_by_key):
            group = (families[key] or none_label, key[2])
            keys_by_group.setdefault(group, []).append(key)
        group_bounds: dict[tuple[str, str], tuple[float, float]] = {}
        for group, keys in keys_by_group.items():
            size = min(len(samples_by_key[key]) for key in keys)
            samples = [
                statistics.fmean(samples_by_key[key][index] for key in keys)
                for index in range(size)
            ]
            bounds = interval(samples)
            if bounds is not None:
                group_bounds[group] = (bounds[0], bounds[1])
        for index, prediction in enumerate(predictions):
            group = (prediction.family or none_label, prediction.level)
            bounds = group_bounds.get(group)
            if bounds is not None:
                predictions[index] = PredictionRow(
                    **{
                        **prediction.__dict__,
                        "ci_low": bounds[0],
                        "ci_high": bounds[1],
                    }
                )

    predictions.sort(key=lambda item: (item.task_id, item.condition, item.level))
    return predictions


@dataclass
class OutOfSample:
    fit: FitResult
    predictions: list[PredictionRow]
    fit_L: int | tuple[int, ...]
    predict_L: int
    bootstrap_fits: list[dict[str, float]]
    bootstrap_failures: int
    design: str = "v1"

    def fit_label(self) -> str:
        if isinstance(self.fit_L, tuple):
            return ",".join(str(item) for item in self.fit_L)
        return str(self.fit_L)


def out_of_sample(
    dataset: Dataset,
    *,
    fit_L: int | Sequence[int],
    predict_L: int,
    B: int = BOOTSTRAP_B,
    seed: int = BOOTSTRAP_SEED,
    design: str = "v1",
) -> OutOfSample:
    design = _normalise_design(design)
    lengths = _fit_lengths(fit_L)
    training = fit_mask(dataset.rows, lengths)
    if not training:
        raise ValueError(f"no requirement rows for fit-L={lengths}")
    domains = sorted({row.domain for row in dataset.rows})
    families = _families_for(design)
    fit = fit_model(training, domains=domains, design=design)
    boot = bootstrap(
        dataset,
        rows=training,
        domains=domains,
        families=families,
        design=design,
        B=B,
        seed=seed,
    )
    predictions = build_predictions(
        dataset,
        fit.parameters(),
        predict_L,
        design=design,
        bootstrap_fits=boot.fits,
    )
    return OutOfSample(
        fit=fit,
        predictions=predictions,
        fit_L=lengths[0] if len(lengths) == 1 else lengths,
        predict_L=predict_L,
        bootstrap_fits=boot.fits,
        bootstrap_failures=boot.failures,
        design=design,
    )


def spearman(left: Sequence[float], right: Sequence[float]) -> float | None:
    if len(left) != len(right) or len(left) < 2:
        return None

    def ranks(values: Sequence[float]) -> list[float]:
        order = sorted(range(len(values)), key=lambda index: values[index])
        result = [0.0] * len(values)
        position = 0
        while position < len(order):
            end = position
            while end + 1 < len(order) and values[order[end + 1]] == values[order[position]]:
                end += 1
            average = (position + end) / 2.0 + 1.0
            for index in range(position, end + 1):
                result[order[index]] = average
            position = end + 1
        return result

    left_ranks, right_ranks = ranks(left), ranks(right)
    mean_left = statistics.fmean(left_ranks)
    mean_right = statistics.fmean(right_ranks)
    numerator = sum(
        (a - mean_left) * (b - mean_right)
        for a, b in zip(left_ranks, right_ranks)
    )
    denominator = math.sqrt(
        sum((a - mean_left) ** 2 for a in left_ranks)
        * sum((b - mean_right) ** 2 for b in right_ranks)
    )
    if denominator == 0.0:
        return None
    return numerator / denominator


# --------------------------------------------------------------- T8 (E23)

T8_BOOTSTRAP_B = BOOTSTRAP_B
T8_BOOTSTRAP_SEED = BOOTSTRAP_SEED


def _level_task_rsr(dataset: Dataset) -> dict[str, dict[str, dict[str, float]]]:
    """level → task → mode → mean run RSR (integrity-ok pipeline runs)."""
    accumulated: dict[str, dict[str, dict[str, list[float]]]] = {}
    for run in dataset.runs.values():
        parts = _pipeline_parts(run.get("condition"))
        if parts is None:
            continue
        level, review_mode = parts
        task_id = _text(run.get("task_id"))
        rsr = _float(run.get("rsr"))
        if not task_id or rsr != rsr:
            continue
        accumulated.setdefault(level, {}).setdefault(task_id, {}).setdefault(
            review_mode, []
        ).append(rsr)
    result: dict[str, dict[str, dict[str, float]]] = {}
    for level, tasks in accumulated.items():
        result[level] = {
            task_id: {
                mode: statistics.fmean(values)
                for mode, values in modes.items()
                if values
            }
            for task_id, modes in tasks.items()
        }
    return result


def level_sizes(dataset: Dataset) -> dict[str, float]:
    """Mean subtask size s per level; G0 uses L (u = (L + 1) / 2)."""
    sizes: dict[str, list[float]] = {}
    for row in dataset.rows:
        sizes.setdefault(row.level, []).append(2.0 * row.u - 1.0)
    return {
        level: statistics.fmean(values)
        for level, values in sorted(sizes.items())
        if values
    }


def t8_interaction(
    dataset: Dataset,
    *,
    B: int = T8_BOOTSTRAP_B,
    seed: int = T8_BOOTSTRAP_SEED,
) -> dict[str, Any]:
    """Observed RSR(M2) − RSR(M1) per level, its bootstrap CI and Spearman ρ.

    The interaction is computed over tasks that have both modes at a level, so
    the two modes are paired within a task.  The bootstrap resamples tasks
    with replacement; the CI is the 2.5–97.5 percentile interval.
    """
    by_level = _level_task_rsr(dataset)
    sizes = level_sizes(dataset)
    task_ids = sorted({row.task_id for row in dataset.rows})
    rng = random.Random(seed)
    interactions: dict[str, dict[str, Any]] = {}
    for level in sorted(by_level):
        tasks = by_level[level]
        paired = [
            values["M2"] - values["M1"]
            for values in tasks.values()
            if "M1" in values and "M2" in values
        ]
        if not paired:
            continue
        samples: list[float] = []
        for _ in range(B):
            chosen = [task_ids[rng.randrange(len(task_ids))] for _ in range(len(task_ids))]
            values = [
                by_level[level][task_id]["M2"] - by_level[level][task_id]["M1"]
                for task_id in chosen
                if task_id in by_level[level]
                and "M1" in by_level[level][task_id]
                and "M2" in by_level[level][task_id]
            ]
            if values:
                samples.append(statistics.fmean(values))
        bounds = interval(samples) if samples else None
        interactions[level] = {
            "observed": statistics.fmean(paired),
            "ci_low": bounds[0] if bounds else None,
            "ci_high": bounds[1] if bounds else None,
            "n_tasks": len(paired),
            "s": sizes.get(level),
        }
    with_size = [
        (row["s"], row["observed"])
        for level, row in sorted(interactions.items())
        if row.get("s") and row["s"] > 0
    ]
    correlation = (
        spearman([math.log(size) for size, _ in with_size], [value for _, value in with_size])
        if len(with_size) >= 2
        else None
    )
    return {
        "interaction": interactions,
        "spearman_log_s": correlation,
        "B": B,
        "seed": seed,
    }


# --------------------------------------------------------------------- output


def _grouped_predictions(
    predictions: Sequence[PredictionRow], none_label: str = "S0"
) -> dict[str, dict[str, list[PredictionRow]]]:
    grouped: dict[str, dict[str, list[PredictionRow]]] = {}
    for prediction in predictions:
        # The condition family (D/GC in v1, M1/M2 in v2) is the factor; the
        # level is reported separately.  Free-plan and @level rows of the same
        # family share a curve, which is what §4 asks to compare across levels.
        condition = prediction.family or none_label
        grouped.setdefault(condition, {}).setdefault(prediction.level, []).append(prediction)
    return grouped


def prediction_tables(
    predictions: Sequence[PredictionRow], none_label: str = "S0"
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Per condition/level means and per-condition aggregate quality."""
    grouped = _grouped_predictions(predictions, none_label)
    detail: list[dict[str, Any]] = []
    summary: list[dict[str, Any]] = []
    for condition in sorted(grouped):
        levels = grouped[condition]
        errors: list[float] = []
        for level in sorted(levels):
            items = levels[level]
            predicted = statistics.fmean(item.predicted for item in items)
            observed_values = [item.observed for item in items if item.observed is not None]
            observed = statistics.fmean(observed_values) if observed_values else None
            lows = [item.ci_low for item in items if item.ci_low is not None]
            highs = [item.ci_high for item in items if item.ci_high is not None]
            level_errors = [item.error() for item in items if item.error() is not None]
            error = abs(predicted - observed) if observed is not None else None
            if error is not None:
                errors.append(error)
            detail.append(
                {
                    "condition": condition,
                    "level": level,
                    "n_tasks": len(items),
                    "predicted": predicted,
                    "ci_low": min(lows) if lows else None,
                    "ci_high": max(highs) if highs else None,
                    "observed": observed,
                    "abs_error": error,
                    "task_mae": statistics.fmean(level_errors) if level_errors else None,
                }
            )
        paired = [
            (detail_row["predicted"], detail_row["observed"])
            for detail_row in detail
            if detail_row["condition"] == condition and detail_row["observed"] is not None
        ]
        correlation = (
            spearman([item[0] for item in paired], [item[1] for item in paired])
            if paired
            else None
        )
        predicted_best = max(
            (row for row in detail if row["condition"] == condition),
            key=lambda row: row["predicted"],
        )["level"]
        observed_rows = [
            row
            for row in detail
            if row["condition"] == condition and row["observed"] is not None
        ]
        observed_best = (
            max(observed_rows, key=lambda row: row["observed"])["level"]
            if observed_rows
            else None
        )
        summary.append(
            {
                "condition": condition,
                "mae": statistics.fmean(errors) if errors else None,
                "spearman": correlation,
                "predicted_argmax": predicted_best,
                "observed_argmax": observed_best,
                "levels": len(levels),
            }
        )
    return detail, summary


def _markdown_table(header: Sequence[str], rows: Iterable[Sequence[Any]]) -> list[str]:
    result = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    for row in rows:
        result.append("| " + " | ".join(_fmt(item) for item in row) + " |")
    return result


def render_summary(
    dataset: Dataset,
    fit: FitResult,
    boot: BootstrapResult | None,
    gamma: GammaTable,
    quantities: dict[str, Any],
    oos: OutOfSample | None,
    *,
    design: str = "v1",
    families: Sequence[str] = FAMILIES,
    t8: dict[str, Any] | None = None,
    context: str = "F",
) -> str:
    design = _normalise_design(design)
    title = "# Theory fit (E23, design v2)" if design == "v2" else "# Theory fit (E19)"
    lines = [
        title,
        "",
        f"Requirement rows: {len(dataset.rows)}; tasks: {len(dataset.tasks)}; "
        f"skipped rows: {dataset.skipped}.",
        "",
    ]
    if design == "v2":
        lines.extend([f"Context: {context}.", ""])
    lines.extend(["## Convergence", ""])
    lines.extend(
        _markdown_table(
            ["rows", "iterations", "gradient norm", "log-likelihood"],
            [[fit.n_rows, fit.iterations, fit.gradient_norm, fit.loglik]],
        )
    )
    lines.extend(["", "## Parameters", ""])
    parameter_rows = [
        [name, value, None if boot is None else interval(boot.parameters.get(name, []))]
        for name, value in fit.parameters().items()
    ]
    formatted_parameters = []
    for name, value, bounds in parameter_rows:
        if bounds is None:
            formatted_parameters.append([name, value, "—"])
        else:
            formatted_parameters.append([name, value, f"{_fmt(bounds[0])}–{_fmt(bounds[1])}"])
    lines.extend(_markdown_table(["parameter", "estimate", "95 % CI"], formatted_parameters))

    lines.extend(["", "## Derived quantities", ""])
    theta = quantities["theta"]
    theta_rows = []
    for key in ("theta0", "theta1"):
        value = theta.get(key)
        if boot is None:
            bounds = None
        else:
            bounds = interval([item for item in (boot.theta0 if key == "theta0" else boot.theta1) if item is not None])
        theta_rows.append([key, value, "—" if bounds is None else f"{_fmt(bounds[0])}–{_fmt(bounds[1])}"])
    lines.extend(_markdown_table(["quantity", "estimate", "95 % CI"], theta_rows))
    lines.extend(
        [
            "",
            f"Mean numeric kappa: {_fmt(quantities.get('kappa'))}.",
            "",
            "Theory T1–T3: `L* = s*`; an infinite `s*` means no split beats one executor.",
            "",
        ]
    )

    levels = sorted(gamma.mean_by_level)
    if levels:
        gamma_rows = []
        for level in levels:
            gamma_value = gamma.mean_by_level[level]
            s_values = quantities["s_star"].get(level, {})
            c_values = quantities["kappa_c"].get(level, {})
            gamma_rows.append(
                [level, gamma_value]
                + [s_values.get(family) for family in families]
                + [c_values.get(family) for family in families]
            )
        header = ["level", "mean gamma"]
        header.extend(f"s* {family}" for family in families)
        header.extend(f"kappa_c {family}" for family in families)
        lines.extend(_markdown_table(header, gamma_rows))
    else:
        lines.append("No plan gamma values were found.")

    if gamma.by_task:
        lines.extend(["", "## Gamma per task and level", ""])
        gamma_rows = [
            [task_id, level, value]
            for task_id in sorted(gamma.by_task)
            for level, value in sorted(gamma.by_task[task_id].items())
        ]
        lines.extend(_markdown_table(["task", "level", "gamma"], gamma_rows))

    if oos is not None:
        lines.extend(
            [
                "",
                f"## Out-of-sample predictions (fit L = {oos.fit_label()}, "
                f"predict L = {oos.predict_L})",
                "",
            ]
        )
        none_label = "G0" if design == "v2" else "S0"
        detail, summary = prediction_tables(oos.predictions, none_label)
        detail_rows = [
            [
                row["condition"],
                row["level"],
                row["n_tasks"],
                row["predicted"],
                "—" if row["ci_low"] is None or row["ci_high"] is None else f"{_fmt(row['ci_low'])}–{_fmt(row['ci_high'])}",
                row["observed"],
                row["abs_error"],
            ]
            for row in detail
        ]
        lines.extend(
            _markdown_table(
                ["condition", "level", "tasks", "predicted RSR", "95 % CI", "observed RSR", "abs error"],
                detail_rows,
            )
        )
        lines.extend(["", "### Prediction quality", ""])
        summary_rows = [
            [row["condition"], row["levels"], row["mae"], row["spearman"], row["predicted_argmax"], row["observed_argmax"]]
            for row in summary
        ]
        lines.extend(
            _markdown_table(
                ["condition", "levels", "mean abs error", "Spearman", "predicted arg-max", "observed arg-max"],
                summary_rows,
            )
        )
        lines.extend(
            [
                "",
                f"Out-of-sample fit: {oos.fit.iterations} iterations, "
                f"gradient norm {_fmt(oos.fit.gradient_norm)}, {oos.fit.n_rows} training rows; "
                f"bootstrap failures: {oos.bootstrap_failures}.",
            ]
        )

    if t8 is not None:
        lines.extend(["", "## T8 review interaction (M2 − M1)", ""])
        interaction = t8.get("interaction") or {}
        if interaction:
            rows = []
            for level in sorted(interaction):
                row = interaction[level]
                bounds = (
                    "—"
                    if row.get("ci_low") is None or row.get("ci_high") is None
                    else f"{_fmt(row['ci_low'])}–{_fmt(row['ci_high'])}"
                )
                rows.append(
                    [level, row.get("s"), row.get("observed"), bounds, row.get("n_tasks")]
                )
            lines.extend(
                _markdown_table(
                    ["level", "mean s", "RSR(M2) − RSR(M1)", "95 % CI", "tasks"], rows
                )
            )
            lines.extend(
                [
                    "",
                    f"Spearman ρ(interaction, log s) = "
                    f"{_fmt(t8.get('spearman_log_s'))} (expected negative).",
                ]
            )
        else:
            lines.append("No paired M1/M2 tasks were found.")
        lines.append(
            f"B = {t8.get('B')} task bootstrap, seed = {t8.get('seed')}."
        )

    if boot is not None:
        lines.extend(["", "## Bootstrap", ""])
        lines.append(
            f"B = {boot.B}, seed = {boot.seed}, failures = {boot.failures}, "
            f"B_effective = {boot.B_effective}. "
            "95 % percentile intervals use task resampling."
        )
    lines.append("")
    return "\n".join(lines)


# ----------------------------------------------------------------------- API


def run_analysis(
    results_dir: Path,
    tasks_root: Path,
    plans_root: Path,
    out_dir: Path,
    *,
    fit_L: int | Sequence[int] = 16,
    predict_L: int = 24,
    B: int = BOOTSTRAP_B,
    seed: int = BOOTSTRAP_SEED,
    design: str = "v1",
    context: str = "F",
) -> dict[str, Any]:
    design = _normalise_design(design)
    context = _normalise_context(context)
    families = _families_for(design)
    dataset = load_dataset(results_dir, tasks_root, design=design, context=context)
    if not dataset.rows:
        raise ValueError(f"no usable requirement rows under {results_dir}")
    fit = fit_model(dataset.rows, domains=dataset.domains, design=design)
    gamma = gamma_table_v2(dataset, plans_root) if design == "v2" else gamma_table(dataset, plans_root)
    kappa = mean_kappa(dataset)
    boot = bootstrap(
        dataset,
        gamma=gamma,
        families=families,
        design=design,
        B=B,
        seed=seed,
    )
    quantities = derived_quantities(
        fit.parameters(), gamma.mean_by_level, kappa or 0.0, families=families
    )
    oos = out_of_sample(
        dataset,
        fit_L=fit_L,
        predict_L=predict_L,
        B=B,
        seed=seed,
        design=design,
    )
    t8 = t8_interaction(dataset, B=B, seed=seed) if design == "v2" else None

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    parameter_ci = {
        name: interval(values) for name, values in boot.parameters.items()
    }
    payload = {
        "design": design,
        "n_rows": len(dataset.rows),
        "n_tasks": len(dataset.tasks),
        "n_skipped": dataset.skipped,
        "estimates": fit.parameters(),
        "ci95": {
            "parameters": parameter_ci,
            "theta0": interval([value for value in boot.theta0 if value is not None]),
            "theta1": interval([value for value in boot.theta1 if value is not None]),
            "s_star": {
                level: {
                    family: interval(values)
                    for family, values in sorted(level_families.items())
                }
                for level, level_families in sorted(boot.s_star.items())
            },
            "kappa_c": {
                level: {
                    family: interval(values)
                    for family, values in sorted(level_families.items())
                }
                for level, level_families in sorted(boot.kappa_c.items())
            },
        },
        "convergence": {
            "iterations": fit.iterations,
            "gradient_norm": fit.gradient_norm,
            "loglik": fit.loglik,
        },
        "theta": quantities["theta"],
        "kappa_mean": quantities["kappa"],
        "gamma_mean": gamma.mean_by_level,
        "gamma_by_task": gamma.values(),
        "s_star": quantities["s_star"],
        "kappa_c": quantities["kappa_c"],
        "bootstrap": {
            "B": boot.B,
            "seed": boot.seed,
            "failures": boot.failures,
        },
        "out_of_sample": {
            "fit_L": oos.fit_L,
            "predict_L": oos.predict_L,
            "convergence": {
                "iterations": oos.fit.iterations,
                "gradient_norm": oos.fit.gradient_norm,
                "loglik": oos.fit.loglik,
                "n_rows": oos.fit.n_rows,
            },
            "bootstrap_failures": oos.bootstrap_failures,
        },
    }
    if t8 is not None:
        payload["t8"] = t8
    if design == "v2":
        payload["context"] = context
    (out_dir / "theory_params.json").write_text(
        json.dumps(_json_value(payload), indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    prediction_fields = [
        "task_id",
        "domain",
        "L",
        "condition",
        "family",
        "level",
        "n_runs",
        "n_requirements",
        "predicted_rsr",
        "observed_rsr",
        "abs_error",
        "predicted_ci_low",
        "predicted_ci_high",
    ]
    if design == "v2":
        prediction_fields.insert(4, "context")
    prediction_rows = []
    for prediction in oos.predictions:
        row = {
            "task_id": prediction.task_id,
            "domain": prediction.domain,
            "L": prediction.L,
            "condition": prediction.condition,
            "family": prediction.family,
            "level": prediction.level,
            "n_runs": prediction.n_runs,
            "n_requirements": prediction.n_requirements,
            "predicted_rsr": prediction.predicted,
            "observed_rsr": prediction.observed,
            "abs_error": prediction.error(),
            "predicted_ci_low": prediction.ci_low,
            "predicted_ci_high": prediction.ci_high,
        }
        if design == "v2":
            row["context"] = _condition_context(prediction.condition)
        prediction_rows.append(row)
    _write_csv(out_dir / "theory_predictions.csv", prediction_fields, prediction_rows)
    (out_dir / "theory_summary.md").write_text(
        render_summary(
            dataset,
            fit,
            boot,
            gamma,
            quantities,
            oos,
            design=design,
            families=families,
            t8=t8,
            context=context,
        ),
        encoding="utf-8",
    )
    return {
        "rows": len(dataset.rows),
        "tasks": len(dataset.tasks),
        "parameters": len(fit.names),
        "predictions": len(oos.predictions),
        "design": design,
        "out": str(out_dir),
    }


# ------------------------------------------------------------------------ CLI


def _fit_lengths_argument(value: str) -> tuple[int, ...]:
    return _fit_lengths([item for item in value.replace(" ", "").split(",") if item])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m analysis.theory",
        description="Fit the granularity theory and predict out of sample (E19/E23).",
    )
    parser.add_argument("--results", required=True, help="directory with runs.csv and requirements.csv")
    parser.add_argument("--tasks-root", required=True, help="tasks_out/ holding <task_id>/meta.json")
    parser.add_argument("--plans-root", required=True, help="plans/ holding <task_id>/<level>/subtasks.json")
    parser.add_argument("--out", required=True, help="output directory")
    parser.add_argument(
        "--design",
        choices=DESIGNS,
        default="v1",
        help="v1 = mode-A D/GC model (default); v2 = pipeline Gx/M1|M2 model",
    )
    parser.add_argument(
        "--fit-L",
        type=_fit_lengths_argument,
        default=(16,),
        help="task length(s) used for fitting, e.g. 16 or 8,16 (default 16)",
    )
    parser.add_argument("--predict-L", type=int, default=24, help="task length to predict (default 24)")
    parser.add_argument(
        "--context",
        choices=CONTEXTS,
        default="F",
        help="design-v2 context factor: F = full specification (default), T = ticket "
        "slices plus the G0/G1 references",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    summary = run_analysis(
        Path(args.results),
        Path(args.tasks_root),
        Path(args.plans_root),
        Path(args.out),
        fit_L=args.fit_L,
        predict_L=args.predict_L,
        design=args.design,
        context=args.context,
    )
    print(
        f"theory: {summary['rows']} rows, {summary['tasks']} tasks, "
        f"{summary['predictions']} predictions → {summary['out']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
