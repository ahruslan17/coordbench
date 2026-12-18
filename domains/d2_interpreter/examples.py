"""Worked examples for domain D2 (mini-language interpreter).

Every expected value is computed by ``formulas.Rules`` from the task constants or is a literal fact
stated by the spec text; nothing here runs an implementation.  ``examples(S, C)`` returns a dict with
the key ``"CORE"`` plus one key per selected requirement that this task covers.

Each example is a pair: a Markdown sentence for ``spec.md`` and a pytest test for the starting
repository's ``tests/test_examples.py``.  Both use the task's sampled keywords; the test calls only
the public API of the package (``Interpreter``, ``RunResult``, ``Diagnostic``) through the ``pkg``
fixture defined in the generated ``conftest.py``.
"""
from __future__ import annotations

import datetime
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
import importlib.util
import sys

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("d2_example_formulas", HERE / "formulas.py")
_formulas = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _formulas
_spec.loader.exec_module(_formulas)
Rules = _formulas.Rules

TASK_REQS = [f"R{i:02d}" for i in range(1, 33)]


@dataclass
class Example:
    text: str
    test: str


# ---------------------------------------------------------------- test helpers

def _src(r: Rules, source: str) -> str:
    return repr(r.mapped(source))


def _one(r: Rules, source: str) -> str:
    """One-line rendering of a program for the spec text (``;`` also ends a statement)."""
    return r.mapped(source).replace("\n", "; ")


def _fn(name: str, lines: list[str]) -> str:
    return "\n".join([f"def {name}(pkg):"] + ["    " + ln for ln in lines])


def _described(checks: list[str], var: str) -> str:
    """Short description of the outcome asserted by the checks, for the spec text."""
    prefixes = (f"assert {var}.value == ", "assert res.value == ", "assert diags == ")
    for line in checks:
        for prefix in prefixes:
            if line.startswith(prefix):
                return f"= `{line[len(prefix):]}`"
        if line.startswith(f"assert {var}.output == "):
            return f"prints `{line[len(f'assert {var}.output == '):]}`"
    for line in checks:
        if " not in " in line and ".code" in line:
            return "reports no error"
        if ".code" in line and "==" in line:
            codes = line.rsplit("==", 1)[1].strip()
            return f"reports `{codes}`"
    for line in checks:
        if f"{var}.value is None" in line:
            return "returns no value"
    return "reports no error"


def _run(r: Rules, name: str, source: str, checks: list[str], setup: list[str] | None = None,
         var: str = "res", caller: str = "pkg.Interpreter()", **kwargs) -> Example:
    call = f"{caller}.run({_src(r, source)}"
    if kwargs:
        call += ", " + ", ".join(f"{k}={v}" for k, v in kwargs.items())
    lines = list(setup or [])
    lines.append(f"{var} = {call})")
    lines += checks
    text = f"`{_one(r, source)}` {_described(checks, var)}."
    return Example(text, _fn(name, lines))


def _check(r: Rules, name: str, source: str, checks: list[str], setup: list[str] | None = None) -> Example:
    lines = list(setup or [])
    lines.append(f"diags = pkg.Interpreter().check({_src(r, source)})")
    lines += checks
    text = f"`{_one(r, source)}` {_described(checks, 'diags')} on check."
    return Example(text, _fn(name, lines))


def _no_errors(var: str = "res") -> str:
    return f'assert [d for d in {var}.diagnostics if d.severity == "error"] == []'


def _value(expr: str) -> str:
    return f"assert res.value == {expr}"


def _value_type(expr: str) -> str:
    return f"assert type(res.value) is {expr}"


def _output(values: list[str]) -> str:
    return f"assert res.output == {values!r}"


def _codes(expected: list[str]) -> str:
    return f'assert [d.code for d in res.diagnostics if d.severity == "error"] == {expected!r}'


def _diag_codes(expected: list[str]) -> str:
    return f'assert [d.code for d in diags if d.severity == "error"] == {expected!r}'


def _pos(r: Rules, source: str, needle: str, nth: int = 0) -> tuple[int, int]:
    return r.pos(source, needle, nth)


