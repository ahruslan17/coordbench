"""Static architecture metrics of one archived solution (E18).

The module reads the final ``work`` snapshot of a run. Code is every ``*.py``
file outside ``tests/``, ``plan/`` and hidden directories. The import graph
contains only modules of the task's facade package (the top-level package of
the starting repository); size and duplication see all code files.

Everything here is standard library only. The functions are pure apart from
reading source files and, for the seam metrics, the archive's git history and
bus channel through :mod:`analysis.metrics`.
"""

from __future__ import annotations

import ast
import hashlib
import io
import tokenize
from collections import defaultdict
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Sequence

from . import archive as archive_lib
from . import clones as clones_lib
from . import metrics as metrics_lib

K = 25
WINDOW = 40
SKIP_PARTS = {"tests", "plan", "hidden", "__pycache__"}

METRIC_FIELDS = (
    "n_modules",
    "loc",
    "mean_module_loc",
    "max_module_loc",
    "n_edges",
    "density",
    "max_fan_in",
    "max_fan_out",
    "n_cycles",
    "largest_scc",
    "cc_mean",
    "cc_max",
    "n_functions",
    "dup_share",
    "files_multi_subtask",
    "share_multi_subtask",
)


# -------------------------------------------------------------------- file set


def _skipped(relative: Path) -> bool:
    return any(
        part in SKIP_PARTS or part.startswith(".") for part in relative.parts
    )


def is_code_path(value: str | Path) -> bool:
    """True for a ``*.py`` path outside tests/plan/hidden directories."""
    parts = [
        part
        for part in PurePosixPath(str(value).replace("\\", "/")).parts
        if part not in ("", ".")
    ]
    if not parts or not parts[-1].endswith(".py"):
        return False
    return not any(part in SKIP_PARTS or part.startswith(".") for part in parts)


def code_files(work: Path) -> list[Path]:
    """Code files of a work tree, relative to it and sorted."""
    root = Path(work)
    if not root.is_dir():
        return []
    found: list[Path] = []
    for path in sorted(root.rglob("*.py")):
        if not path.is_file():
            continue
        try:
            relative = path.relative_to(root)
        except ValueError:
            continue
        if not _skipped(relative):
            found.append(relative)
    return found


def _read(work: Path, relative: Path) -> str:
    try:
        return (Path(work) / relative).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


# -------------------------------------------------------------------- package


def detect_package(work: Path, files: Sequence[Path] | None = None) -> str | None:
    """Top-level package of the starting repository, as found in the snapshot.

    A single top-level package is the facade. When a solution contains more
    than one, the package with the most modules wins; ties fall back to the
    alphabetically first name, so output stays deterministic.
    """
    root = Path(work)
    if files is None:
        files = code_files(root)
    counts: dict[str, int] = defaultdict(int)
    for relative in files:
        if len(relative.parts) < 2:
            continue
        candidate = relative.parts[0]
        if (root / candidate / "__init__.py").is_file():
            counts[candidate] += 1
    if not counts:
        return None
    return min(counts, key=lambda name: (-counts[name], name))


