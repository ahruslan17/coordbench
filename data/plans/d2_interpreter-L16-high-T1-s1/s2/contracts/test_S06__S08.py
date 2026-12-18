"""Boundary tests S06 (Loops) -> S08 (Closures)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def check(src):
    return tally.Interpreter().check(src)


def errs(diags):
    return [(d.code, d.line, d.col) for d in diags if d.severity == "error"]


def test_per_iteration_capture():
    src = (
        "let fs = []\n"
        "for x in [1, 2, 3] { fn g() { x * 10 }\nfs = push(fs, g) }\n"
        "let f0 = fs[0]\nlet f2 = fs[2]\nf0() + f2()"
    )
    assert run(src).value == 40


def test_closure_updates_outer_from_loop():
    src = "let total = 0\nfn add(v) { total = total + v }\nfor x in [1, 2, 3] { add(x) }\ntotal"
    assert run(src).value == 6


def test_break_inside_function_inside_loop():
    assert errs(check("while true { fn f() { break } }")) == [("SYNTAX", 1, 23)]
