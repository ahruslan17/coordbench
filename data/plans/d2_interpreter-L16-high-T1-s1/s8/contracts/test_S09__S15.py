"""Boundary tests S09 (Dates) -> S15 (Inputs)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def run(src, **kw):
    return tally.Interpreter(kw.pop("files", None)).run(src, **kw)


def test_date_input():
    d = datetime.date(2024, 1, 1)
    assert run("add_days(d, 1)", inputs={"d": d}).value == datetime.date(2024, 1, 2)


def test_datetime_rejected():
    r = run("1", inputs={"d": datetime.datetime(2024, 1, 1)})
    assert [x.code for x in r.diagnostics] == ["INPUT"]


def test_date_input_static_type():
    r = run("d + 1", inputs={"d": datetime.date(2024, 1, 1)})
    errs = [(x.code, x.line, x.col) for x in r.diagnostics if x.severity == "error"]
    assert errs == [("TYPE_MISMATCH", 1, 3)]
