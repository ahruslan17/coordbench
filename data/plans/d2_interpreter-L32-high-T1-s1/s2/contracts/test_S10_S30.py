"""Boundary tests S10 -> S30 (input validation and types)."""
from datetime import date, datetime
from decimal import Decimal

import knob


def run(src, inputs):
    return knob.Interpreter().run(src, inputs=inputs)


def codes(res):
    return [d.code for d in res.diagnostics]


def test_input_static_type():
    res = run('n + "a"', {"n": 1})
    assert [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"] == [("TYPE_MISMATCH", 1, 3)]


def test_structured_inputs():
    assert run("len(cfg.a)", {"cfg": {"a": [1, 2]}}).value == 2
    assert run("d", {"d": Decimal("1.50")}).value == Decimal("1.50")
    assert run("x", {"x": date(2024, 1, 1)}).value == date(2024, 1, 1)
    assert run("flag and true", {"flag": True}).value is True


def test_invalid_inputs():
    for bad in ({"t": datetime(2024, 1, 1)}, {"big": 2 ** 63}, {"bad name": 1}, {"n": None}):
        res = run("1", bad)
        assert codes(res) == ["INPUT"]
        d = res.diagnostics[0]
        assert (d.file, d.line, d.col) == ("<inputs>", 1, 1)
        assert res.value is None and res.output == []
