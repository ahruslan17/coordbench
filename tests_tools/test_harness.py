"""E14 §1: track Б condition templates, plan tools and the renderer.

No model, network, bwrap or docker: one real task is built with ``build_task.py``
and the plan artefacts are made by hand.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONDITIONS_DIR = ROOT / "sandbox" / "conditions"
PLAN_TOOLS = CONDITIONS_DIR / "plan_tools.py"
RENDER = CONDITIONS_DIR / "render.py"
BUILD_TASK = ROOT / "build_task.py"

sys.path.insert(0, str(CONDITIONS_DIR))

import plan_tools  # noqa: E402
import render as render_lib  # noqa: E402

FORBIDDEN = ("coordbench", "benchmark", "experiment", "hidden", "ruslan", "agentbus")

EXPECTED_SOLO = (
    "Implement the specification in spec.md in this repository (Python 3.11+, standard library only).\n"
    "The tests in tests/ are examples; they must pass. The result will also be checked with "
    "additional tests derived from the specification. Commit your work. Finish with a short report "
    "of what you implemented and what remains."
)

LEAD_OPENING = (
    "You are the lead engineer of a small team. You do not write product code yourself: "
    "a developer implements every code change. You plan the work, send tasks to the developer "
    "with the `cb` tool, review the returned patches, apply the good ones and send concrete review "
    "comments otherwise."
)
EVALUATION_SENTENCE = (
    "The tests in tests/ are examples; they must pass. The result will also be checked with "
    "additional tests derived from the specification."
)


# --------------------------------------------------------------------- fixtures


@pytest.fixture(scope="session")
def task_dir(tmp_path_factory) -> Path:
    """A real type-1 task from ``build_task.py`` (4 requirements)."""
    out = tmp_path_factory.mktemp("tasks")
    proc = subprocess.run(
        [
            sys.executable,
            str(BUILD_TASK),
            "--domain",
            "d1_rental",
            "--L",
            "4",
            "--kappa",
            "low",
            "--type",
            "1",
            "--seed",
            "3",
            "--out",
            str(out),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    created = [path for path in out.iterdir() if path.is_dir()]
    assert len(created) == 1, created
    return created[0]


def make_plan(root: Path) -> Path:
    """A small valid plan: 3 subtasks, 5 nodes, 2 boundaries."""
    plan = Path(root) / "plan"
    (plan / "graph").mkdir(parents=True)
    (plan / "contracts").mkdir()

    subtasks = [
        {
            "id": "s1",
            "title": "pricing",
            "text": "Implement pricing.",
            "requirements": [1, "Requirement 2"],
            "depends_on": [],
        },
        {
            "id": "s2",
            "title": "invoices",
            "text": "Implement invoices.",
            "requirements": ["R3"],
            "depends_on": ["s1"],
        },
        {
            "id": "s3",
            "title": "reports",
            "text": "Implement reports.",
            "requirements": ["4"],
            "depends_on": ["s1"],
        },
    ]
    (plan / "subtasks.json").write_text(json.dumps(subtasks, indent=2), encoding="utf-8")

    graph = {
        "nodes": [
            {"id": "n1", "kind": "module", "interface": "pricing API"},
            {"id": "n2", "kind": "module", "interface": "invoice store"},
            {"id": "n3", "kind": "module", "interface": "report reader"},
            {"id": "n4", "kind": "data", "interface": "ledger table"},
            {"id": "n5", "kind": "module", "interface": "unused module"},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "kind": "call"},
            {"from": "n2", "to": "n3", "kind": "data"},
            {"from": "n3", "to": "n4", "kind": "read"},
        ],
        "subtask_nodes": {"s1": ["n1"], "s2": ["n2"], "s3": ["n4"]},
    }
    (plan / "graph.json").write_text(json.dumps(graph, indent=2), encoding="utf-8")

    index = {
        "pricing_invoices": {
            "between": ["s1", "s2"],
            "files": ["contracts/pricing_invoices.md", "contracts/test_pricing_invoices.py"],
            "crosscutting": ["G1", "R4"],
        },
        "invoices_reports": {
            "between": ["s2", "s3"],
            "files": ["contracts/invoices_reports.md", "contracts/test_invoices_reports.py"],
            "crosscutting": ["G2"],
        },
    }
    (plan / "contracts" / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    for name in (
        "pricing_invoices.md",
        "test_pricing_invoices.py",
        "invoices_reports.md",
        "test_invoices_reports.py",
    ):
        (plan / "contracts" / name).write_text(f"# {name}\n", encoding="utf-8")
    return plan


def make_fine_plan(root: Path, count: int) -> Path:
    """A hand-made one-subtask-per-requirement plan (``f1``..``fN``)."""
    plan = Path(root) / "fine"
    (plan / "graph").mkdir(parents=True)
    (plan / "contracts").mkdir()
    subtasks = [
        {
            "id": f"f{number}",
            "title": f"Part {number}",
            "text": f"Implement requirement {number}.",
            "requirements": [number],
            "depends_on": [f"f{number - 1}"] if number > 1 else [],
        }
        for number in range(1, count + 1)
    ]
    (plan / "subtasks.json").write_text(json.dumps(subtasks, indent=2), encoding="utf-8")

    nodes = [
        {"id": f"n{number}", "kind": "module", "interface": f"part {number} API"}
        for number in range(1, count + 1)
    ]
    for number in range(2, count + 1, 2):
        nodes.append(
            {"id": f"shared{number}", "kind": "module", "interface": "shared API"}
        )
    subtask_nodes = {f"f{number}": [f"n{number}"] for number in range(1, count + 1)}
    for number in range(2, count + 1, 2):
        subtask_nodes[f"f{number}"].append(f"shared{number}")
        subtask_nodes[f"f{number - 1}"].append(f"shared{number}")
    graph = {"nodes": nodes, "edges": [], "subtask_nodes": subtask_nodes}
    (plan / "graph.json").write_text(json.dumps(graph, indent=2), encoding="utf-8")

    index = {}
    for number in range(1, count):
        name = f"f{number}_f{number + 1}"
        index[name] = {
            "between": [f"f{number}", f"f{number + 1}"],
            "files": [f"contracts/{name}.md", f"contracts/test_{name}.py"],
            "crosscutting": ["R1"],
        }
        for file in index[name]["files"]:
            (plan / file).write_text(f"# {name}\n", encoding="utf-8")
    (plan / "contracts" / "index.json").write_text(
        json.dumps(index, indent=2), encoding="utf-8"
    )
    return plan


def coarsen_levels(fine: Path, root: Path) -> Path:
    levels = Path(root) / "levels"
    plan_tools.coarsen_plan(Path(fine), levels)
    return levels


def spec_for(task_dir: Path, condition: str, plan: Path | None = None, rep: int = 1):
    return render_lib.render(
        task_dir,
        condition,
        rep,
        plan if condition.startswith("A-") else None,
    )


def run_tool(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(PLAN_TOOLS), *args],
        capture_output=True,
        text=True,
        check=False,
    )


# ---------------------------------------------------------------------- prompts


def test_solo_prompts_are_exact_and_differ_only_by_rep(task_dir):
    s0 = spec_for(task_dir, "S0", rep=1)
    s2 = spec_for(task_dir, "S2", rep=2)
    assert s0.prompt == EXPECTED_SOLO
    assert s2.prompt == EXPECTED_SOLO
    assert s0.mode == "solo" and s2.mode == "solo"
    assert s0.opus_argv == () and s2.opus_argv == ()
    assert s0.condition != s2.condition
    assert (s0.rep, s2.rep) == (1, 2)


def test_all_conditions_render_the_right_blocks_only(task_dir, tmp_path):
    plan = make_plan(tmp_path)
    mode_a_rules = (
        "Do not add, merge or split subtasks. Send fixes only as review comments "
        "on the subtask in question. Once, at the very end, you may send one extra "
        "task asking the developer to make the visible tests pass."
    )
    attach_graph = (
        "Attach to each task its graph fragment (write it with "
        "`/opt/bus/plan fragment <subtask id> --plan /work/plan`)."
    )
    attach_contracts = (
        "Attach to each task the contract files of its boundaries (list them with "
        "`/opt/bus/plan contracts <subtask id> --plan /work/plan`)."
    )
    for condition in render_lib.CONDITIONS:
        spec = spec_for(task_dir, condition, plan)
        prompt = spec.prompt
        lowered = prompt.lower()
        for word in FORBIDDEN:
            assert word not in lowered, f"{condition}: forbidden word {word!r}"
        for label in ("Mode A:", "Mode B:", "Type 2:", "(C:", "C: run"):
            assert label not in prompt, f"{condition}: label leaked: {label!r}"

        if condition in ("S0", "S2"):
            assert prompt == EXPECTED_SOLO
            assert "cb send" not in prompt
            assert "STATUS: DONE" not in prompt
            continue

        if condition in ("APLAN", "APLAN-FINE"):
            assert spec.mode == "aplan"
            assert "subtasks.json" in prompt
            assert "graph.json" in prompt
            assert "contracts/index.json" in prompt
            assert prompt.count("it must pass before you stop.") == 1
            assert "STATUS: DONE" in prompt and "STATUS: GAVE_UP" in prompt
            assert "do not send tasks to a developer" in prompt
            assert "cb send" not in prompt
            if condition == "APLAN-FINE":
                assert "Granularity rule for this plan:" in prompt
                assert "exactly one subtask per numbered requirement" in prompt
            continue

        assert spec.mode == "pair", condition
        assert LEAD_OPENING in prompt
        assert EVALUATION_SENTENCE in prompt
        assert "How to use cb: send a task with `cb send --body <text>`" in prompt
        assert "STATUS: DONE" in prompt and "STATUS: GAVE_UP" in prompt
        family, suffix = condition.split("-", 1)
        attach = render_lib.ATTACH[suffix]
        if family == "A":
            assert "The work is already split into subtasks in /work/plan/subtasks.json." in prompt
            assert "First split the work into subtasks" not in prompt
            assert "Do not change the split." in prompt
            assert mode_a_rules in prompt
        else:
            assert "First split the work into subtasks" in prompt
            assert "The work is already split into subtasks" not in prompt
            assert mode_a_rules not in prompt
            assert "You may change the split while you work; keep /work/plan up to date." in prompt
            assert "Check the plan with `python /opt/bus/plan validate --plan /work/plan` "
            "before sending the first task." in prompt
            assert (attach_graph in prompt) == ("graph" in attach)
            assert (attach_contracts in prompt) == ("contracts" in attach)
        if "contracts" in attach:
            assert render_lib.TEST_RULE_C in prompt
            assert prompt.count("Run the tests before accepting a patch") == 1
        else:
            assert render_lib.TEST_RULE in prompt
            assert render_lib.TEST_RULE_C not in prompt
        if suffix == "D":
            assert "graph" not in lowered, condition
            assert "contract" not in lowered, condition
        elif suffix == "G":
            assert "graph fragment" in lowered, condition
            assert "contract" not in lowered, condition
        elif suffix == "C":
            assert "/opt/bus/plan contracts" in prompt, condition
            assert "graph" not in lowered, condition

    assert (
        "attaching the graph fragment and the contracts listed for each"
        in spec_for(task_dir, "A-GC", plan).prompt
    )

    # every condition has its own run identity
    rendered = {condition: spec_for(task_dir, condition, plan) for condition in render_lib.CONDITIONS}
    assert len({spec.condition for spec in rendered.values()}) == len(render_lib.CONDITIONS)


def test_mode_b_formats_exist_only_for_its_artefacts(task_dir, tmp_path):
    plan = make_plan(tmp_path)
    subtasks_format = "- subtasks.json: an ordered JSON list"
    graph_format = 'graph.json: {"nodes": [{"id": node id'
    contracts_format = "- contracts/index.json: {boundary name:"
    check = "Check the plan with `python /opt/bus/plan validate --plan /work/plan` before sending the first task."

    prompts = {
        suffix: spec_for(task_dir, f"B-{suffix}", plan).prompt
        for suffix in ("D", "G", "C", "GC")
    }
    assert subtasks_format in prompts["D"]
    assert graph_format not in prompts["D"]
    assert contracts_format not in prompts["D"]
    assert "You may change the split while you work; keep /work/plan up to date." in prompts["D"]

    assert subtasks_format in prompts["G"]
    assert graph_format in prompts["G"]
    assert contracts_format not in prompts["G"]

    assert subtasks_format in prompts["C"]
    assert graph_format not in prompts["C"]
    assert contracts_format in prompts["C"]

    assert subtasks_format in prompts["GC"]
    assert graph_format in prompts["GC"]
    assert contracts_format in prompts["GC"]

    for prompt in prompts.values():
        assert check in prompt

    # one source: the same paragraph is in the A-plan prompt
    aplan = spec_for(task_dir, "APLAN").prompt
    assert graph_format in aplan
    assert contracts_format in aplan
    assert subtasks_format in aplan


def test_protocol_tool_lines_follow_the_condition(task_dir, tmp_path):
    plan = make_plan(tmp_path)
    for condition in (
        "A-D", "A-G", "A-C", "A-GC", "B-D", "B-G", "B-C", "B-GC"
    ):
        prompt = spec_for(task_dir, condition, plan).prompt
        suffix = condition.split("-", 1)[1]
        attach = render_lib.ATTACH[suffix]
        assert ("graph fragment" in prompt) == ("graph" in attach), condition
        assert ("/opt/bus/plan contracts" in prompt) == ("contracts" in attach), condition


def test_aplan_fine_adds_the_granularity_block_once(task_dir):
    plain = spec_for(task_dir, "APLAN")
    fine = spec_for(task_dir, "APLAN-FINE")
    block = (render_lib.TEMPLATES / "aplan_fine.md").read_text(encoding="utf-8").strip()

    assert fine.mode == "aplan"
    assert fine.prompt == plain.prompt + "\n\n" + block
    assert fine.prompt.count(block) == 1
    assert fine.opus_argv == render_lib.opus_argv(fine.prompt)
    assert fine.rep == 1


def test_a_x_levels_differ_only_in_the_attach_list(task_dir, tmp_path):
    fine = make_fine_plan(tmp_path / "source", 16)
    levels = coarsen_levels(fine, tmp_path)
    for level in render_lib.LEVELS:
        assert (levels / level / "subtasks.json").is_file(), level

    header = (
        "Files to attach with each task (use `cb send --attach <path>`; "
        "attach exactly these and nothing else):"
    )
    for family in render_lib.LEVEL_CONDITIONS:
        prompts: dict[str, str] = {}
        for level in render_lib.LEVELS:
            condition = f"{family}@{level}"
            spec = render_lib.render(task_dir, condition, 1, levels / level)
            assert spec.mode == "pair"
            assert spec.condition == condition
            assert spec.plan_dir == levels / level
            lowered = spec.prompt.lower()
            for word in FORBIDDEN:
                assert word not in lowered, f"{condition}: forbidden word {word!r}"
            prompts[level] = spec.prompt

        prefixes = {prompt.split(header, 1)[0] for prompt in prompts.values()}
        assert len(prefixes) == 1

    for level in render_lib.LEVELS:
        plan_dir = levels / level
        spec = render_lib.render(task_dir, f"A-D@{level}", 1, plan_dir)
        for item in plan_tools.load_subtasks(plan_dir):
            assert f"- {item['id']}: nothing" in spec.prompt, level
        assert "plan/graph/" not in spec.prompt
        assert "plan/contracts/" not in spec.prompt

    for level in render_lib.LEVELS:
        plan_dir = levels / level
        spec = render_lib.render(task_dir, f"A-GC@{level}", 1, plan_dir)
        for item in plan_tools.load_subtasks(plan_dir):
            subtask = item["id"]
            expected = [f"{plan_tools.GRAPH_DIR}/{subtask}.json"]
            expected.extend(plan_tools.contract_files(plan_dir, subtask))
            line = f"- {subtask}: " + ", ".join(f"plan/{name}" for name in expected)
            assert line in spec.prompt, (level, subtask)


@pytest.mark.parametrize(
    "condition",
    ["A-D@s3", "A-D@1", "A-G@s4", "A-C@s4", "B-D@s1", "A-GC@everything"],
)
def test_unknown_or_unsupported_levels_are_rejected(task_dir, tmp_path, condition):
    plan = make_plan(tmp_path)
    with pytest.raises(render_lib.RenderError):
        render_lib.render(task_dir, condition, 1, plan)


def test_opus_argv_is_exact(task_dir, tmp_path):
    plan = make_plan(tmp_path)
    for condition in ("A-G", "B-D", "APLAN"):
        spec = spec_for(task_dir, condition, plan, rep=3)
        expected = (
            "/opt/claude-code/bin/claude.exe",
            "-p",
            spec.prompt,
            "--model",
            "claude-opus-5-5",
            "--output-format",
            "stream-json",
            "--verbose",
            "--permission-mode",
            "bypassPermissions",
            "--disallowedTools",
            "Edit",
            "Write",
            "NotebookEdit",
            "Task",
            "Agent",
            "WebFetch",
            "WebSearch",
        )
        assert spec.opus_argv == expected
        assert spec.rep == 3
        assert spec.task_id == task_dir.name


def test_type2_block_appears_only_with_spec_previous(task_dir, tmp_path):
    plan = make_plan(tmp_path)
    prompt = spec_for(task_dir, "A-D", plan).prompt
    assert "The repository already implements spec_previous.md" not in prompt
    fake = tmp_path / "type2"
    fake.mkdir()
    (fake / "spec.md").write_text("# Task\n", encoding="utf-8")
    (fake / "spec_previous.md").write_text("# Task\n", encoding="utf-8")
    prompt = render_lib.render(fake, "A-D", 1, plan).prompt
    assert "Type 2:" not in prompt
    assert (
        "The repository already implements spec_previous.md; "
        "the change request is at the top of spec.md."
    ) in prompt


# ------------------------------------------------------------- mode-A filtering


def test_mode_a_plan_files_are_filtered_by_condition(task_dir, tmp_path):
    plan = make_plan(tmp_path)
    contract_files = sorted(
        f"contracts/{name}"
        for name in (
            "index.json",
            "pricing_invoices.md",
            "test_pricing_invoices.py",
            "invoices_reports.md",
            "test_invoices_reports.py",
        )
    )
    expected = {
        "D": {"subtasks.json"},
        "G": {"subtasks.json", "graph.json", "graph/s1.json", "graph/s2.json", "graph/s3.json"},
        "C": {"subtasks.json", *contract_files},
        "GC": {
            "subtasks.json",
            "graph.json",
            "graph/s1.json",
            "graph/s2.json",
            "graph/s3.json",
            *contract_files,
        },
    }
    for suffix, keys in expected.items():
        spec = spec_for(task_dir, f"A-{suffix}", plan)
        assert set(spec.plan_files) == keys, suffix
        assert spec.plan_dir == plan
        # contents are the frozen bytes; generated fragments are deterministic JSON
        assert spec.plan_files["subtasks.json"] == (plan / "subtasks.json").read_bytes()
        if "graph/s2.json" in keys:
            payload = json.loads(spec.plan_files["graph/s2.json"])
            assert payload["subtask"] == "s2"
            assert [node["id"] for node in payload["nodes"]] == ["n1", "n2", "n3"]


def test_mode_a_prompt_lists_attachments_per_subtask(task_dir, tmp_path):
    plan = make_plan(tmp_path)
    d = spec_for(task_dir, "A-D", plan).prompt
    assert "attaching nothing" in d
    assert "- s1: nothing" in d
    assert "- s2: plan/graph/" not in d
    assert "attach plan/contracts/" not in d

    g = spec_for(task_dir, "A-G", plan).prompt
    assert "- s1: plan/graph/s1.json" in g
    assert "- s2: plan/graph/s2.json" in g
    assert "attach plan/contracts/" not in g
    assert "plan/contracts/test_pricing_invoices.py" not in g

    c = spec_for(task_dir, "A-C", plan).prompt
    assert "- s1: plan/graph/" not in c
    assert "attach plan/graph/" not in c
    assert "- s1: plan/contracts/pricing_invoices.md, plan/contracts/test_pricing_invoices.py" in c
    assert "plan/contracts/invoices_reports.md" in c

    gc = spec_for(task_dir, "A-GC", plan).prompt
    assert "- s3: plan/graph/s3.json, plan/contracts/invoices_reports.md, " \
           "plan/contracts/test_invoices_reports.py" in gc


def test_mode_b_write_clauses(task_dir):
    clauses = {
        "D": "write /work/plan/subtasks.json, then send them.",
        "G": "write /work/plan/subtasks.json and graph.json, then send them.",
        "C": "write /work/plan/subtasks.json and contracts/, then send them.",
        "GC": "write /work/plan/subtasks.json, graph.json and contracts/, then send them.",
    }
    for suffix, clause in clauses.items():
        assert clause in spec_for(task_dir, f"B-{suffix}").prompt


def test_a_conditions_require_a_plan(task_dir):
    with pytest.raises(render_lib.RenderError):
        render_lib.render(task_dir, "A-G", 1)
    with pytest.raises(render_lib.RenderError):
        render_lib.render(task_dir, "NOPE", 1)
    with pytest.raises(render_lib.RenderError):
        render_lib.render(task_dir / "missing", "B-D", 1)


# ------------------------------------------------------------------ plan tools


def test_validate_accepts_a_hand_made_plan(tmp_path):
    plan = make_plan(tmp_path)
    for args in (
        ("validate", "--plan", str(plan)),
        ("--plan", str(plan), "validate"),
    ):
        proc = run_tool(*args)
        assert proc.returncode == 0, proc.stderr
        summary = json.loads(proc.stdout)
        assert summary == {
            "ok": True,
            "subtasks": 3,
            "requirements": [1, 2, 3, 4],
            "graph": True,
            "boundaries": 2,
        }


def test_validate_normalises_requirement_identifiers(tmp_path):
    plan = make_plan(tmp_path)
    subtasks = json.loads((plan / "subtasks.json").read_text())
    subtasks[1]["requirements"] = ["3"]
    subtasks[2]["requirements"] = ["Requirement 4"]
    (plan / "subtasks.json").write_text(json.dumps(subtasks), encoding="utf-8")
    proc = run_tool("validate", "--plan", str(plan))
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)["requirements"] == [1, 2, 3, 4]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda subtasks, graph, index: subtasks.append(dict(subtasks[0])),
        lambda subtasks, graph, index: subtasks[1].update(depends_on=["s3"]),
        lambda subtasks, graph, index: subtasks[0].update(requirements=["nine"]),
        lambda subtasks, graph, index: graph["edges"].append(
            {"from": "n1", "to": "ghost", "kind": "call"}
        ),
        lambda subtasks, graph, index: graph["subtask_nodes"].pop("s3"),
        lambda subtasks, graph, index: index["pricing_invoices"].update(between=["s1", "ghost"]),
        lambda subtasks, graph, index: index["pricing_invoices"].update(
            files=["contracts/missing.md"]
        ),
    ],
    ids=(
        "duplicate-id",
        "dependency-on-later",
        "bad-requirement",
        "unknown-edge-node",
        "missing-subtask-nodes",
        "unknown-boundary-subtask",
        "missing-contract-file",
    ),
)
def test_validate_rejects_broken_plans(tmp_path, mutate):
    plan = make_plan(tmp_path)
    subtasks = json.loads((plan / "subtasks.json").read_text())
    graph = json.loads((plan / "graph.json").read_text())
    index = json.loads((plan / "contracts" / "index.json").read_text())
    mutate(subtasks, graph, index)
    (plan / "subtasks.json").write_text(json.dumps(subtasks), encoding="utf-8")
    (plan / "graph.json").write_text(json.dumps(graph), encoding="utf-8")
    (plan / "contracts" / "index.json").write_text(json.dumps(index), encoding="utf-8")
    proc = run_tool("validate", "--plan", str(plan))
    assert proc.returncode == 1
    assert "plan:" in proc.stderr


def test_validate_checks_requirement_numbers_against_spec(task_dir, tmp_path):
    plan = make_plan(tmp_path)
    proc = run_tool("validate", "--plan", str(plan), "--spec", str(task_dir / "spec.md"))
    assert proc.returncode == 0, proc.stderr
    subtasks = json.loads((plan / "subtasks.json").read_text())
    subtasks[2]["requirements"] = ["99"]
    (plan / "subtasks.json").write_text(json.dumps(subtasks), encoding="utf-8")
    proc = run_tool("validate", "--plan", str(plan), "--spec", str(task_dir / "spec.md"))
    assert proc.returncode == 1
    assert "requirement 99" in proc.stderr


def test_validate_requires_subtasks_json(tmp_path):
    plan = tmp_path / "plan"
    plan.mkdir()
    proc = run_tool("validate", "--plan", str(plan))
    assert proc.returncode == 1


def test_fragment_is_deterministic_and_one_step_away(tmp_path):
    plan = make_plan(tmp_path)
    first = run_tool("fragment", "s2", "--plan", str(plan))
    assert first.returncode == 0, first.stderr
    path = plan / "graph" / "s2.json"
    assert first.stdout.strip().endswith("graph/s2.json")
    original = path.read_bytes()
    second = run_tool("fragment", "s2", "--plan", str(plan))
    assert second.returncode == 0, second.stderr
    assert path.read_bytes() == original

    payload = json.loads(original)
    assert payload["subtask"] == "s2"
    assert [node["id"] for node in payload["nodes"]] == ["n1", "n2", "n3"]
    assert payload["edges"] == [
        {"from": "n1", "to": "n2", "kind": "call"},
        {"from": "n2", "to": "n3", "kind": "data"},
    ]
    assert "n4" not in {node["id"] for node in payload["nodes"]}


def test_contracts_lists_boundary_files(tmp_path):
    plan = make_plan(tmp_path)
    proc = run_tool("contracts", "s2", "--plan", str(plan))
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "contracts/invoices_reports.md",
        "contracts/pricing_invoices.md",
        "contracts/test_invoices_reports.py",
        "contracts/test_pricing_invoices.py",
    ]
    proc = run_tool("contracts", "s1", "--plan", str(plan))
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        "contracts/pricing_invoices.md",
        "contracts/test_pricing_invoices.py",
    ]
    proc = run_tool("contracts", "ghost", "--plan", str(plan))
    assert proc.returncode == 1


def test_contracts_need_an_index(tmp_path):
    plan = make_plan(tmp_path)
    (plan / "contracts" / "index.json").unlink()
    proc = run_tool("contracts", "s1", "--plan", str(plan))
    assert proc.returncode == 1
    assert "contracts/index.json" in proc.stderr


# ------------------------------------------------------------------- module API


def test_module_api_matches_cli(tmp_path):
    plan = make_plan(tmp_path)
    assert plan_tools.validate_plan(plan)["ok"] is True
    assert plan_tools.fragment_payload(plan, "s1")["nodes"][0]["id"] == "n1"
    assert plan_tools.contract_files(plan, "s1") == [
        "contracts/pricing_invoices.md",
        "contracts/test_pricing_invoices.py",
    ]