def _at(prefix: str, r: Rules, source: str, needle: str, nth: int = 0) -> str:
    line, col = _pos(r, source, needle, nth)
    return f"assert ({prefix}.line, {prefix}.col) == ({line}, {col})"


def _first_error() -> str:
    return 'd = [x for x in res.diagnostics if x.severity == "error"][0]'


# ---------------------------------------------------------------- CORE

def _core(r: Rules) -> list[Example]:
    q = Rules(r.C, set())
    return [
        _run(q, "test_examples_core_precedence", "let x = 1 + 2 * 3\nx", [_value("7")]),
        _run(q, "test_examples_core_if_expression",
             "let x = if 2 > 1 { 10 } else { 20 }\nx", [_value("10")]),
        _run(q, "test_examples_core_integer_division",
             "let a = 10 / 3\nlet b = 10 % 3\na * 100 + b",
             [_value(str(q.div(10, 3) * 100 + q.rem(10, 3)))]),
    ]


# ---------------------------------------------------------------- R01..R32

def _r01(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r01_len", 'let s = "héllo"\nlen(s)', [_value("5")]),
        _run(r, "test_examples_r01_index", '"abc"[1]', [_value('"b"')]),
        _run(r, "test_examples_r01_concat", '"a" + "b" + "c"', [_value('"abc"')]),
    ]


def _r02(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r02_add", "let a = 12.50 + 1.5\na",
             [_value('Decimal("14.00")')]),
        _run(r, "test_examples_r02_scale", "let b = 2.0 * 3.00\nb",
             [_value('Decimal("6.000")')]),
        _run(r, "test_examples_r02_compare", "2.25 > 1.5", [_value("True")]),
    ]


def _r03(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r03_inline", "let x = 1 /* inline */ + 2\nx", [_value("3")]),
        _run(r, "test_examples_r03_multiline",
             "/* first\n   second */\nlet y = 5\ny", [_value("5")]),
    ]


def _r04(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r04_expression", 'let n = 2\n"n=${n + 1}"', [_value('"n=3"')]),
        _run(r, "test_examples_r04_nested", '"${"x" + "y"}!"', [_value('"xy!"')]),
        _run(r, "test_examples_r04_two", 'let s = "v"\n"${s}-${1 + 1}"', [_value('"v-2"')]),
    ]


def _r05(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r05_and", "true and false", [_value("False")]),
        _run(r, "test_examples_r05_or", "true or false", [_value("True")]),
        _run(r, "test_examples_r05_not", "not false", [_value("True")]),
    ]


def _r06(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r06_literal", "[1, 2, 3]", [_value("[1, 2, 3]")]),
        _run(r, "test_examples_r06_len", "len([1, 2, 3])", [_value("3")]),
        _run(r, "test_examples_r06_slice", "[10, 20, 30, 40][1:3]", [_value("[20, 30]")]),
    ]


def _r07(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r07_field", "let rec = {| a: 1, b: 2 |}\nrec.a", [_value("1")]),
        _run(r, "test_examples_r07_with", 'with({| a: 1 |}, "a", 9).a', [_value("9")]),
        _run(r, "test_examples_r07_add_field", 'let rec = {| a: 1 |}\nwith(rec, "b", 2).b',
             [_value("2")]),
    ]


def _r08(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r08_coalesce", "nil ?? 5", [_value("5")]),
        _run(r, "test_examples_r08_coalesce_variable", "let x = nil\nx ?? 3", [_value("3")]),
        _run(r, "test_examples_r08_equality", "nil == nil", [_value("True")]),
    ]


def _r09(r: Rules) -> list[Example]:
    src = "let z: Int = true"
    line, col = _pos(r, src, "true")
    return [
        _run(r, "test_examples_r09_annotation", "let x: Int = 1 + 2\nx", [_value("3")]),
        _run(r, "test_examples_r09_bool", "let b: Bool = true\nb", [_value("True")]),
        _check(r, "test_examples_r09_static_mismatch", src, [
            _diag_codes(["TYPE_MISMATCH"]),
            f'assert (diags[0].line, diags[0].col) == ({line}, {col})',
        ]),
    ]


