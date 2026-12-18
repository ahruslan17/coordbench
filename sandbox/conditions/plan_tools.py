#!/usr/bin/env python3
"""Plan artefacts of track Б: validation, graph fragments and contract lookup.

Installed in the Opus sandbox as ``/opt/bus/plan`` (E14 §1). It only reads and
writes files under a plan directory; it never needs the network or a model.

    python plan_tools.py validate [--fine] [--spec FILE] [--plan DIR]
    python plan_tools.py fragment <subtask id> [--plan DIR]
    python plan_tools.py contracts <subtask id> [--plan DIR]
    python plan_tools.py coarsen <fine dir> <out root>

A plan directory holds ``subtasks.json``, ``graph.json``, ``graph/<subtask id>.json``
and ``contracts/`` (see ``schemas/`` for the shapes). ``--plan`` defaults to
``./plan``. ``validate`` normalises requirement identifiers to integers and, when
``spec.md`` is available, checks that they name existing requirements.
``validate --fine`` additionally checks the one-subtask-per-requirement shape of an
APLAN-FINE plan. ``coarsen`` derives the s1/s2/s4/s8/all levels from plan artefacts
alone; it is fully deterministic.
"""

from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Sequence

SUBTASKS = "subtasks.json"
GRAPH = "graph.json"
GRAPH_DIR = "graph"
CONTRACTS = "contracts"
CONTRACTS_INDEX = "index.json"
DEFAULT_PLAN = "./plan"

REQUIREMENT_RE = re.compile(r"^\s*(?:requirement\s*|r\s*)?(\d+)\s*$", re.IGNORECASE)
CROSSCUTTING_RE = re.compile(r"^[RG]\d+$", re.IGNORECASE)
SPEC_REQUIREMENT_RE = re.compile(r"^### Requirement (\d+):", re.MULTILINE)


class PlanError(ValueError):
    """A plan artefact is missing or does not match its schema."""


# --------------------------------------------------------------------- loading


