"""Boundary tests R11 (dates) -> R15 (host functions)."""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import tally  # noqa: E402


def errs(res):
    return [(d.code, d.line, d.col) for d in res.diagnostics if d.severity == "error"]


def test_date_roundtrip():
    i = tally.Interpreter()
    i.register_host("next", lambda d: d + timedelta(days=1), "(Date) -> Date")
    assert i.run("next(@2024-02-29)").value == date(2024, 3, 1)
    assert i.run("weekday(next(@2024-02-29))").value == 5


def test_datetime_result_is_host_error():
    i = tally.Interpreter()
    i.register_host("now", lambda: datetime(2024, 1, 1, 12, 0), "() -> Date")
    assert errs(i.run("now()")) == [("HOST_ERROR", 1, 4)]
