"""E16: ``plan validate --fine`` and ``plan coarsen`` on hand-made plans.

No real task plan and no model is used: every plan here is built by hand.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONDITIONS_DIR = ROOT / "sandbox" / "conditions"
PLAN_TOOLS = CONDITIONS_DIR / "plan_tools.py"

sys.path.insert(0, str(CONDITIONS_DIR))

import plan_tools  # noqa: E402

LEVELS = ("s1", "s2", "s4", "s8", "all")


# --------------------------------------------------------------------- fixtures


def run_tool(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(PLAN_TOOLS), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def read_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_spec(path: Path, count: int) -> Path:
    headings = "\n\n".join(
        f"### Requirement {number}: requirement {number}\n\nDo the thing."
        for number in range(1, count + 1)
    )
    Path(path).write_text(f"# Spec\n\n{headings}\n", encoding="utf-8")
    return Path(path)


def build_plan(
    root: Path,
    count: int,
    *,
    deps: list[list[int]] | None = None,
    requirements: list[list[object]] | None = None,
    shared: dict[str, list[int]] | None = None,
    edges: list[dict[str, str]] | None = None,
    contract_pairs: list[tuple[int, int]] | None = None,
) -> Path:
    """A hand-made plan: ``s1``..``sN``, one node each, optional shared nodes."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    deps = deps if deps is not None else [[] for _ in range(count)]
    requirements = (
        requirements
        if requirements is not None
        else [[number] for number in range(1, count + 1)]
    )

    subtasks = [
        {
            "id": f"s{index + 1}",
            "title": f"Subtask {index + 1}",
            "text": f"Implement subtask {index + 1}.",
            "requirements": requirements[index],
            "depends_on": [f"s{number + 1}" for number in deps[index]],
        }
        for index in range(count)
    ]
    write_json(root / "subtasks.json", subtasks)

    nodes = []
    subtask_nodes: dict[str, list[str]] = {}
    for index in range(count):
        node_id = f"n_s{index + 1}"
        nodes.append({"id": node_id, "kind": "module", "interface": f"s{index + 1} api"})
        subtask_nodes[f"s{index + 1}"] = [node_id]
    for node_id, members in (shared or {}).items():
        nodes.append({"id": node_id, "kind": "module", "interface": "shared api"})
        for member in members:
            subtask_nodes[f"s{member + 1}"].append(node_id)
    write_json(
        root / "graph.json",
        {"nodes": nodes, "edges": list(edges or []), "subtask_nodes": subtask_nodes},
    )

    if contract_pairs is None:
        contract_pairs = [
            (dependency, index)
            for index, dependencies in enumerate(deps)
            for dependency in dependencies
        ]
    index_payload: dict[str, dict[str, object]] = {}
    (root / "contracts").mkdir(exist_ok=True)
    for left, right in contract_pairs:
        name = f"c{left + 1}_{right + 1}"
        index_payload[name] = {
            "between": [f"s{left + 1}", f"s{right + 1}"],
            "files": [f"contracts/{name}.md"],
            "crosscutting": ["R1"],
        }
        (root / "contracts" / f"{name}.md").write_text(f"# {name}\n", encoding="utf-8")
    write_json(root / "contracts" / "index.json", index_payload)
    return root


def mutate_subtasks(plan: Path, mutate) -> None:
    subtasks = read_json(plan / "subtasks.json")
    mutate(subtasks)
    write_json(plan / "subtasks.json", subtasks)


def coarsen(plan: Path, out: Path) -> subprocess.CompletedProcess[str]:
    proc = run_tool("coarsen", str(plan), str(out))
    assert proc.returncode == 0, proc.stderr
    return proc


