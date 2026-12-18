"""Boundary tests R24 (engine core) -> R13 (convert)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


RATES = "currency,valid_from,rate\nX,2024-01-01T00:00:00Z,2.0\nX,2024-03-01T00:00:00Z,3.0\nX,2024-03-01T00:00:00Z,4.0\nY,2024-01-01T00:00:00Z,\n"


def run(text):
    steps = [{"id": "c", "op": "convert", "input": "l", "amount": "amount", "currency": "currency", "at": "at",
              "rates": "rates", "target": "CZK"},
             {"id": "l", "op": "read_csv", "path": "a.csv",
              "schema": {"amount": "decimal", "currency": "str", "at": "timestamp"}},
             {"id": "rates", "op": "read_csv", "path": "rates.csv",
              "schema": {"currency": "str", "valid_from": "timestamp", "rate": "decimal"}},
             {"id": "w", "op": "write_csv", "path": "o.csv", "input": "c"}]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text, "rates.csv": RATES})


def test_as_of_with_local_time_last_rate_wins_and_half_even():
    # 2024-02-29T20:00:00 New York = 2024-03-01T01:00:00Z -> the 2024-03-01 rate (last one: 4.0)
    text = "amount,currency,at\n1.125,X,2024-02-29T20:00:00\n1.125,X,2024-02-29T18:00:00\n1.125,CZK,2020-01-01T00:00:00Z\n"
    res = run(text)
    assert res.outputs["o.csv"] == ("amount,currency,at,amount_czk\n"
                                    "1.125,X,2024-03-01T01:00:00Z,4.50\n"
                                    "1.125,X,2024-02-29T23:00:00Z,2.25\n"
                                    "1.125,CZK,2020-01-01T00:00:00Z,1.12\n")


def test_null_rate_null_currency_and_null_at_are_no_rate():
    text = "amount,currency,at\n1.00,Y,2024-05-01T00:00:00Z\n1.00,,2024-05-01T00:00:00Z\n1.00,X,\n,X,2024-05-01T00:00:00Z\n"
    res = run(text)
    assert res.outputs["o.csv"] == "amount,currency,at,amount_czk\n,X,2024-05-01T00:00:00Z,\n"
    assert [(x.step, x.source, x.line, x.code) for x in res.rejects] == [
        ("c", "a.csv", 2, "NO_RATE"), ("c", "a.csv", 3, "NO_RATE"), ("c", "a.csv", 4, "NO_RATE")]
