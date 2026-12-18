"""Checks for formulas.py and examples.py over random task configurations."""
from __future__ import annotations

import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "domains" / "d1_rental"))

from build_task import load_domain  # noqa: E402

import examples as examples_module  # noqa: E402

DOM = load_domain("d1_rental")
TASK_REQS = examples_module.TASK_REQS


def _config(i: int):
    rng = random.Random(2000 + i)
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
        assert f"**Examples.**" in spec
        for example in got:
            assert "{{" not in example.text, example.text
            assert "None" not in example.text, example.text
            compile(example.test, f"<{rid}>", "exec")
            assert example.test.startswith("def test_")
            assert "svc." in example.test

    for example in ex["CORE"]:
        assert "{{" not in example.text, example.text
        assert "None" not in example.text, example.text
        compile(example.test, "<CORE>", "exec")


def test_render_annotated_renders_events_table():
    text = DOM.render_annotated()
    assert "{{events_table}}" not in text
    assert "| Call | Events (data keys) |" in text
    assert "*(only if R" in text


def test_examples_have_blocks_for_every_selected_task_requirement():
    S, G, C = _config(0)
    spec = DOM.render_spec(S, G, C)
    selected = [r for r in TASK_REQS if r in S]
    assert spec.count("**Examples.**") == 1 + len(selected)
