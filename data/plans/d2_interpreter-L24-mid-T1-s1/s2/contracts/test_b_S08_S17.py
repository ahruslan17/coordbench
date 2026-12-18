"""Boundary tests b_S08_S17: math builtin result types <-> static checker."""
import knob


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_round_is_dec():
    assert errs(check("const r: Dec = round(1.25, 1)")) == []
    assert errs(check("const r: Int = round(1.25, 1)")) == [("TYPE_MISMATCH", 1, 16)]


def test_pow_is_int():
    assert errs(check("const p: Int = pow(2, 3)")) == []
    assert errs(check("const p: Str = pow(2, 3)")) == [("TYPE_MISMATCH", 1, 16)]


def test_min_of_ints_is_not_rejected():
    assert errs(check("const m: Int = min(1, 2)")) == []
