"""E18: static architecture metrics of an archived solution.

The fixtures are hand-made mini packages. They never call a model, Docker or
the network. Seam metrics additionally need a tiny git history and the bus
messages that map an ``cb apply`` commit to its subtask.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analysis import arch  # noqa: E402
from analysis import collect as collect_lib  # noqa: E402

TASK = "d1_rental-L8-high-T1-s1"


# ------------------------------------------------------------------- fixtures


def write_files(work: Path, files: dict[str, str]) -> None:
    for relative, content in files.items():
        path = work / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def git(work: Path, *args: str) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "CoordBench",
        "GIT_AUTHOR_EMAIL": "task@localhost",
        "GIT_COMMITTER_NAME": "CoordBench",
        "GIT_COMMITTER_EMAIL": "task@localhost",
    }
    subprocess.run(["git", *args], cwd=work, check=True, env=env)


def make_work(base: Path, files: dict[str, str],
              commits: list[tuple[str, dict[str, str]]] | None = None) -> Path:
    work = base / "work"
    work.mkdir(parents=True)
    write_files(work, files)
    if commits is not None:
        git(work, "init", "-q", "-b", "main")
        git(work, "add", "-A")
        git(work, "commit", "-q", "-m", "task")
        for subject, changed in commits:
            write_files(work, changed)
            git(work, "add", "-A")
            git(work, "commit", "-q", "-m", subject)
    return work


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=1), encoding="utf-8")


# --------------------------------------------------------------- import graph


def test_size_import_graph_cycle_fan_and_scc(tmp_path):
    work = make_work(tmp_path, {
        "pkg/__init__.py": "from . import a\nfrom .b import helper\n",
        "pkg/a.py": "import pkg.b\n\ndef f(x):\n    return x\n",
        "pkg/b.py": "from . import a\n",
        "pkg/tests/test_ignored.py": "import pkg.a\nimport pkg.b\n",
        "plan/subtasks.json": "[]\n",
    })
    values = arch.compute_arch(work)

    assert values["n_modules"] == 3
    assert values["loc"] == 6
    assert values["mean_module_loc"] == 2.0
    assert values["max_module_loc"] == 3

    assert values["n_edges"] == 4
    assert values["density"] == pytest.approx(4 / 6)
    assert values["max_fan_in"] == 2
    assert values["max_fan_out"] == 2
    assert values["n_cycles"] == 1
    assert values["largest_scc"] == 2

    assert values["n_functions"] == 1
    assert values["cc_max"] == 1
    assert values["dup_share"] == 0.0

    assert arch.compute_arch(work) == values


def test_star_and_relative_imports_are_edges(tmp_path):
    work = make_work(tmp_path, {
        "pkg/__init__.py": "from .core import *\n",
        "pkg/core.py": "from . import util\nfrom .util import thing\n",
        "pkg/util.py": "thing = 1\n",
    })
    values = arch.compute_arch(work)
    graph = arch.import_graph(work)

    assert graph["nodes"] == ["pkg", "pkg.core", "pkg.util"]
    assert graph["edges"] == [("pkg", "pkg.core"), ("pkg.core", "pkg.util")]
    assert values["n_edges"] == 2
    assert values["density"] == pytest.approx(2 / 6)
    assert values["max_fan_in"] == 1
    assert values["max_fan_out"] == 1
    assert values["n_cycles"] == 0
    assert values["largest_scc"] == 1


# ----------------------------------------------------------------- complexity


def test_mccabe_known_values(tmp_path):
    source = (
        "def straight(x):\n"
        "    return x\n"
        "\n"
        "def one_if(x):\n"
        "    if x:\n"
        "        return 1\n"
        "    return 0\n"
        "\n"
        "def counted(values):\n"
        "    total = 0\n"
        "    for value in values:\n"
        "        if value and value > 0:\n"
        "            total += value\n"
        "    return total\n"
    )
    work = make_work(tmp_path, {"pkg/__init__.py": source})
    values = arch.compute_arch(work)

    assert arch.function_complexities(source) == [1, 2, 4]
    assert values["n_functions"] == 3
    assert values["cc_mean"] == pytest.approx((1 + 2 + 4) / 3)
    assert values["cc_max"] == 4


def test_mccabe_counts_comprehension_ifs_and_match_cases():
    source = (
        "def classify(values):\n"
        "    selected = [v for v in values if v > 0 if v < 10]\n"
        "    match values:\n"
        "        case []:\n"
        "            return 0\n"
        "        case [x]:\n"
        "            return x\n"
        "        case _:\n"
        "            return 1\n"
    )
    assert arch.function_complexities(source) == [6]


# ---------------------------------------------------------------- duplication


def test_copied_block_in_one_file_is_duplication(tmp_path):
    block = "\n".join(f"VALUE_{index} = {index} * 2" for index in range(60)) + "\n"
    copied = make_work(tmp_path / "copied", {"pkg/__init__.py": block + "\n" + block})
    plain = make_work(tmp_path / "plain", {"pkg/__init__.py": block})

    assert arch.compute_arch(copied)["dup_share"] > 0.0
    assert arch.compute_arch(plain)["dup_share"] == 0.0


def test_identical_files_share_every_fingerprint(tmp_path):
    source = "def parse(text):\n    return text.split(',')\n"
    work = make_work(tmp_path, {
        "pkg/__init__.py": "",
        "pkg/left.py": source,
        "pkg/right.py": source,
    })
    assert arch.compute_arch(work)["dup_share"] == 1.0


# ---------------------------------------------------------------------- seams


def _seam_work(base: Path) -> tuple[Path, Path]:
    plan = [
        {"id": "T1", "title": "one", "text": "Implement R01",
         "requirements": ["1"], "depends_on": []},
        {"id": "T2", "title": "two", "text": "Implement R02",
         "requirements": ["2"], "depends_on": ["T1"]},
    ]
    work = make_work(
        base,
        {
            "plan/subtasks.json": json.dumps(plan),
            "pkg/__init__.py": "A = 1\n",
            "pkg/other.py": "B = 1\n",
            "tests/test_examples.py": "",
        },
        commits=[
            ("apply m_reply1", {"pkg/__init__.py": "A = 2\n"}),
            ("apply m_reply2",
             {"pkg/__init__.py": "A = 3\n", "pkg/other.py": "B = 2\n"}),
        ],
    )
    archive = base / "archive" / "run__A-GC__r1"
    for message_id, parent_id, body in (
        ("m_task1", None, "Implement R01"),
        ("m_task2", None, "Implement R02"),
    ):
        write_json(archive / "bus" / "sent" / f"{message_id}.json", {
            "id": message_id, "thread_id": f"t_{message_id}", "parent_id": parent_id,
            "kind": "task", "body": body, "meta": {"attach": []},
        })
    for reply_id, parent_id in (("m_reply1", "m_task1"), ("m_reply2", "m_task2")):
        write_json(archive / "bus" / "inbox" / reply_id / "message.json", {
            "id": reply_id, "thread_id": f"t_{parent_id}", "parent_id": parent_id,
            "kind": "result", "body": "done", "meta": {},
        })
    return work, archive


def test_two_subtasks_touching_one_file_are_a_seam(tmp_path):
    work, archive = _seam_work(tmp_path)
    values = arch.compute_arch(
        work, archive=archive, condition="A-GC", meta={"mode": "pair"}
    )

    assert values["files_multi_subtask"] == 1
    assert values["share_multi_subtask"] == pytest.approx(0.5)

    solo = arch.compute_arch(work, archive=archive, condition="S0")
    assert solo["files_multi_subtask"] is None
    assert solo["share_multi_subtask"] is None


# -------------------------------------------------------------------- collect


def test_collect_adds_arch_columns(tmp_path):
    run_id = f"{TASK}__A-GC__r1"
    archive = tmp_path / "archive" / run_id
    archive.mkdir(parents=True)
    work = make_work(tmp_path, {
        "pkg/__init__.py": "from . import a\n",
        "pkg/a.py": "def f(x):\n    return x\n",
    })
    with tarfile.open(archive / "work.tar.gz", "w:gz") as handle:
        handle.add(work, arcname="work")
    write_json(archive / "manifest.json", {
        "run_id": run_id, "task_id": TASK, "condition": "A-GC", "rep": 1,
        "duration_s": 1.0, "timeouts": {"run": False},
    })
    (archive / "COMPLETE").write_text("ok\n", encoding="utf-8")

    out = tmp_path / "out"
    collect_lib.collect(tmp_path, out)

    with (out / "runs.csv").open(encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    fields = set(reader.fieldnames or [])
    assert {f"arch_{name}" for name in arch.METRIC_FIELDS} <= fields
    row = rows[0]
    assert row["arch_n_modules"] == "2"
    assert row["arch_n_edges"] == "1"
    assert row["arch_density"] == "0.5"
    assert row["arch_max_fan_out"] == "1"
    assert row["arch_n_cycles"] == "0"
    assert row["arch_largest_scc"] == "1"
