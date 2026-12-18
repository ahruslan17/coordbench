"""Boundary tests S01 -> S20 (dates)."""
from datetime import date

import knob


def run(src):
    return knob.Interpreter().run(src)


def errors(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_invalid_date_literal():
    assert errors(knob.Interpreter().check("@2024-02-30")) == [("SYNTAX", 1, 1)]


def test_date_functions():
    assert run("diff_days(@2024-03-01, @2024-02-28)").value == 2
    assert run("weekday(@2024-03-03)").value == 7
    assert run("add_days(@2024-12-31, 1)").value == date(2025, 1, 1)


def test_printed_form_and_python_value():
    assert run("print(@2024-03-01, [@2024-03-01])").output == ["2024-03-01 [2024-03-01]"]
    value = run("[@2024-01-01]").value
    assert value == [date(2024, 1, 1)]


def test_comparison():
    assert run("@2024-01-01 < @2024-01-02").value is True


def test_type_errors():
    assert errors(run("@2024-01-01 + 1").diagnostics) == [("TYPE_MISMATCH", 1, 13)]
    assert errors(run("add_days(1, 1)").diagnostics) == [("TYPE_MISMATCH", 1, 1)]
