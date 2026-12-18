"""Boundary tests b_T17_T24: formatting annotations and slices."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def fmt(src):
    return cellar.Interpreter().format_source(src)


def test_annotation_spacing():
    assert fmt("const xs:List[List[Int]]=[[1],[2,3]]") == "const xs: List[List[Int]] = [[1], [2, 3]]\n"


def test_mut_annotation_and_slice():
    out = fmt("mut ys : List[Int] = [1,2,3]\nys = ys[1:3]\nys")
    assert out == "mut ys: List[Int] = [1, 2, 3]\nys = ys[1:3]\nys\n"
    assert fmt(out) == out


def test_behaviour_preserved():
    src = "const xs:List[Int]=[3,1,2];print(len(xs))"
    out = fmt(src)
    assert cellar.Interpreter().run(out).output == ["3"]
