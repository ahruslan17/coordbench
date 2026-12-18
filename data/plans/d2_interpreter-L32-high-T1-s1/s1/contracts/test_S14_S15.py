"""Boundary tests S14 -> S15 (closures and SHADOWED)."""
import knob


def run(src):
    return knob.Interpreter().run(src)


def check(src):
    return [(d.code, d.line, d.col) for d in knob.Interpreter().check(src) if d.severity == "error"]


def test_reads_later_assignment():
    assert run("var x = 1\nfun read() { x }\nx = 2\nread()").value == 2


def test_counter_factory():
    src = "fun mk() {\nvar c = 0\nfun inc() {\nc = c + 1\nc\n}\ninc\n}\nlet f = mk()\nf()\nf()"
    assert run(src).value == 2


def test_shadowing_in_function_body_and_params():
    assert check("let x = 1\nfun f() {\nlet x = 2\nx\n}") == [("SHADOWED", 3, 5)]
    assert check("let a = 1\nfun f(a) { a }") == [("SHADOWED", 2, 7)]


def test_not_shadowing():
    assert check("fun f() {\nlet t = 1\nt\n}\nlet t = 2") == []
    assert check("if true { let q = 1 }\nif true { let q = 2 }") == []
    assert check("let len = 3\nlen") == []
