"""Boundary tests S01 (core) -> S05 (lists)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


def test_nested_printed_form_quotes_strings():
    res = run('print([1, "a", [true]], "b")')
    assert res.output == ['[1, "a", [true]] b']


def test_negative_index_and_out_of_range():
    assert run("[1, 2, 3][-1]").value == 3
    res = run("[1, 2][5]")
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["INDEX"]
    assert (errs[0].line, errs[0].col) == (1, 7)


def test_huge_index_is_index_error_not_crash():
    res = run("[1][9223372036854775807]")
    assert [d.code for d in errors(res.diagnostics)] == ["INDEX"]


def test_slices_are_clamped():
    assert run("[1, 2, 3][:2]").value == [1, 2]
    assert run("[1, 2, 3][1:]").value == [2, 3]
    assert run("[1, 2, 3][5:9]").value == []


def test_concat_push_and_immutability():
    res = run("let a = [1]\nlet b = push(a, 2)\nprint(a, b)\na + b")
    assert res.output == ["[1] [1, 2]"]
    assert res.value == [1, 1, 2]


def test_list_equality_elementwise():
    assert run("[1, [2]] == [1, [2]]").value is True
    assert run("[1, 2] == [1]").value is False


def test_elements_left_to_right_error_stops_rest():
    res = run('let z = 0\nprint("a")\n[1 / z, print("x")]')
    errs = errors(res.diagnostics)
    assert [d.code for d in errs] == ["DIV_ZERO"]
    assert (errs[0].line, errs[0].col) == (3, 4)
    assert res.output == ["a"]


def test_len_on_list():
    assert run("len([])").value == 0
