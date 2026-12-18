"""Boundary tests b_S01_S24: runtime error pipeline <-> assert."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_passing_assert_has_no_value():
    res = run('assert 1 < 2, "ok"')
    assert errs(res.diagnostics) == []
    assert res.value is None
    assert run('1\nassert true, "x"').value is None


def test_failing_assert_message_and_position():
    res = run('assert false, "boom"')
    assert errs(res.diagnostics) == [("ASSERT", 1, 1)]
    assert res.diagnostics[0].message == "boom"


def test_output_before_failure_is_kept():
    res = run('print("a")\nassert 1 > 2, "bad"\nprint("b")')
    assert res.output == ["a"]
    assert errs(res.diagnostics) == [("ASSERT", 2, 1)]
    assert res.value is None


def test_message_not_evaluated_when_true():
    res = run('assert true, print("x")')
    assert res.output == []
    assert errs(res.diagnostics) == []


def test_non_bool_condition_at_assert():
    assert errs(run('assert 1, "m"').diagnostics) == [("TYPE_MISMATCH", 1, 1)]
    assert errs(run('const k = 1\nassert k, "m"').diagnostics) == [("TYPE_MISMATCH", 2, 1)]


def test_non_str_message():
    assert errs(run("assert false, 1").diagnostics) == [("TYPE_MISMATCH", 1, 1)]