def snapshot(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


# --------------------------------------------------------------- validate --fine


def test_validate_fine_accepts_a_good_plan(tmp_path):
    plan = build_plan(
        tmp_path / "plan",
        4,
        requirements=[["Requirement 1"], ["R2"], [3], ["4"]],
    )
    spec = write_spec(tmp_path / "spec.md", 4)
    for args in (
        ("validate", "--fine", "--spec", str(spec), str(plan)),
        ("--plan", str(plan), "validate", "--fine", "--spec", str(spec)),
    ):
        proc = run_tool(*args)
        assert proc.returncode == 0, proc.stderr
        summary = json.loads(proc.stdout)
        assert summary["subtasks"] == 4
        assert summary["requirements"] == [1, 2, 3, 4]


def test_validate_fine_rejects_a_missing_requirement(tmp_path):
    plan = build_plan(tmp_path / "plan", 3, deps=[[], [0], [1]])
    spec = write_spec(tmp_path / "spec.md", 3)
    mutate_subtasks(plan, lambda items: items[2].update(requirements=[4]))
    proc = run_tool("validate", "--fine", "--spec", str(spec), str(plan))
    assert proc.returncode == 1
    assert "requirement 3 is not assigned to any subtask" in proc.stderr


def test_validate_fine_rejects_a_duplicate_requirement(tmp_path):
    plan = build_plan(tmp_path / "plan", 3, deps=[[], [0], [1]])
    spec = write_spec(tmp_path / "spec.md", 3)
    mutate_subtasks(plan, lambda items: items[1].update(requirements=[1]))
    proc = run_tool("validate", "--fine", "--spec", str(spec), str(plan))
    assert proc.returncode == 1
    assert "requirement 1 is assigned 2 times" in proc.stderr


def test_validate_fine_rejects_two_requirements_in_one_subtask(tmp_path):
    plan = build_plan(tmp_path / "plan", 2, deps=[[], [0]])
    spec = write_spec(tmp_path / "spec.md", 2)
    mutate_subtasks(plan, lambda items: items[0].update(requirements=[1, 2]))
    proc = run_tool("validate", "--fine", "--spec", str(spec), str(plan))
    assert proc.returncode == 1
    assert "s1 must list exactly one requirement, has 2" in proc.stderr


def test_validate_fine_rejects_a_forward_dependency(tmp_path):
    plan = build_plan(tmp_path / "plan", 2, deps=[[], [0]])
    spec = write_spec(tmp_path / "spec.md", 2)
    mutate_subtasks(
        plan,
        lambda items: (
            items[0].update(depends_on=["s2"]),
            items[1].update(depends_on=[]),
        ),
    )
    proc = run_tool("validate", "--fine", "--spec", str(spec), str(plan))
    assert proc.returncode == 1
    assert "not an earlier subtask" in proc.stderr


def test_validate_fine_rejects_a_dependency_without_a_contract(tmp_path):
    plan = build_plan(tmp_path / "plan", 2, deps=[[], [0]])
    spec = write_spec(tmp_path / "spec.md", 2)
    write_json(plan / "contracts" / "index.json", {})
    (plan / "contracts" / "c1_2.md").unlink()
    proc = run_tool("validate", "--fine", "--spec", str(spec), str(plan))
    assert proc.returncode == 1
    assert "no contract in contracts/index.json between 's2' and 's1'" in proc.stderr


def test_validate_fine_reports_every_violation_on_its_own_line(tmp_path):
    plan = build_plan(tmp_path / "plan", 3, deps=[[], [0], [1]])
    spec = write_spec(tmp_path / "spec.md", 3)
    mutate_subtasks(
        plan,
        lambda items: (
            items[0].update(requirements=[2]),
            items[1].update(requirements=[2]),
            items[2].update(depends_on=["s1"]),
        ),
    )
    write_json(plan / "contracts" / "index.json", {})
    for name in ("c1_2.md", "c2_3.md"):
        (plan / "contracts" / name).unlink()
    proc = run_tool("validate", "--fine", "--spec", str(spec), str(plan))
    assert proc.returncode == 1
    lines = [line for line in proc.stderr.splitlines() if line.startswith("plan: ")]
    assert len(lines) >= 3


# ------------------------------------------------------------------- coarsen s2


def test_coarsen_8_subtasks_pairs_shared_node_and_nests_levels(tmp_path):
    plan = build_plan(tmp_path / "fine", 8, shared={"shared_module": [2, 4]})
    out = tmp_path / "levels"
    coarsen(plan, out)

    for level in ("s1", "s2", "s4", "all"):
        assert (out / level).is_dir(), level
    assert not (out / "s8").exists()

    # s1 is a byte copy of the fine plan.
    assert (out / "s1" / "subtasks.json").read_bytes() == (
        plan / "subtasks.json"
    ).read_bytes()
    assert [item["id"] for item in read_json(out / "s1" / "subtasks.json")] == [
        f"s{number}" for number in range(1, 9)
    ]

    s2 = read_json(out / "s2" / "coarsen.json")
    assert s2["level"] == "s2"
    assert s2["s"] == 2
    assert s2["k"] == 4
    assert s2["fallback"] is False
    assert s2["source_sha256"] == hashlib.sha256(
        (plan / "subtasks.json").read_bytes()
    ).hexdigest()
    groups = s2["groups"]
    assert sorted(len(members) for members in groups.values()) == [2, 2, 2, 2]
    assert any({"s3", "s5"} <= set(members) for members in groups.values())
    assert len(s2["coupling"]) == 6

    # Levels are nested: every s2 group sits inside one s4 group.
    s4 = read_json(out / "s4" / "coarsen.json")
    s2_groups = [set(members) for members in groups.values()]
    s4_groups = [set(members) for members in s4["groups"].values()]
    assert sorted(len(members) for members in s4_groups) == [4, 4]
    for members in s2_groups:
        assert sum(1 for outer in s4_groups if members <= outer) == 1

    all_level = read_json(out / "all" / "coarsen.json")
    assert all_level["k"] == 1
    all_subtasks = read_json(out / "all" / "subtasks.json")
    assert len(all_subtasks) == 1
    assert all_subtasks[0]["requirements"] == [1, 2, 3, 4, 5, 6, 7, 8]

    for level in ("s1", "s2", "s4", "all"):
        proc = run_tool("validate", "--plan", str(out / level))
        assert proc.returncode == 0, (level, proc.stderr)


@pytest.mark.parametrize(
    "count, expected",
    [
        (16, {"s2": 8, "s4": 4, "s8": 2}),
        (24, {"s2": 12, "s4": 6, "s8": 3}),
    ],
)
def test_coarsen_group_sizes_are_exact(tmp_path, count, expected):
    plan = build_plan(tmp_path / "fine", count)
    out = tmp_path / "levels"
    coarsen(plan, out)

    for level, groups_count in expected.items():
        payload = read_json(out / level / "coarsen.json")
        assert payload["k"] == groups_count, level
        size = int(level[1:])
        assert sorted(len(members) for members in payload["groups"].values()) == [
            size
        ] * groups_count

    all_level = read_json(out / "all" / "coarsen.json")
    assert all_level["level"] == "all"
    assert all_level["k"] == 1
    assert sorted(len(members) for members in all_level["groups"].values()) == [count]


# ----------------------------------------------------------- cycles and fallback


def test_cycle_making_pair_is_skipped(tmp_path):
    # s2->s1 and s3->s2; a direct s1/s3 node overlap makes the cycle pair the
    # best-scored candidate, so it must be rejected and another pairing used.
    plan = build_plan(
        tmp_path / "fine",
        6,
        deps=[[], [0], [1], [], [], []],
        shared={f"cycle_{number}": [0, 2] for number in range(4)},
    )
    out = tmp_path / "levels"
    coarsen(plan, out)

    s2 = read_json(out / "s2" / "coarsen.json")
    assert s2["fallback"] is False
    assert s2["k"] == 3
    assert all(len(members) == 2 for members in s2["groups"].values())
    assert not any({"s1", "s3"} <= set(members) for members in s2["groups"].values())


def test_fallback_is_used_and_flagged_when_no_full_pairing_exists(tmp_path):
    # Greedy takes (s1,s4) and (s2,s5); the last pair (s3,s6) would then close a
    # cycle, so no full greedy pairing exists and the fallback pairs neighbours.
    plan = build_plan(
        tmp_path / "fine",
        6,
        deps=[[], [], [], [0, 1, 2], [1, 2], [1, 2, 4]],
    )
    out = tmp_path / "levels"
    coarsen(plan, out)

    s2 = read_json(out / "s2" / "coarsen.json")
    assert s2["fallback"] is True
    assert s2["k"] == 3
    assert sorted(sorted(members) for members in s2["groups"].values()) == [
        ["s1", "s2"],
        ["s3", "s4"],
        ["s5", "s6"],
    ]


# ----------------------------------------------------------- contracts and graph


def test_contracts_remap_and_group_fragment(tmp_path):
    plan = build_plan(
        tmp_path / "fine",
        4,
        deps=[[], [0], [1], [2]],
        contract_pairs=[(0, 1), (1, 2), (2, 3)],
        edges=[{"from": "n_s1", "to": "n_s3", "kind": "call"}],
    )
    out = tmp_path / "levels"
    coarsen(plan, out)

    s2 = read_json(out / "s2" / "coarsen.json")
    group_of = {
        member: group_id
        for group_id, members in s2["groups"].items()
        for member in members
    }
    index = read_json(out / "s2" / "contracts" / "index.json")

    assert index["c1_2"]["internal"] is True
    assert index["c1_2"]["between"] == [group_of["s1"], group_of["s1"]]
    assert index["c3_4"]["internal"] is True
    assert index["c3_4"]["between"] == [group_of["s3"], group_of["s3"]]
    assert index["c2_3"]["internal"] is False
    assert index["c2_3"]["between"] == [group_of["s2"], group_of["s3"]]

    # ``plan contracts <group>`` lists internal and external contracts alike.
    group = group_of["s1"]
    proc = run_tool("contracts", group, "--plan", str(out / "s2"))
    assert proc.returncode == 0, proc.stderr
    listed = set(proc.stdout.splitlines())
    for boundary, entry in index.items():
        expected = group in entry["between"]
        for name in entry["files"]:
            assert (name in listed) is expected, boundary

    # A group's fragment is its member nodes plus their one-step neighbours.
    fine_graph = read_json(plan / "graph.json")
    own = set()
    for member in s2["groups"][group]:
        own.update(fine_graph["subtask_nodes"][member])
    selected = set(own)
    for edge in fine_graph["edges"]:
        if edge["from"] in own or edge["to"] in own:
            selected.add(edge["from"])
            selected.add(edge["to"])
    expected = [
        node["id"] for node in fine_graph["nodes"] if node["id"] in selected
    ]
    payload = plan_tools.fragment_payload(out / "s2", group)
    assert [node["id"] for node in payload["nodes"]] == expected
    assert "n_s3" in expected  # the edge n_s1 -> n_s3 brings a neighbour in


# ----------------------------------------------------------------- determinism


def test_coarsen_is_deterministic_and_reads_only_plan_artefacts(tmp_path):
    plan = build_plan(tmp_path / "fine", 8, shared={"shared_module": [2, 4]})
    (plan / "meta.json").write_text("{ not valid json", encoding="utf-8")
    (plan / "hidden").mkdir()
    (plan / "hidden" / "secret.txt").write_text("never read", encoding="utf-8")

    first = tmp_path / "first"
    second = tmp_path / "second"
    coarsen(plan, first)
    coarsen(plan, second)

    first_snapshot = snapshot(first)
    assert first_snapshot == snapshot(second)

    for level in LEVELS:
        if (first / level).is_dir():
            for name in snapshot(first / level):
                assert "meta.json" not in name
                assert "hidden/" not in name
