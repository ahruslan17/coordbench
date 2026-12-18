"""Boundary tests S01 -> S10 (convert op with the rates reference)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


L = {"id": "l", "op": "read_csv", "path": "a.csv", "schema": {"amount": "decimal", "currency": "str", "at": "timestamp"}}
RATES = {"id": "rates", "op": "read_csv", "path": "rates.csv",
         "schema": {"currency": "str", "valid_from": "timestamp", "rate": "decimal"}}
C = {"id": "c", "op": "convert", "input": "l", "amount": "amount", "currency": "currency", "at": "at",
     "rates": "rates", "target": "CZK"}
W = {"id": "w", "op": "write_csv", "path": "out.csv"}
RATES_CSV = ("currency,valid_from,rate\nX,2024-01-01T00:00:00Z,2.0\nX,2024-06-01T00:00:00Z,3.0\n"
             "Y,2024-01-01T00:00:00Z,0.5\n")


def run(inputs):
    return freightflow.Pipeline({"steps": [L, RATES, C, W]}, Clock()).run(inputs)


def rep(res):
    return [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report]


def test_as_of_rate_and_report():
    res = run({"a.csv": "amount,currency,at\n10.00,X,2024-03-01T00:00:00Z\n5.00,Y,2024-07-01T00:00:00Z\n"
                        ",X,2024-07-01T00:00:00Z\n", "rates.csv": RATES_CSV})
    assert res.outputs["out.csv"] == ("amount,currency,at,amount_czk\n10.00,X,2024-03-01T00:00:00Z,20.00\n"
                                      "5.00,Y,2024-07-01T00:00:00Z,2.50\n,X,2024-07-01T00:00:00Z,\n")
    assert rep(res)[2] == ("c", 3, 3, 3, 0, 0)


def test_no_rate_rejects_keep_provenance():
    res = run({"a.csv": "amount,currency,at\n1.00,Z,2024-07-01T00:00:00Z\n1.00,,2024-07-01T00:00:00Z\n"
                        "1.00,X,2023-01-01T00:00:00Z\n", "rates.csv": RATES_CSV})
    assert res.outputs["out.csv"] == "amount,currency,at,amount_czk\n"
    assert [(x.step, x.source, x.line, x.code) for x in res.rejects] == [
        ("c", "a.csv", 2, "NO_RATE"), ("c", "a.csv", 3, "NO_RATE"), ("c", "a.csv", 4, "NO_RATE")]
    assert rep(res)[2] == ("c", 3, 0, 0, 0, 3)


def test_target_currency_rate_one():
    res = run({"a.csv": "amount,currency,at\n3.5,CZK,2024-01-01T00:00:00Z\n", "rates.csv": "currency,valid_from,rate\n"})
    assert res.outputs["out.csv"] == "amount,currency,at,amount_czk\n3.5,CZK,2024-01-01T00:00:00Z,3.50\n"


def test_bad_target_is_bad_step():
    p = freightflow.Pipeline({"steps": [L, RATES, dict(C, target="EUR")]}, Clock())
    assert [i.code for i in p.validate()] == ["BAD_STEP"]
