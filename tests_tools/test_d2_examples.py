"""Checks for the D2 examples and for a domain-generic task build."""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from build_task import build, load_domain  # noqa: E402

DOM = load_domain("d2_interpreter")
TASK_REQS = sorted(DOM.REQS)


def _config(i: int):
    rng = random.Random(3000 + i)
    L = rng.randint(4, 32)
    level = ["low", "mid", "high"][i % 3]
    C = DOM.sample_constants(rng)
    S, _ = DOM.DOMAIN.pick(L, level, rng)
    G = sorted(rng.sample(DOM.INVARIANTS, 3))
    return S, G, C


@pytest.mark.parametrize("i", range(60))
def test_examples_of_random_config(i):
    S, G, C = _config(i)
    spec = DOM.render_spec(S, G, C)
    assert spec

    ex = DOM.build_examples(S, C)
    assert "CORE" in ex
    assert 2 <= len(ex["CORE"]) <= 3

    selected = [r for r in TASK_REQS if r in S]
    assert set(ex) == {"CORE", *selected}

    for rid in selected:
        got = ex[rid]
        assert 2 <= len(got) <= 3, (rid, len(got))
        for example in got:
            assert "{{" not in example.text, example.text
            assert "None" not in example.text, example.text
            assert example.text in spec, (rid, example.text)
            compile(example.test, f"<{rid}>", "exec")
            assert example.test.startswith("def test_"), example.test
            assert "pkg." in example.test, example.test

    for example in ex["CORE"]:
        assert "{{" not in example.text, example.text
        assert "None" not in example.text, example.text
        assert example.text in spec, example.text
        compile(example.test, "<CORE>", "exec")


def test_every_selected_requirement_has_an_examples_block():
    S, G, C = _config(0)
    spec = DOM.render_spec(S, G, C)
    selected = [r for r in TASK_REQS if r in S]
    assert spec.count("**Examples.**") == 1 + len(selected)


def test_d2_build_writes_examples_stub_and_hidden_tests(tmp_path):
    d = build("d2_interpreter", 8, "low", 1, 3, tmp_path)
    C = json.loads((d / "hidden" / "task.json").read_text())["constants"]
    pkg = C["pkg"]

    assert (d / "repo" / pkg / "__init__.py").is_file()
    stub = (d / "repo" / pkg / "__init__.py").read_text()
    for name in ("Interpreter", "Diagnostic", "RunResult"):
        assert f"class {name}" in stub, name
    assert "NotImplementedError" in stub

    conftest = (d / "repo" / "tests" / "conftest.py").read_text()
    assert "@pytest.fixture" in conftest and f"import {pkg}" in conftest
    examples = (d / "repo" / "tests" / "test_examples.py").read_text()
    assert examples.startswith('"""Worked examples')
    assert f"import {pkg}" in examples
    compile(examples, "<test_examples.py>", "exec")
    assert "**Examples.**" in (d / "spec.md").read_text()

    assert (d / "hidden" / "formulas.py").is_file()
    assert (d / "hidden" / "tests" / "conftest.py").is_file()
    assert (d / "hidden" / "task.json").is_file()
