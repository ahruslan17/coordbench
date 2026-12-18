"""Boundary tests b_T10_T24: formatting of block constructs."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def fmt(src):
    return cellar.Interpreter().format_source(src)


def test_if_else_canonical():
    assert fmt("if true { 1 } else { 2 }") == "if true {\n    1\n} else {\n    2\n}\n"


def test_function_body_indented():
    assert fmt("fun add(a,b){a+b};add(1,2)") == "fun add(a, b) {\n    a + b\n}\nadd(1, 2)\n"


def test_case_and_attempt_idempotent_and_behaviour():
    src = ('const v=[1,2,3]\nprint(case v { [h, ...t] => h+len(t), _ => 0 })\n'
           'print(attempt { raise "E" } catch e { e.code })\nconst r={|a:1|}\nprint(r.a)')
    out = fmt(src)
    assert fmt(out) == out
    assert not any(line != line.rstrip() for line in out.split("\n"))
    assert out.endswith("\n") and not out.endswith("\n\n")
    assert cellar.Interpreter().run(src).output == cellar.Interpreter().run(out).output == ["3", "E", "1"]


def test_blank_lines_collapsed_to_one():
    assert fmt("const a = 1\n\n\n\nprint(a)") == "const a = 1\n\nprint(a)\n"