def _r10(r: Rules) -> list[Example]:
    src = "let xs: List[Int] = [1, true]"
    line, col = _pos(r, src, "true")
    return [
        _run(r, "test_examples_r10_list_annotation", "let xs: List[Int] = [1, 2]\nlen(xs)",
             [_value("2")]),
        _run(r, "test_examples_r10_nested", "let ys: List[List[Int]] = [[1], [2, 3]]\nlen(ys)",
             [_value("2")]),
        _check(r, "test_examples_r10_element_mismatch", src, [
            _diag_codes(["TYPE_MISMATCH"]),
            f'assert (diags[0].line, diags[0].col) == ({line}, {col})',
        ]),
    ]


def _r11(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r11_while",
             f"{r.mut} i = 0\n{r.mut} total = 0\nwhile i < 3 {{ total = total + i\ni = i + 1 }}\ntotal",
             [_value("3")]),
        _run(r, "test_examples_r11_continue",
             f"{r.mut} i = 0\n{r.mut} n = 0\nwhile i < 5 {{\ni = i + 1\nif i == 3 {{ continue }}\nn = n + 1\n}}\nn",
             [_value("4")]),
    ]


def _r12(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r12_wildcard", "match 2 { 1 => 10, _ => 20 }", [_value("20")]),
        _run(r, "test_examples_r12_literal", "match 1 { 1 => 10, _ => 20 }", [_value("10")]),
        _run(r, "test_examples_r12_binding", "match 5 { n => n + 1 }", [_value("6")]),
    ]


def _r13(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r13_call", "fn add(a, b) { a + b }\nadd(2, 3)", [_value("5")]),
        _run(r, "test_examples_r13_default", "fn inc(x, d = 1) { x + d }\ninc(4)", [_value("5")]),
        _run(r, "test_examples_r13_named", "fn inc(x, d = 1) { x + d }\ninc(5, d = 2)",
             [_value("7")]),
    ]


def _r14(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r14_sees_later_assignment",
             f"{r.mut} x = 1\nfn read() {{ x }}\nx = 2\nread()", [_value("2")]),
        _run(r, "test_examples_r14_assignment_inside",
             f"{r.mut} x = 1\nfn bump() {{ x = x + 1 }}\nbump()\nbump()\nx", [_value("3")]),
    ]


def _r15(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r15_lambda", "let f = |x| x * 2\nf(3)", [_value("6")]),
        _run(r, "test_examples_r15_map", "map([1, 2, 3], |x| x + 1)", [_value("[2, 3, 4]")]),
        _run(r, "test_examples_r15_reduce", "reduce([1, 2, 3], |a, b| a + b, 0)", [_value("6")]),
    ]


def _r16(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r16_raise_catch", 'try { raise "E" } catch e { e.code }',
             [_value('"E"')]),
        _run(r, "test_examples_r16_try_value", 'let code = try { raise "E" } catch e { e.code }\ncode',
             [_value('"E"')]),
        _run(r, "test_examples_r16_runtime_error",
             "let z = 0\ntry { 10 / z } catch e { e.code }", [_value('"DIV_ZERO"')]),
    ]


def _r17(r: Rules) -> list[Example]:
    src = "let x = 1\nx = 2"
    line, col = _pos(r, src, "x", 1)
    return [
        _run(r, "test_examples_r17_var", "var x = 1\nx = 2\nx", [_value("2")]),
        _check(r, "test_examples_r17_immutable", src, [
            _diag_codes(["IMMUTABLE"]),
            f'assert (diags[0].line, diags[0].col) == ({line}, {col})',
        ]),
    ]


def _r18(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r18_upper", 'upper("añb")', [_value('"AÑB"')]),
        _run(r, "test_examples_r18_split", 'len(split("a,b,c", ","))', [_value("3")]),
        _run(r, "test_examples_r18_join", 'join(["a", "b"], "-")', [_value('"a-b"')]),
    ]


