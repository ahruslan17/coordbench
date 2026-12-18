"""Boundary tests S07 -> S10 (half-even rounding of amount_czk, rate ties)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


STEPS = [
    {"id": "l", "op": "read_csv", "path": "a.csv", "schema": {"amount": "decimal", "currency": "str", "at": "timestamp"}},
    {"id": "rates", "op": "read_csv", "path": "rates.csv",
     "schema": {"currency": "str", "valid_from": "timestamp", "rate": "decimal"}},
    {"id": "c", "op": "convert", "input": "l", "amount": "amount", "currency": "currency", "at": "at",
     "rates": "rates", "target": "CZK"},
    {"id": "w", "op": "write_csv", "path": "out.csv"},
]


def test_half_even_to_two_decimals():
    res = freightflow.Pipeline({"steps": STEPS}, Clock()).run({
        "a.csv": "amount,currency,at\n0.125,X,2024-02-01T00:00:00Z\n0.135,X,2024-02-01T00:00:00Z\n",
        "rates.csv": "currency,valid_from,rate\nX,2024-01-01T00:00:00Z,1.0\n"})
    assert res.outputs["out.csv"] == ("amount,currency,at,amount_czk\n0.125,X,2024-02-01T00:00:00Z,0.12\n"
                                      "0.135,X,2024-02-01T00:00:00Z,0.14\n")


def test_same_valid_from_last_wins():
    res = freightflow.Pipeline({"steps": STEPS}, Clock()).run({
        "a.csv": "amount,currency,at\n1.00,X,2024-02-01T00:00:00Z\n",
        "rates.csv": "currency,valid_from,rate\nX,2024-01-01T00:00:00Z,2.0\nX,2024-01-01T00:00:00Z,3.0\n"})
    assert res.outputs["out.csv"] == "amount,currency,at,amount_czk\n1.00,X,2024-02-01T00:00:00Z,3.00\n"
