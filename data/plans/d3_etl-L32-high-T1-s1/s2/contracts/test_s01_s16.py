"""Boundary tests s01_s16: core references/rejects <-> convert."""
import datetime

import sensorium

UTC = datetime.timezone.utc


class Clock:
    def __init__(self, now=None):
        self._now = now or datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    def now(self):
        return self._now


def run(steps, inputs, clock=None, state=None, **top):
    return sensorium.Pipeline({"steps": steps, **top}, clock or Clock(), state).run(inputs)


def report(res):
    return [(r.step, r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) for r in res.report]


def rejects(res):
    return [(r.step, r.source, r.line, r.code) for r in res.rejects]


def steps(target="EUR", at_type="timestamp"):
    return [{"id": "l", "op": "read_csv", "path": "a.csv",
             "schema": {"amount": "decimal", "currency": "str", "at": at_type}},
            {"id": "rates", "op": "read_csv", "path": "rates.csv",
             "schema": {"currency": "str", "valid_from": "timestamp", "rate": "decimal"}},
            {"id": "c", "op": "convert", "input": "l", "amount": "amount", "currency": "currency", "at": "at",
             "rates": "rates", "target": target},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_target_rate_one_ties_last_wins_and_no_rate_cases():
    inputs = {
        "a.csv": ("amount,currency,at\n"
                  "1.00,EUR,2024-01-01T00:00:00Z\n"
                  "1.00,X,2024-01-01T00:00:00Z\n"
                  "1.00,X,\n"
                  "1.00,Z,2024-01-01T00:00:00Z\n"),
        "rates.csv": ("currency,valid_from,rate\n"
                      "X,2024-01-01T00:00:00Z,0.5\n"
                      "X,2024-01-01T00:00:00Z,0.125\n"
                      "Z,2024-01-01T00:00:00Z,\n"),
    }
    res = run(steps(), inputs, max_reject_ratio=1.0)
    assert res.outputs["out.csv"] == ("amount,currency,at,amount_eur\n"
                                      "1.00,EUR,2024-01-01T00:00:00Z,1.00\n"
                                      "1.00,X,2024-01-01T00:00:00Z,0.12\n")
    assert rejects(res) == [("c", "a.csv", 4, "NO_RATE"), ("c", "a.csv", 5, "NO_RATE")]
    assert report(res)[2] == ("c", 4, 2, 2, 0, 2)


def test_offsetless_at_is_compared_in_utc():
    inputs = {"a.csv": "amount,currency,at\n2.00,X,2024-05-31T21:00:00\n",
              "rates.csv": "currency,valid_from,rate\nX,2024-01-01T00:00:00Z,1.5\nX,2024-06-01T00:00:00Z,3.0\n"}
    res = run(steps(), inputs)
    assert res.outputs["out.csv"] == "amount,currency,at,amount_eur\n2.00,X,2024-06-01T01:00:00Z,6.00\n"


def test_convert_validation():
    def codes(s):
        return [i.code for i in sensorium.Pipeline({"steps": s}, Clock()).validate()]
    assert codes(steps(target="USD")) == ["BAD_STEP"]
    assert codes(steps(at_type="str")) == ["BAD_TYPE"]