def _r19(r: Rules) -> list[Example]:
    rounded = r.rounded(Decimal("2.345"), 2)
    return [
        _run(r, "test_examples_r19_min", "min(3, 5)", [_value("3")]),
        _run(r, "test_examples_r19_pow", "pow(2, 10)", [_value("1024")]),
        _run(r, "test_examples_r19_round", "round(2.345, 2)",
             [_value(f'Decimal("{rounded}")')]),
    ]


def _r20(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r20_literal", "@2024-03-01",
             [_value("datetime(2024, 3, 1).date()")]),
        _run(r, "test_examples_r20_add_days", "add_days(@2024-02-28, 2)",
             [_value("datetime(2024, 3, 1).date()")]),
        _run(r, "test_examples_r20_weekday", "weekday(@2024-03-01)", [_value("5")]),
    ]


def _r21(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r21_places", "fmt(1234567, 2)", [_value(repr(r.fmt(1234567, 2)))]),
        _run(r, "test_examples_r21_negative", "fmt(-1234, 0)", [_value(repr(r.fmt(-1234, 0)))]),
        _run(r, "test_examples_r21_zero_places", "fmt(5, 2)", [_value('"5.00"')]),
    ]


def _r22(r: Rules) -> list[Example]:
    return [
        _run(r, "test_examples_r22_numbers", "sort([3, 1, 2])", [_value("[1, 2, 3]")]),
        _run(r, "test_examples_r22_duplicates", "sort([2, 1, 2])", [_value("[1, 2, 2]")]),
        _run(r, "test_examples_r22_new_list", "let xs = [3, 1, 2]\nlet ys = sort(xs)\nxs",
             [_value("[3, 1, 2]")]),
    ]


def _r23(r: Rules) -> list[Example]:
    pub = "pub " if "R24" in r.S else ""
    files = repr({"lib": r.mapped(f"{pub}let answer = 40\n{pub}let two = 2")})
    once = repr({"lib": r.mapped('print("loaded")')})
    missing = "import \"nope\""
    line, col = _pos(r, missing, '"nope"')
    return [
        _run(r, "test_examples_r23_binding", 'import "lib"\nanswer + two', [_value("42")],
             setup=[f"files = {files}", "interp = pkg.Interpreter(files=files)"],
             caller="interp"),
        _run(r, "test_examples_r23_run_once", 'import "lib"\nimport "lib"\n1',
             [_value("1"), _output(["loaded"])],
             setup=[f"files = {once}", "interp = pkg.Interpreter(files=files)"],
             caller="interp"),
        _check(r, "test_examples_r23_unknown", missing, [
            _diag_codes(["IMPORT"]),
            f'assert (diags[0].line, diags[0].col) == ({line}, {col})',
        ]),
    ]


def _r24(r: Rules) -> list[Example]:
    files = repr({"mod": r.mapped("pub let shown = 7\nlet hidden = 8")})
    hidden = 'import "mod"\nhidden'
    line, col = _pos(r, hidden, "hidden")
    return [
        _run(r, "test_examples_r24_public", 'import "mod"\nshown', [_value("7")],
             setup=[f"files = {files}", "interp = pkg.Interpreter(files=files)"],
             caller="interp"),
        _run(r, "test_examples_r24_private", hidden, [
            'd = [x for x in res.diagnostics if x.severity == "error"][0]',
            'assert d.code == "UNDEFINED"',
            f'assert (d.line, d.col) == ({line}, {col})',
        ], setup=[f"files = {files}", "interp = pkg.Interpreter(files=files)"],
             caller="interp"),
    ]