def _module_names(files: Sequence[Path], package: str | None) -> dict[Path, str]:
    """Relative path -> dotted module name for modules inside ``package``."""
    if not package:
        return {}
    result: dict[Path, str] = {}
    for relative in files:
        if relative.parts[0] != package:
            continue
        parts = list(relative.with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        result[relative] = ".".join(parts)
    return result


def _is_package_module(relative: Path) -> bool:
    return relative.name == "__init__.py"


def _package_of(module: str, is_package: bool) -> str:
    return module if is_package else module.rpartition(".")[0]


def _relative_base(module: str, is_package: bool, level: int) -> str | None:
    if level <= 0:
        return None
    package = _package_of(module, is_package)
    parts = package.split(".") if package else []
    keep = len(parts) - (level - 1)
    if keep < 0:
        return None
    return ".".join(parts[:keep])


# --------------------------------------------------------------------- imports


def _import_targets(
    node: ast.AST, module: str, is_package: bool, modules: set[str]
) -> set[str]:
    resolved: set[str] = set()
    if isinstance(node, ast.Import):
        for alias in node.names:
            if alias.name in modules:
                resolved.add(alias.name)
        return resolved

    if not isinstance(node, ast.ImportFrom):
        return resolved

    base = _relative_base(module, is_package, node.level)
    if node.level and base is None:
        return resolved
    if node.module:
        base = f"{base}.{node.module}" if base else node.module
    if base is None:
        return resolved

    for alias in node.names:
        if alias.name == "*":
            if base in modules:
                resolved.add(base)
            continue
        candidate = f"{base}.{alias.name}" if base else alias.name
        if candidate in modules:
            resolved.add(candidate)
        elif base in modules:
            resolved.add(base)
    return resolved


def import_graph(
    work: Path,
    files: Sequence[Path] | None = None,
    package: str | None = None,
) -> dict[str, Any]:
    """Nodes and intra-package edges of the facade package."""
    root = Path(work)
    if files is None:
        files = code_files(root)
    if package is None:
        package = detect_package(root, files)
    named = _module_names(files, package)
    modules = set(named.values())
    edges: set[tuple[str, str]] = set()
    for relative, module in sorted(named.items()):
        source = _read(root, relative)
        try:
            tree = ast.parse(source, filename=str(relative))
        except (SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            for target in _import_targets(
                node, module, _is_package_module(relative), modules
            ):
                if target != module:
                    edges.add((module, target))
    return {"nodes": sorted(modules), "edges": sorted(edges)}


def _strong_components(
    nodes: Sequence[str], edges: Iterable[tuple[str, str]]
) -> list[list[str]]:
    """Kosaraju's algorithm, iterative and deterministic."""
    adjacency: dict[str, list[str]] = {node: [] for node in nodes}
    reverse: dict[str, list[str]] = {node: [] for node in nodes}
    for source, target in edges:
        adjacency[source].append(target)
        reverse[target].append(source)
    for values in adjacency.values():
        values.sort()
    for values in reverse.values():
        values.sort()

    visited: set[str] = set()
    order: list[str] = []
    for start in nodes:
        if start in visited:
            continue
        stack: list[tuple[str, int]] = [(start, 0)]
        visited.add(start)
        while stack:
            node, index = stack[-1]
            if index < len(adjacency[node]):
                neighbour = adjacency[node][index]
                stack[-1] = (node, index + 1)
                if neighbour not in visited:
                    visited.add(neighbour)
                    stack.append((neighbour, 0))
            else:
                order.append(node)
                stack.pop()

    assigned: set[str] = set()
    components: list[list[str]] = []
    for start in reversed(order):
        if start in assigned:
            continue
        component: list[str] = []
        stack = [start]
        assigned.add(start)
        while stack:
            node = stack.pop()
            component.append(node)
            for neighbour in reversed(reverse[node]):
                if neighbour not in assigned:
                    assigned.add(neighbour)
                    stack.append(neighbour)
        components.append(sorted(component))
    return components


def graph_metrics(nodes: Sequence[str], edges: Iterable[tuple[str, str]]) -> dict[str, Any]:
    node_list = sorted(set(nodes))
    edge_set = {(left, right) for left, right in edges if left != right}
    count = len(node_list)
    indegree = {node: 0 for node in node_list}
    outdegree = {node: 0 for node in node_list}
    for left, right in edge_set:
        if left in outdegree and right in indegree:
            outdegree[left] += 1
            indegree[right] += 1
    components = _strong_components(node_list, edge_set)
    return {
        "n_edges": len(edge_set),
        "density": (
            round(len(edge_set) / (count * (count - 1)), 6) if count > 1 else 0.0
        ),
        "max_fan_in": max(indegree.values()) if indegree else 0,
        "max_fan_out": max(outdegree.values()) if outdegree else 0,
        "n_cycles": sum(1 for component in components if len(component) > 1),
        "largest_scc": max((len(component) for component in components), default=0),
    }


# ------------------------------------------------------------------ complexity


def _decision_points(node: ast.AST) -> int:
    """McCabe increment of one AST node, excluding nested function bodies."""
    if isinstance(
        node,
        (
            ast.If,
            ast.For,
            ast.AsyncFor,
            ast.While,
            ast.ExceptHandler,
            ast.IfExp,
        ),
    ):
        return 1
    if isinstance(node, ast.comprehension):
        return len(node.ifs)
    if isinstance(node, ast.BoolOp):
        return max(0, len(node.values) - 1)
    if isinstance(node, ast.match_case):
        return 1
    return 0


def function_complexities(source: str, filename: str = "<unknown>") -> list[int]:
    """McCabe complexity of every function and method in one module."""
    try:
        tree = ast.parse(source, filename=filename)
    except (SyntaxError, ValueError):
        return []

    functions = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    result: list[int] = []
    for function in functions:
        complexity = 1
        stack: list[ast.AST] = list(function.body)
        while stack:
            child = stack.pop()
            if isinstance(
                child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
            ):
                # Nested definitions are measured as their own functions.
                continue
            complexity += _decision_points(child)
            stack.extend(ast.iter_child_nodes(child))
        result.append(complexity)
    return result


def complexity_metrics(values: Sequence[int]) -> dict[str, Any]:
    if not values:
        return {"cc_mean": 0.0, "cc_max": 0, "n_functions": 0}
    return {
        "cc_mean": round(sum(values) / len(values), 6),
        "cc_max": max(values),
        "n_functions": len(values),
    }


# -------------------------------------------------------------------- size/loc


def _code_line_count(source: str) -> int:
    """Non-blank physical lines that contain at least one non-comment token."""
    marked: set[int] = set()
    try:
        stream = tokenize.generate_tokens(io.StringIO(source).readline)
        for token in stream:
            if token.type in (
                tokenize.ENCODING,
                tokenize.NL,
                tokenize.NEWLINE,
                tokenize.INDENT,
                tokenize.DEDENT,
                tokenize.ENDMARKER,
                tokenize.COMMENT,
            ):
                continue
            marked.update(range(token.start[0], token.end[0] + 1))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return sum(
            1
            for line in source.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
    lines = source.splitlines()
    return sum(
        1
        for number in marked
        if 0 < number <= len(lines) and lines[number - 1].strip()
    )


def size_metrics(work: Path, files: Sequence[Path] | None = None) -> dict[str, Any]:
    root = Path(work)
    if files is None:
        files = code_files(root)
    sizes = [_code_line_count(_read(root, relative)) for relative in files]
    total = sum(sizes)
    count = len(sizes)
    return {
        "n_modules": count,
        "loc": total,
        "mean_module_loc": round(total / count, 6) if count else 0.0,
        "max_module_loc": max(sizes) if sizes else 0,
    }


# ----------------------------------------------------------------- duplication


def _digest(tokens: Sequence[str]) -> bytes:
    return hashlib.blake2b(
        "\x1f".join(tokens).encode("utf-8", "surrogatepass"), digest_size=8
    ).digest()


def winnow_occurrences(tokens: Sequence[str]) -> list[tuple[bytes, int]]:
    """Winnowing positions (fingerprint, token offset) of one token stream."""
    if not tokens:
        return []
    if len(tokens) < K:
        return [(_digest(tokens), 0)]
    grams = [(_digest(tokens[index:index + K]), index) for index in range(len(tokens) - K + 1)]
    if len(grams) <= WINDOW:
        return grams
    selected: list[tuple[bytes, int]] = []
    for start in range(len(grams) - WINDOW + 1):
        selected.append(min(grams[start:start + WINDOW], key=lambda item: item[0]))
    return selected


def _duplicated(places: Sequence[tuple[str, int]]) -> bool:
    if len(places) < 2:
        return False
    files = {name for name, _ in places}
    if len(files) > 1:
        return True
    positions = sorted(position for _, position in places)
    return any(
        positions[index + 1] - positions[index] >= K
        for index in range(len(positions) - 1)
    )


def duplication_share(work: Path, files: Sequence[Path] | None = None) -> float:
    """Share of distinct fingerprints that occur in two independent places."""
    root = Path(work)
    if files is None:
        files = code_files(root)
    places: dict[bytes, list[tuple[str, int]]] = defaultdict(list)
    for relative in files:
        tokens = clones_lib.normalise_tokens(_read(root, relative))
        for fingerprint, position in winnow_occurrences(tokens):
            places[fingerprint].append((str(relative), position))
    if not places:
        return 0.0
    duplicated = sum(1 for occurrences in places.values() if _duplicated(occurrences))
    return round(duplicated / len(places), 6)


# ----------------------------------------------------------------------- seams


def _seam_metrics(
    archive: Path | None, work: Path, condition: str, meta: dict[str, Any]
) -> dict[str, Any]:
    empty = {"files_multi_subtask": None, "share_multi_subtask": None}
    if archive is None:
        return empty
    plan = metrics_lib.load_plan(work)
    multi_agent = (
        bool(plan)
        and not archive_lib.condition_is_solo(condition, str(meta.get("mode") or ""))
        and not archive_lib.condition_is_planner(condition)
    )
    if not multi_agent:
        return empty

    _touched, files_by_subtask = metrics_lib.applied_subtasks(
        Path(archive), Path(work), plan
    )
    subtasks_by_file: dict[str, set[str]] = defaultdict(set)
    for subtask_id, files in files_by_subtask.items():
        for value in files:
            if is_code_path(value):
                subtasks_by_file[str(value)].add(subtask_id)
    total = len(subtasks_by_file)
    multi = sum(1 for subtasks in subtasks_by_file.values() if len(subtasks) > 1)
    return {
        "files_multi_subtask": multi,
        "share_multi_subtask": round(multi / total, 6) if total else 0.0,
    }


# ---------------------------------------------------------------------- public


def compute_arch(
    work: Path | None,
    *,
    archive: Path | None = None,
    condition: str = "",
    meta: dict[str, Any] | None = None,
    package: str | None = None,
) -> dict[str, Any]:
    """Every ``arch_*`` metric of one final work snapshot.

    ``archive``, ``condition`` and ``meta`` are only needed for the multi-agent
    seam metrics. A missing work tree yields ``None`` for every metric so the
    collector can distinguish "not archived" from a measured zero.
    """
    if work is None or not Path(work).is_dir():
        return {field: None for field in METRIC_FIELDS}

    root = Path(work)
    files = code_files(root)
    package_name = package if package is not None else detect_package(root, files)

    size = size_metrics(root, files)
    graph = import_graph(root, files, package_name)
    graph_values = graph_metrics(graph["nodes"], graph["edges"])

    complexities: list[int] = []
    for relative in files:
        complexities.extend(
            function_complexities(_read(root, relative), filename=str(relative))
        )
    complexity = complexity_metrics(complexities)

    seams = _seam_metrics(
        Path(archive) if archive is not None else None,
        root,
        condition,
        meta or {},
    )

    return {
        **size,
        **graph_values,
        **complexity,
        "dup_share": duplication_share(root, files),
        **seams,
    }


__all__ = [
    "K",
    "METRIC_FIELDS",
    "WINDOW",
    "code_files",
    "complexity_metrics",
    "compute_arch",
    "detect_package",
    "duplication_share",
    "function_complexities",
    "graph_metrics",
    "import_graph",
    "is_code_path",
    "size_metrics",
    "winnow_occurrences",
]
