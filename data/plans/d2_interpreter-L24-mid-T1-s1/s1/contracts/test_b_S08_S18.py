"""Boundary tests b_S08_S18: type model <-> date literals and builtins."""
from datetime import date

import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_literal_and_builtins():
    assert run("@2024-03-01").value == date(2024, 3, 1)
    assert run("add_days(@2024-02-28, 2)").value == date(2024, 3, 1)
    assert run("add_days(@2024-03-01, -1)").value == date(2024, 2, 29)
    assert run("diff_days(@2024-03-01, @2024-02-01)").value == 29
    assert run("weekday(@2024-03-01)").value == 5
    assert run("weekday(@2024-03-03)").value == 7


def test_comparison_and_printing():
    assert run("@2024-01-01 < @2024-01-02").value is True
    assert run("print(@2024-03-01, [@2024-03-01])").output == ["2024-03-01 [2024-03-01]"]


def test_invalid_date_literal():
    assert errs(check("@2024-02-30")) == [("SYNTAX", 1, 1)]


def test_static_types_of_dates():
    assert errs(check("const d: Date = @2024-01-01")) == []
    assert errs(check("const d: Int = @2024-01-01")) == [("TYPE_MISMATCH", 1, 16)]
    assert errs(check("const n: Int = weekday(@2024-01-01)")) == []
    assert errs(check("const d: Date = add_days(@2024-01-01, 1)")) == []
    assert errs(check("@2024-01-01 == 1")) == [("TYPE_MISMATCH", 1, 13)]
