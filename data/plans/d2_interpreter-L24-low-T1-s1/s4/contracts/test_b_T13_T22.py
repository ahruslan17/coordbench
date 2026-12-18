"""Boundary tests b_T13_T22: date inputs."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import cellar  # noqa: E402


def test_date_input():
    res = cellar.Interpreter().run("print(d)\nadd_days(d, 1)", inputs={"d": datetime.date(2024, 2, 28)})
    assert res.output == ["2024-02-28"]
    assert res.value == datetime.date(2024, 2, 29)


def test_datetime_rejected():
    res = cellar.Interpreter().run("1", inputs={"d": datetime.datetime(2024, 1, 1, 12, 0)})
    assert [d.code for d in res.diagnostics] == ["INPUT"]
    assert res.diagnostics[0].file == "<inputs>"
