"""Boundary tests S13 (functions) -> S14 (closures)."""
import tally


def run(src):
    return tally.Interpreter().run(src)


def errors(diags):
    return [d for d in diags if d.severity == "error"]


COUNTER = """fun make() {
  var c = 0
  fun inc() {
    c = c + 1
    c
  }
  inc
}
let a = make()
let b = make()
a()
a()
b()
print(a(), b())
"""


def test_independent_counters():
    res = run(COUNTER)
    assert errors(res.diagnostics) == []
    assert res.output == ["3 2"]


def test_parameter_captured_by_inner_function():
    res = run("fun adder(n) { fun add(x) { x + n }\nadd }\nlet add5 = adder(5)\nadd5(10)")
    assert errors(res.diagnostics) == []
    assert res.value == 15


def test_recursive_closure_sees_itself():
    src = "fun outer() { fun down(n) { if n == 0 { 0 } else { down(n - 1) } }\ndown(3) }\nouter()"
    assert run(src).value == 0
