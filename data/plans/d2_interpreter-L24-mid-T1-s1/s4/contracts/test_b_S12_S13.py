"""Boundary tests b_S12_S13: function envs <-> closures and SHADOWED."""
import knob


def run(src, files=None):
    return knob.Interpreter(files=files).run(src)


def check(src, files=None):
    return knob.Interpreter(files=files).check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_counter_factory_independent_envs():
    src = (
        "func make() {\nvar c = 0\nfunc inc() {\nc = c + 1\nc\n}\ninc\n}\n"
        "const a = make()\nconst b = make()\na()\na()\nb()\na() * 10 + b()"
    )
    assert run(src).value == 32


def test_parameter_shadowing_top_level():
    assert errs(check("const x = 1\nfunc f(x) { x }")) == [("SHADOWED", 2, 8)]


def test_local_shadowing_in_function():
    assert errs(check("var y = 1\nfunc g() { const y = 2\ny }")) == [("SHADOWED", 2, 18)]


def test_sibling_scopes_do_not_conflict():
    assert errs(check("func a() { const t = 1\nt }\nfunc b() { const t = 2\nt }")) == []


def test_builtin_names_are_not_shadowed():
    assert errs(check("func f(len) { len }")) == []


def test_recursion_through_captured_name():
    assert run("func fact(n) { if n <= 1 { 1 } else { n * fact(n - 1) } }\nfact(10)").value == 3628800