def _r25_examples(r: Rules) -> list[Example]:
    spaces = r.mapped("let x = 1 + 2 * 3") + "\n"
    braced = (r.mapped("if true {") + "\n    1\n" + r.mapped("} else {") + "\n    2\n}\n")
    lines = r.mapped("let a = 1") + "\n" + r.mapped("let b = 2") + "\n"
    return [
        Example(f"Formatting `{r.mapped('let x=1+2*3')}` gives `{spaces.strip()}` and one trailing newline.",
                _fn("test_examples_r25_spaces", [
                    f"src = {r.mapped('let x=1+2*3')!r}",
                    "out = pkg.Interpreter().format_source(src)",
                    f"assert out == {spaces!r}",
                ])),
        Example(f"Formatting `{_one(r, 'if true { 1 } else { 2 }')}` gives one statement per line and `}} else {{` on one line.",
                _fn("test_examples_r25_braces", [
                    f"src = {r.mapped('if true { 1 } else { 2 }')!r}",
                    "out = pkg.Interpreter().format_source(src)",
                    f"assert out == {braced!r}",
                ])),
        Example(f"Formatting `{_one(r, 'let a = 1; let b = 2')}` replaces the `;` with a newline.",
                _fn("test_examples_r25_semicolon", [
                    f"src = {r.mapped('let a = 1; let b = 2')!r}",
                    "out = pkg.Interpreter().format_source(src)",
                    f"assert out == {lines!r}",
                ])),
    ]


def _r26(r: Rules) -> list[Example]:
    cap = r.C["max_errors"]
    broken = "\n".join(f"let a{i} = = {i}" for i in range(cap + 2))
    return [
        _check(r, "test_examples_r26_several", "let a = = 1\nlet b = = 2", [
            _diag_codes(["SYNTAX", "SYNTAX"]),
        ]),
        _check(r, "test_examples_r26_cap", broken, [
            f"assert len([d for d in diags if d.severity == 'error']) == {cap}",
        ]),
    ]


def _r27(r: Rules) -> list[Example]:
    src = "let unused = 1\nprint(2)"
    line, col = _pos(r, src, "unused")
    return [
        _run(r, "test_examples_r27_unused", src, [
            _no_errors(),
            _output(["2"]),
            'assert [d.code for d in res.diagnostics if d.severity == "warning"] == ["UNUSED_VAR"]',
            f'assert (res.diagnostics[0].line, res.diagnostics[0].col) == ({line}, {col})',
        ]),
        _run(r, "test_examples_r27_underscore", "let _unused = 1\n2", [
            _no_errors(),
            _value("2"),
            'assert [d for d in res.diagnostics if d.code == "UNUSED_VAR"] == []',
        ]),
        _run(r, "test_examples_r27_does_not_block", "let unused = 1\n2", [
            _no_errors(),
            _value("2"),
        ]),
    ]


def _r28(r: Rules) -> list[Example]:
    if "R13" in r.S:
        src = "fn f(a) { a + 1 }\nf(2)"
        trace = ["call f(2)", "return f -> 3"]
        body = [_value("3"), f"assert res.trace == {trace!r}"]
        name = "test_examples_r28_call"
    else:
        src = "let g = |x| x + 1\ng(2)"
        trace = ["call <fn>(2)", "return <fn> -> 3"]
        body = [_value("3"), f"assert res.trace == {trace!r}"]
        name = "test_examples_r28_lambda"
    return [
        _run(r, name, src, body, trace="True"),
        _run(r, "test_examples_r28_without_trace", src, ["assert res.trace == []"]),
    ]


def _r29(r: Rules) -> list[Example]:
    div = "1 / 0"
    line, col = _pos(r, div, "/")
    over = "9223372036854775807 + 1"
    oline, ocol = _pos(r, over, "+")
    return [
        _check(r, "test_examples_r29_div_zero", div, [
            _diag_codes(["DIV_ZERO"]),
            f'assert (diags[0].line, diags[0].col) == ({line}, {col})',
        ]),
        _check(r, "test_examples_r29_overflow", over, [
            _diag_codes(["OVERFLOW"]),
            f'assert (diags[0].line, diags[0].col) == ({oline}, {ocol})',
        ]),
        _check(r, "test_examples_r29_non_constant", "let z = 0\n10 / z", [
            'assert "DIV_ZERO" not in [d.code for d in diags if d.severity == "error"]',
        ]),
    ]