def read_json(path: Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise PlanError(f"cannot read {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise PlanError(f"{path} is not valid JSON: {exc}") from exc


def require(condition: bool, message: str) -> None:
    if not condition:
        raise PlanError(message)


def normalise_requirement(value: Any) -> int:
    """``2``, ``"2"``, ``"Requirement 2"`` and ``"R2"`` all become ``2``."""
    if isinstance(value, bool):
        raise PlanError(f"invalid requirement identifier: {value!r}")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str):
        match = REQUIREMENT_RE.match(value)
        if match is None:
            raise PlanError(f"invalid requirement identifier: {value!r}")
        number = int(match.group(1))
    else:
        raise PlanError(f"invalid requirement identifier: {value!r}")
    require(number >= 1, f"requirement numbers start at 1, got {number}")
    return number


def load_subtasks(plan_dir: Path, *, check_order: bool = True) -> list[dict[str, Any]]:
    """Validate ``subtasks.json`` and return it with integers in ``requirements``.

    ``check_order=False`` skips the "dependency is an earlier subtask" check so
    that callers can collect every ordering violation instead of stopping at the
    first one.
    """
    path = Path(plan_dir) / SUBTASKS
    data = read_json(path)
    require(isinstance(data, list), f"{path} must be a JSON list")
    require(bool(data), f"{path} must not be empty")

    normalized: list[dict[str, Any]] = []
    positions: dict[str, int] = {}
    for position, item in enumerate(data):
        require(isinstance(item, dict), f"{path}: item {position + 1} must be an object")
        for key in ("id", "title", "text", "requirements", "depends_on"):
            require(key in item, f"{path}: item {position + 1} has no {key!r}")
        subtask_id = item["id"]
        require(
            isinstance(subtask_id, str) and subtask_id.strip(),
            f"{path}: item {position + 1} has an empty or non-string id",
        )
        require(subtask_id not in positions, f"{path}: duplicate subtask id {subtask_id!r}")
        require(isinstance(item["title"], str), f"{path}: {subtask_id} title must be a string")
        require(
            isinstance(item["text"], str) and item["text"].strip(),
            f"{path}: {subtask_id} text must be a non-empty string",
        )
        requirements = item["requirements"]
        require(
            isinstance(requirements, list) and requirements,
            f"{path}: {subtask_id} requirements must be a non-empty list",
        )
        normalised_requirements = [normalise_requirement(value) for value in requirements]
        require(
            len(set(normalised_requirements)) == len(normalised_requirements),
            f"{path}: {subtask_id} repeats a requirement",
        )
        depends_on = item["depends_on"]
        require(
            isinstance(depends_on, list) and all(isinstance(value, str) for value in depends_on),
            f"{path}: {subtask_id} depends_on must be a list of subtask ids",
        )
        require(
            len(set(depends_on)) == len(depends_on),
            f"{path}: {subtask_id} repeats a dependency",
        )
        require(
            subtask_id not in depends_on,
            f"{path}: {subtask_id} depends on itself",
        )
        for dependency in depends_on:
            if check_order:
                require(
                    dependency in positions,
                    f"{path}: {subtask_id} depends on {dependency!r}, "
                    "which is not an earlier subtask",
                )
        positions[subtask_id] = position
        normalized.append(
            {
                **item,
                "requirements": normalised_requirements,
                "depends_on": list(depends_on),
            }
        )
    return normalized


def load_graph(plan_dir: Path, subtask_ids: Iterable[str] | None = None) -> dict[str, Any]:
    """Validate ``graph.json``; with ``subtask_ids`` every subtask must map to nodes."""
    path = Path(plan_dir) / GRAPH
    data = read_json(path)
    require(isinstance(data, dict), f"{path} must be a JSON object")
    for key in ("nodes", "edges", "subtask_nodes"):
        require(key in data, f"{path}: missing {key!r}")

    nodes = data["nodes"]
    require(isinstance(nodes, list), f"{path}: nodes must be a list")
    node_ids: list[str] = []
    for position, node in enumerate(nodes):
        require(isinstance(node, dict), f"{path}: node {position + 1} must be an object")
        for key in ("id", "kind", "interface"):
            require(key in node, f"{path}: node {position + 1} has no {key!r}")
        node_id = node["id"]
        require(
            isinstance(node_id, str) and node_id.strip(),
            f"{path}: node {position + 1} has an empty or non-string id",
        )
        require(node_id not in node_ids, f"{path}: duplicate node id {node_id!r}")
        require(
            isinstance(node["kind"], str) and node["kind"].strip(),
            f"{path}: node {node_id} kind must be a non-empty string",
        )
        node_ids.append(node_id)

    edges = data["edges"]
    require(isinstance(edges, list), f"{path}: edges must be a list")
    for position, edge in enumerate(edges):
        require(isinstance(edge, dict), f"{path}: edge {position + 1} must be an object")
        for key in ("from", "to", "kind"):
            require(key in edge, f"{path}: edge {position + 1} has no {key!r}")
        for end in ("from", "to"):
            require(
                edge[end] in node_ids,
                f"{path}: edge {position + 1} points at unknown node {edge[end]!r}",
            )
        require(
            isinstance(edge["kind"], str) and edge["kind"].strip(),
            f"{path}: edge {position + 1} kind must be a non-empty string",
        )

    subtask_nodes = data["subtask_nodes"]
    require(isinstance(subtask_nodes, dict), f"{path}: subtask_nodes must be an object")
    for subtask_id, members in subtask_nodes.items():
        require(
            isinstance(subtask_id, str) and subtask_id.strip(),
            f"{path}: subtask_nodes has an empty subtask id",
        )
        require(
            isinstance(members, list) and members,
            f"{path}: subtask_nodes[{subtask_id}] must be a non-empty list",
        )
        require(
            len(set(members)) == len(members),
            f"{path}: subtask_nodes[{subtask_id}] repeats a node",
        )
        for node_id in members:
            require(
                node_id in node_ids,
                f"{path}: subtask_nodes[{subtask_id}] names unknown node {node_id!r}",
            )
    if subtask_ids is not None:
        expected = set(subtask_ids)
        require(
            set(subtask_nodes) == expected,
            f"{path}: subtask_nodes must cover exactly the subtasks "
            f"({sorted(set(subtask_nodes) ^ expected)})",
        )
    return data


def load_contracts(plan_dir: Path, subtask_ids: Iterable[str] | None = None) -> dict[str, Any] | None:
    """Validate ``contracts/index.json`` when it exists; ``None`` when there is no index."""
    plan_dir = Path(plan_dir)
    index_path = plan_dir / CONTRACTS / CONTRACTS_INDEX
    if not index_path.is_file():
        return None
    data = read_json(index_path)
    require(isinstance(data, dict), f"{index_path} must be a JSON object")
    known = set(subtask_ids) if subtask_ids is not None else None
    for boundary, entry in data.items():
        require(
            isinstance(boundary, str) and boundary.strip(),
            f"{index_path}: boundary names must be non-empty strings",
        )
        require(isinstance(entry, dict), f"{index_path}: {boundary} must be an object")
        for key in ("between", "files", "crosscutting"):
            require(key in entry, f"{index_path}: {boundary} has no {key!r}")
        between = entry["between"]
        require(
            isinstance(between, list) and len(between) == 2,
            f"{index_path}: {boundary}.between must hold exactly two subtask ids",
        )
        for subtask_id in between:
            require(
                isinstance(subtask_id, str) and subtask_id.strip(),
                f"{index_path}: {boundary}.between holds an invalid subtask id",
            )
            if known is not None:
                require(
                    subtask_id in known,
                    f"{index_path}: {boundary} names unknown subtask {subtask_id!r}",
                )
        # ``between`` may name the same subtask twice: a coarsened level marks a
        # contract that became internal to one merged subtask that way (E16).
        files = entry["files"]
        require(
            isinstance(files, list) and files,
            f"{index_path}: {boundary}.files must be a non-empty list",
        )
        for value in files:
            require(
                isinstance(value, str) and value.strip(),
                f"{index_path}: {boundary}.files holds an invalid path",
            )
            path = Path(value)
            require(
                not path.is_absolute() and ".." not in path.parts,
                f"{index_path}: {boundary}.files path must stay inside the plan: {value!r}",
            )
            require(
                (plan_dir / path).is_file(),
                f"{index_path}: {boundary}.files path does not exist: {value!r}",
            )
        crosscutting = entry["crosscutting"]
        require(
            isinstance(crosscutting, list),
            f"{index_path}: {boundary}.crosscutting must be a list",
        )
        for value in crosscutting:
            if isinstance(value, bool):
                raise PlanError(f"{index_path}: {boundary} has an invalid rule id {value!r}")
            if isinstance(value, int):
                require(value >= 1, f"{index_path}: {boundary} has an invalid rule id {value}")
            else:
                require(
                    isinstance(value, str) and CROSSCUTTING_RE.match(value) is not None,
                    f"{index_path}: {boundary} has an invalid rule id {value!r}",
                )
    return data


# ------------------------------------------------------------------ validation


def _spec_requirement_count(spec_path: Path) -> int:
    try:
        text = Path(spec_path).read_text(encoding="utf-8")
    except OSError as exc:
        raise PlanError(f"cannot read spec {spec_path}: {exc}") from exc
    numbers = [int(number) for number in SPEC_REQUIREMENT_RE.findall(text)]
    require(bool(numbers), f"{spec_path} has no '### Requirement N:' sections")
    return max(numbers)


def validate_plan(plan_dir: Path, spec_path: Path | None = None) -> dict[str, Any]:
    """Run every schema and cross-file check; return a summary for the CLI."""
    plan_dir = Path(plan_dir)
    require(plan_dir.is_dir(), f"no plan directory: {plan_dir}")
    subtasks = load_subtasks(plan_dir)
    subtask_ids = [item["id"] for item in subtasks]
    graph = load_graph(plan_dir, subtask_ids) if (plan_dir / GRAPH).is_file() else None
    contracts = load_contracts(plan_dir, subtask_ids)

    requirements = sorted(
        {number for item in subtasks for number in item["requirements"]}
    )
    if spec_path is None:
        sibling = plan_dir.parent / "spec.md"
        spec_path = sibling if sibling.is_file() else None
    if spec_path is not None:
        count = _spec_requirement_count(Path(spec_path))
        for number in requirements:
            require(
                number <= count,
                f"requirement {number} does not exist in {spec_path} "
                f"(it has {count})",
            )
    return {
        "ok": True,
        "subtasks": len(subtasks),
        "requirements": requirements,
        "graph": graph is not None,
        "boundaries": len(contracts or {}),
    }


# ------------------------------------------------------- fine (APLAN-FINE) plans


def _spec_requirement_numbers(spec_path: Path) -> list[int]:
    try:
        text = Path(spec_path).read_text(encoding="utf-8")
    except OSError as exc:
        raise PlanError(f"cannot read spec {spec_path}: {exc}") from exc
    numbers = [int(number) for number in SPEC_REQUIREMENT_RE.findall(text)]
    require(bool(numbers), f"{spec_path} has no '### Requirement N:' sections")
    return numbers


def _fine_spec_path(plan_dir: Path, spec_path: Path | None) -> Path | None:
    if spec_path is not None:
        return Path(spec_path)
    sibling = Path(plan_dir).parent / "spec.md"
    return sibling if sibling.is_file() else None


def fine_violations(plan_dir: Path, spec_path: Path | None = None) -> list[str]:
    """Every ``validate --fine`` violation of a plan, in a deterministic order.

    Returns an empty list when the plan is a valid one-subtask-per-requirement
    plan. Structural errors that make the remaining checks impossible are
    returned as a single message.
    """
    plan_dir = Path(plan_dir)
    if not plan_dir.is_dir():
        return [f"no plan directory: {plan_dir}"]

    violations: list[str] = []
    spec = _fine_spec_path(plan_dir, spec_path)
    expected: int | None = None
    if spec is None:
        violations.append("fine validation needs spec.md: pass --spec")
    else:
        try:
            numbers = _spec_requirement_numbers(spec)
        except PlanError as exc:
            violations.append(str(exc))
        else:
            expected = len(numbers)
            if sorted(set(numbers)) != list(range(1, expected + 1)):
                violations.append(
                    f"{spec} requirement numbers are not exactly 1..{expected}"
                )

    try:
        subtasks = load_subtasks(plan_dir, check_order=False)
    except PlanError as exc:
        return violations + [str(exc)]

    ids = [item["id"] for item in subtasks]
    position = {subtask_id: index for index, subtask_id in enumerate(ids)}
    known = set(ids)

    if expected is not None and len(subtasks) != expected:
        violations.append(
            f"{len(subtasks)} subtasks but spec.md has {expected} requirements"
        )
    single = True
    assigned: list[int] = []
    for item in subtasks:
        requirements = item["requirements"]
        if len(requirements) != 1:
            violations.append(
                f"{item['id']} must list exactly one requirement, has {len(requirements)}"
            )
            single = False
        else:
            assigned.append(requirements[0])
    if single:
        counts = Counter(assigned)
        if expected is not None:
            for number in range(1, expected + 1):
                if counts.get(number, 0) == 0:
                    violations.append(
                        f"requirement {number} is not assigned to any subtask"
                    )
        for number, count in sorted(counts.items()):
            if count > 1:
                violations.append(f"requirement {number} is assigned {count} times")
            if expected is not None and not 1 <= number <= expected:
                violations.append(
                    f"requirement {number} does not exist in {spec} "
                    f"(it has {expected})"
                )

    for item in subtasks:
        for dependency in item["depends_on"]:
            if dependency not in known:
                violations.append(
                    f"{item['id']} depends on unknown subtask {dependency!r}"
                )
            elif position[dependency] >= position[item["id"]]:
                violations.append(
                    f"{item['id']} depends on {dependency!r}, which is not an "
                    "earlier subtask (list order must be topological)"
                )

    graph: dict[str, Any] | None = None
    if not (plan_dir / GRAPH).is_file():
        violations.append(f"no {GRAPH}: every subtask needs a subtask_nodes entry")
    else:
        try:
            graph = load_graph(plan_dir)
        except PlanError as exc:
            violations.append(str(exc))
    if graph is not None:
        subtask_nodes = graph["subtask_nodes"]
        for subtask_id in ids:
            if subtask_id not in subtask_nodes:
                violations.append(
                    f"{GRAPH}: subtask_nodes has no entry for {subtask_id!r}"
                )
        for subtask_id in subtask_nodes:
            if subtask_id not in known:
                violations.append(
                    f"{GRAPH}: subtask_nodes names unknown subtask {subtask_id!r}"
                )

    pairs: set[frozenset[str]] | None = set()
    index_path = plan_dir / CONTRACTS / CONTRACTS_INDEX
    if index_path.is_file():
        try:
            contracts = load_contracts(plan_dir, ids)
        except PlanError as exc:
            violations.append(str(exc))
            pairs = None
        else:
            pairs = {
                frozenset(entry["between"]) for entry in (contracts or {}).values()
            }
    if pairs is not None:
        for item in subtasks:
            for dependency in item["depends_on"]:
                if frozenset((item["id"], dependency)) not in pairs:
                    violations.append(
                        f"no contract in {CONTRACTS}/{CONTRACTS_INDEX} "
                        f"between {item['id']!r} and {dependency!r}"
                    )
    return violations


# ---------------------------------------------------------------------- queries


def fragment_payload(plan_dir: Path, subtask_id: str) -> dict[str, Any]:
    """Nodes of ``subtask_id`` plus their one-step neighbours, in graph order."""
    plan_dir = Path(plan_dir)
    subtasks = load_subtasks(plan_dir)
    subtask_ids = [item["id"] for item in subtasks]
    require(subtask_id in subtask_ids, f"unknown subtask: {subtask_id!r}")
    graph = load_graph(plan_dir, subtask_ids)
    nodes_by_id = {node["id"]: node for node in graph["nodes"]}
    own = set(graph["subtask_nodes"][subtask_id])
    selected = set(own)
    for edge in graph["edges"]:
        if edge["from"] in own or edge["to"] in own:
            selected.add(edge["from"])
            selected.add(edge["to"])
    node_order = [node["id"] for node in graph["nodes"] if node["id"] in selected]
    edges = [
        edge
        for edge in graph["edges"]
        if edge["from"] in selected and edge["to"] in selected
    ]
    return {
        "subtask": subtask_id,
        "nodes": [nodes_by_id[node_id] for node_id in node_order],
        "edges": edges,
    }


def fragment_file(plan_dir: Path, subtask_id: str) -> Path:
    return Path(plan_dir) / GRAPH_DIR / f"{subtask_id}.json"


def write_fragment(plan_dir: Path, subtask_id: str) -> Path:
    path = fragment_file(plan_dir, subtask_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(fragment_payload(plan_dir, subtask_id), indent=2, sort_keys=True)
    path.write_text(text + "\n", encoding="utf-8")
    return path


def contract_files(plan_dir: Path, subtask_id: str) -> list[str]:
    """Paths (relative to the plan directory) of every contract of ``subtask_id``."""
    plan_dir = Path(plan_dir)
    subtasks = load_subtasks(plan_dir)
    subtask_ids = [item["id"] for item in subtasks]
    require(subtask_id in subtask_ids, f"unknown subtask: {subtask_id!r}")
    contracts = load_contracts(plan_dir, subtask_ids)
    require(contracts is not None, f"no {CONTRACTS}/{CONTRACTS_INDEX} in {plan_dir}")
    files: set[str] = set()
    for boundary in sorted(contracts):
        if subtask_id in contracts[boundary]["between"]:
            files.update(contracts[boundary]["files"])
    return sorted(files)


# -------------------------------------------------------------------- coarsening


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(Path(path).read_bytes())
    return digest.hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, sort_keys=True)
    path.write_text(text + "\n", encoding="utf-8")


def _fine_model(plan_dir: Path) -> dict[str, Any]:
    """Read only the plan artefacts and precompute per-fine-pair coupling."""
    plan_dir = Path(plan_dir)
    subtasks = load_subtasks(plan_dir)
    ids = [item["id"] for item in subtasks]
    index = {subtask_id: position for position, subtask_id in enumerate(ids)}
    dependencies = [set() for _ in ids]
    for position, item in enumerate(subtasks):
        for dependency in item["depends_on"]:
            dependencies[position].add(index[dependency])

    graph = load_graph(plan_dir, ids)
    nodes = [set(graph["subtask_nodes"][subtask_id]) for subtask_id in ids]
    edges = [(edge["from"], edge["to"]) for edge in graph["edges"]]
    contracts = load_contracts(plan_dir, ids)

    contract_pairs: dict[tuple[int, int], int] = {}
    for entry in (contracts or {}).values():
        left, right = (index[value] for value in entry["between"])
        key = (min(left, right), max(left, right))
        contract_pairs[key] = contract_pairs.get(key, 0) + 1

    pair_weights: dict[tuple[int, int], int] = {}
    for left in range(len(ids)):
        for right in range(left + 1, len(ids)):
            left_nodes = nodes[left]
            right_nodes = nodes[right]
            weight = 0
            if right in dependencies[left] or left in dependencies[right]:
                weight += 2
            weight += len(left_nodes & right_nodes)
            for source, target in edges:
                if (source in left_nodes and target in right_nodes) or (
                    source in right_nodes and target in left_nodes
                ):
                    weight += 1
            weight += contract_pairs.get((left, right), 0)
            pair_weights[(left, right)] = weight

    return {
        "plan_dir": plan_dir,
        "subtasks": subtasks,
        "ids": ids,
        "index": index,
        "deps": dependencies,
        "graph": graph,
        "nodes": nodes,
        "contracts": contracts,
        "pair_weights": pair_weights,
    }


def _group_dependency(
    groups: Sequence[Sequence[int]], dependencies: Sequence[set[int]]
) -> list[set[int]]:
    """``result[g]`` = groups that group ``g`` depends on (directed)."""
    group_of: dict[int, int] = {}
    for position, members in enumerate(groups):
        for member in members:
            group_of[member] = position
    result: list[set[int]] = [set() for _ in groups]
    for position, members in enumerate(groups):
        for member in members:
            for dependency in dependencies[member]:
                target = group_of[dependency]
                if target != position:
                    result[position].add(target)
    return result


def _group_coupling(
    left: Sequence[int], right: Sequence[int], pair_weights: dict[tuple[int, int], int]
) -> int:
    total = 0
    for x in left:
        for y in right:
            key = (x, y) if x < y else (y, x)
            total += pair_weights.get(key, 0)
    return total


def _is_acyclic(dependencies: Sequence[set[int]]) -> bool:
    """True when the "depends on" graph has no cycle."""
    count = len(dependencies)
    indegree = [0] * count
    children: list[list[int]] = [[] for _ in range(count)]
    for node in range(count):
        for dependency in dependencies[node]:
            children[dependency].append(node)
            indegree[node] += 1
    ready = [node for node in range(count) if indegree[node] == 0]
    heapq.heapify(ready)
    seen = 0
    while ready:
        node = heapq.heappop(ready)
        seen += 1
        for child in children[node]:
            indegree[child] -= 1
            if indegree[child] == 0:
                heapq.heappush(ready, child)
    return seen == count


def _merge_groups(
    groups: Sequence[Sequence[int]], pairs: Iterable[tuple[int, int]]
) -> list[tuple[int, ...]]:
    """Union the given group indices, keeping first-occurrence order."""
    parent = list(range(len(groups)))

    def find(value: int) -> int:
        while parent[value] != value:
            parent[value] = parent[parent[value]]
            value = parent[value]
        return value

    for left, right in pairs:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    buckets: dict[int, list[int]] = {}
    order: list[int] = []
    for position, members in enumerate(groups):
        root = find(position)
        if root not in buckets:
            buckets[root] = []
            order.append(root)
        buckets[root].extend(members)
    return [tuple(buckets[root]) for root in order]


def _merge_step(
    groups: Sequence[Sequence[int]],
    dependencies: Sequence[set[int]],
    pair_weights: dict[tuple[int, int], int],
) -> tuple[list[tuple[int, ...]], bool]:
    """One greedy pairing step; returns the new groups and the fallback flag."""
    count = len(groups)
    coupling = {
        (left, right): _group_coupling(groups[left], groups[right], pair_weights)
        for left in range(count)
        for right in range(left + 1, count)
    }
    candidates = sorted(
        coupling, key=lambda pair: (-coupling[pair], pair[0], pair[1])
    )

    free = set(range(count))
    chosen: list[tuple[int, int]] = []
    for left, right in candidates:
        if left not in free or right not in free:
            continue
        trial = _merge_groups(groups, [*chosen, (left, right)])
        if _is_acyclic(_group_dependency(trial, dependencies)):
            chosen.append((left, right))
            free.discard(left)
            free.discard(right)

    # Only an odd group count may legitimately leave one group unpaired.
    allowed_alone = count % 2
    if len(free) > allowed_alone:
        neighbouring = [(index, index + 1) for index in range(0, count - 1, 2)]
        return _merge_groups(groups, neighbouring), True
    return _merge_groups(groups, chosen), False


def _topological_groups(
    groups: Sequence[Sequence[int]], dependencies: Sequence[set[int]]
) -> list[tuple[int, ...]]:
    """Topological order of groups, ties broken by the smallest fine index."""
    group_dependencies = _group_dependency(groups, dependencies)
    count = len(groups)
    indegree = [0] * count
    children: list[list[int]] = [[] for _ in range(count)]
    for node in range(count):
        for dependency in group_dependencies[node]:
            children[dependency].append(node)
            indegree[node] += 1
    ready = [
        (min(groups[node]), node) for node in range(count) if indegree[node] == 0
    ]
    heapq.heapify(ready)
    order: list[tuple[int, ...]] = []
    while ready:
        _, node = heapq.heappop(ready)
        order.append(tuple(groups[node]))
        for child in children[node]:
            indegree[child] -= 1
            if indegree[child] == 0:
                heapq.heappush(ready, (min(groups[child]), child))
    require(len(order) == count, "group dependency graph has a cycle")
    return order


def _coarsen_payload(
    level: str,
    scale: int,
    group_ids: Sequence[str],
    groups: Sequence[Sequence[int]],
    fine_ids: Sequence[str],
    pair_weights: dict[tuple[int, int], int],
    fallback: bool,
    source_sha256: str,
) -> dict[str, Any]:
    coupling = {
        f"{group_ids[left]}|{group_ids[right]}": _group_coupling(
            groups[left], groups[right], pair_weights
        )
        for left in range(len(groups))
        for right in range(left + 1, len(groups))
    }
    return {
        "level": level,
        "s": scale,
        "k": len(groups),
        "groups": {
            group_ids[position]: [fine_ids[member] for member in sorted(members)]
            for position, members in enumerate(groups)
        },
        "coupling": coupling,
        "fallback": fallback,
        "source_sha256": source_sha256,
    }


def _write_level(
    target: Path,
    level: str,
    groups: Sequence[Sequence[int]],
    scale: int,
    fallback: bool,
    model: dict[str, Any],
    source_sha256: str,
) -> None:
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    subtasks: list[dict[str, Any]] = model["subtasks"]
    nodes: list[set[str]] = model["nodes"]
    group_ids = [f"{level}_{position}" for position in range(1, len(groups) + 1)]
    group_dependencies = _group_dependency(groups, model["deps"])

    output_subtasks: list[dict[str, Any]] = []
    for position, members in enumerate(groups):
        ordered = sorted(members)
        title = " + ".join(subtasks[member]["title"] for member in ordered)
        text = "\n\n".join(
            f"### Part {part}: {subtasks[member]['title']}\n{subtasks[member]['text']}"
            for part, member in enumerate(ordered, start=1)
        )
        requirements = sorted(
            {number for member in ordered for number in subtasks[member]["requirements"]}
        )
        depends_on = [
            group_ids[dependency]
            for dependency in sorted(group_dependencies[position])
        ]
        output_subtasks.append(
            {
                "id": group_ids[position],
                "title": title,
                "text": text,
                "requirements": requirements,
                "depends_on": depends_on,
            }
        )
    _write_json(target / SUBTASKS, output_subtasks)

    subtask_nodes = {
        group_ids[position]: sorted(
            {node for member in members for node in nodes[member]}
        )
        for position, members in enumerate(groups)
    }
    graph = {
        "nodes": model["graph"]["nodes"],
        "edges": model["graph"]["edges"],
        "subtask_nodes": subtask_nodes,
    }
    _write_json(target / GRAPH, graph)

    source_contracts = Path(model["plan_dir"]) / CONTRACTS
    if source_contracts.is_dir():
        shutil.copytree(source_contracts, target / CONTRACTS)
    group_of = {
        member: group_ids[position]
        for position, members in enumerate(groups)
        for member in members
    }
    index: dict[str, Any] = {}
    for boundary in sorted(model["contracts"] or {}):
        entry = dict(model["contracts"][boundary])
        left, right = entry["between"]
        left_id = group_of[model["index"][left]]
        right_id = group_of[model["index"][right]]
        entry["between"] = [left_id, right_id]
        entry["internal"] = left_id == right_id
        index[boundary] = entry
    _write_json(target / CONTRACTS / CONTRACTS_INDEX, index)

    payload = _coarsen_payload(
        level,
        scale,
        group_ids,
        groups,
        model["ids"],
        model["pair_weights"],
        fallback,
        source_sha256,
    )
    _write_json(target / "coarsen.json", payload)


def coarsen_plan(fine_dir: Path, out_root: Path) -> list[dict[str, Any]]:
    """Write ``s1``, ``s2``, ``s4``, ``s8`` (while ≥ 2 subtasks) and ``all``.

    Every level is a full plan directory that passes plain ``validate`` and
    holds ``coarsen.json``. Only plan artefacts are read from ``fine_dir``.
    """
    fine_dir = Path(fine_dir)
    out_root = Path(out_root)
    require(fine_dir.is_dir(), f"no fine plan directory: {fine_dir}")
    model = _fine_model(fine_dir)
    source_sha256 = _sha256_file(fine_dir / SUBTASKS)
    fine_count = len(model["ids"])

    levels = ("s1", "s2", "s4", "s8", "all")
    for name in levels:
        target = out_root / name
        if target.exists():
            shutil.rmtree(target)

    # s1 is a byte copy of the fine plan: its subtask ids must not change, so
    # that ``A-x@s1`` renders exactly like the uncoarsened condition.
    s1 = out_root / "s1"
    s1.mkdir(parents=True)
    shutil.copyfile(fine_dir / SUBTASKS, s1 / SUBTASKS)
    shutil.copyfile(fine_dir / GRAPH, s1 / GRAPH)
    source_contracts = fine_dir / CONTRACTS
    if source_contracts.is_dir():
        shutil.copytree(source_contracts, s1 / CONTRACTS)
    s1_groups = [(index,) for index in range(fine_count)]
    _write_json(
        s1 / "coarsen.json",
        _coarsen_payload(
            "s1",
            1,
            model["ids"],
            s1_groups,
            model["ids"],
            model["pair_weights"],
            False,
            source_sha256,
        ),
    )
    written: list[dict[str, Any]] = [
        {"level": "s1", "s": 1, "k": fine_count, "fallback": False}
    ]

    groups = s1_groups
    scale = 1
    while scale < 8 and len(groups) >= 2:
        merged, fallback = _merge_step(
            groups, model["deps"], model["pair_weights"]
        )
        if len(merged) < 2:
            break
        ordered = _topological_groups(merged, model["deps"])
        scale *= 2
        level = f"s{scale}"
        _write_level(
            out_root / level,
            level,
            ordered,
            scale,
            fallback,
            model,
            source_sha256,
        )
        written.append(
            {"level": level, "s": scale, "k": len(ordered), "fallback": fallback}
        )
        groups = ordered

    all_groups = [tuple(range(fine_count))]
    _write_level(
        out_root / "all",
        "all",
        all_groups,
        fine_count,
        False,
        model,
        source_sha256,
    )
    written.append({"level": "all", "s": fine_count, "k": 1, "fallback": False})
    return written


# -------------------------------------------------------------------------- CLI


def plan_arg(value: str | None) -> Path:
    return Path(value or DEFAULT_PLAN)


def cmd_validate(args: argparse.Namespace) -> int:
    positional = getattr(args, "plan_dir", None)
    plan = Path(positional) if positional else plan_arg(args.plan)
    spec = Path(args.spec) if args.spec else None
    if getattr(args, "fine", False):
        violations = fine_violations(plan, spec)
        if violations:
            for message in violations:
                print(f"plan: {message}", file=sys.stderr)
            return 1
    summary = validate_plan(plan, spec)
    print(json.dumps(summary, sort_keys=True))
    return 0


def cmd_coarsen(args: argparse.Namespace) -> int:
    levels = coarsen_plan(Path(args.fine_dir), Path(args.out_root))
    print(json.dumps({"levels": levels}, sort_keys=True))
    return 0


def cmd_fragment(args: argparse.Namespace) -> int:
    path = write_fragment(plan_arg(args.plan), args.subtask_id)
    print(path)
    return 0


def cmd_contracts(args: argparse.Namespace) -> int:
    for path in contract_files(plan_arg(args.plan), args.subtask_id):
        print(path)
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--plan", default=argparse.SUPPRESS, help="plan directory")

    parser = argparse.ArgumentParser(
        prog="plan_tools.py", description="Validate and query track Б plan artefacts."
    )
    parser.add_argument("--plan", default=DEFAULT_PLAN, help="plan directory (default: ./plan)")
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", parents=[common], help="validate the plan")
    validate.add_argument(
        "--fine", action="store_true", help="also check a one-subtask-per-requirement plan"
    )
    validate.add_argument("--spec", default=None, help="spec.md for requirement-number checks")
    validate.add_argument(
        "plan_dir", nargs="?", default=None, help="plan directory (alternative to --plan)"
    )
    validate.set_defaults(func=cmd_validate)

    fragment = sub.add_parser(
        "fragment", parents=[common], help="write graph/<subtask id>.json"
    )
    fragment.add_argument("subtask_id")
    fragment.set_defaults(func=cmd_fragment)

    contracts = sub.add_parser(
        "contracts", parents=[common], help="print contract files of a subtask"
    )
    contracts.add_argument("subtask_id")
    contracts.set_defaults(func=cmd_contracts)

    coarsen = sub.add_parser(
        "coarsen", help="derive s1/s2/s4/s8/all levels from a fine plan"
    )
    coarsen.add_argument("fine_dir", help="APLAN-FINE plan directory")
    coarsen.add_argument("out_root", help="directory that receives the level directories")
    coarsen.set_defaults(func=cmd_coarsen)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    try:
        return int(args.func(args))
    except PlanError as exc:
        print(f"plan: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