def _r30(r: Rules) -> list[Example]:
    arity = "double(1, 2)"
    aline, acol = _pos(r, arity, "(")
    boom = "boom(1)"
    bline, bcol = _pos(r, boom, "(")
    return [
        Example("`double(21)` calls the host function and converts its result back to an `Int`.",
                _fn("test_examples_r30_call", [
                    'interp = pkg.Interpreter()',
                    'interp.register_host("double", lambda v: v * 2, "(Int) -> Int")',
                    f"res = interp.run({_src(r, 'double(21)')})",
                    _no_errors(),
                    _value("42"),
                    _value_type("int"),
                ])),
        Example(f"`{arity}` has the wrong number of arguments, an `ARITY` error at the call's `(`.",
                _fn("test_examples_r30_arity", [
                    'interp = pkg.Interpreter()',
                    'interp.register_host("double", lambda v: v * 2, "(Int) -> Int")',
                    f"res = interp.run({_src(r, arity)})",
                    _codes(["ARITY"]),
                    _first_error(),
                    f'assert (d.line, d.col) == ({aline}, {acol})',
                ])),
        Example("An exception inside the host function becomes `HOST_ERROR` at the call's `(`.",
                _fn("test_examples_r30_host_error", [
                    "def boom(v):",
                    '    raise ValueError("nope")',
                    'interp = pkg.Interpreter()',
                    'interp.register_host("boom", boom, "(Int) -> Int")',
                    f"res = interp.run({_src(r, boom)})",
                    _codes(["HOST_ERROR"]),
                    _first_error(),
                    f'assert (d.line, d.col) == ({bline}, {bcol})',
                ])),
    ]


def _r31(r: Rules) -> list[Example]:
    immutable = "x = 1"
    iline, icol = _pos(r, immutable, "x")
    return [
        _run(r, "test_examples_r31_int", "n + 1", [_value("42")], inputs='{"n": 41}'),
        _run(r, "test_examples_r31_bad_type", "1", [
            'assert [d.code for d in res.diagnostics] == ["INPUT"]',
            'assert res.diagnostics[0].file == "<inputs>"',
            'assert (res.diagnostics[0].line, res.diagnostics[0].col) == (1, 1)',
        ], inputs='{"x": object()}'),
        _run(r, "test_examples_r31_immutable", immutable, [
            'd = [x for x in res.diagnostics if x.severity == "error"][0]',
            'assert d.code == "IMMUTABLE"',
            f'assert (d.line, d.col) == ({iline}, {icol})',
        ], inputs='{"x": 2}'),
    ]


def _r32(r: Rules) -> list[Example]:
    fail = 'assert false, "boom"'
    fline, fcol = _pos(r, fail, "assert")
    nonbool = 'assert 1, "m"'
    nline, ncol = _pos(r, nonbool, "assert")
    return [
        _run(r, "test_examples_r32_pass", 'assert 1 < 2, "ok"', [
            _no_errors(), "assert res.value is None",
        ]),
        _run(r, "test_examples_r32_fail", fail, [
            _codes(["ASSERT"]),
            _first_error(),
            'assert d.message == "boom"',
            f'assert (d.line, d.col) == ({fline}, {fcol})',
        ]),
        _run(r, "test_examples_r32_non_bool", nonbool, [
            _codes(["TYPE_MISMATCH"]),
            _first_error(),
            f'assert (d.line, d.col) == ({nline}, {ncol})',
        ]),
    ]


_BUILDERS = {
    "R01": _r01, "R02": _r02, "R03": _r03, "R04": _r04, "R05": _r05, "R06": _r06, "R07": _r07,
    "R08": _r08, "R09": _r09, "R10": _r10, "R11": _r11, "R12": _r12, "R13": _r13, "R14": _r14,
    "R15": _r15, "R16": _r16, "R17": _r17, "R18": _r18, "R19": _r19, "R20": _r20, "R21": _r21,
    "R22": _r22, "R23": _r23, "R24": _r24, "R25": _r25_examples, "R26": _r26, "R27": _r27,
    "R28": _r28, "R29": _r29, "R30": _r30, "R31": _r31, "R32": _r32,
}


def examples(S: set[str], C: dict) -> dict[str, list[Example]]:
    r = Rules(C, set(S))
    out = {"CORE": _core(r)}
    for rid in TASK_REQS:
        if rid in S:
            out[rid] = _BUILDERS[rid](r)
    return out
