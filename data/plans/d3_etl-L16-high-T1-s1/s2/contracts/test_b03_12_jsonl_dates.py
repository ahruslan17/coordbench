"""Boundary tests S03 -> S12 (formatted types written by write_jsonl)."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import freightflow  # noqa: E402


class Clock:
    def now(self):
        return datetime.datetime(2024, 1, 1, 12, tzinfo=datetime.timezone.utc)


def test_formatted_values_canonical_in_jsonl():
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv",
              "schema": {"d": {"type": "date", "format": "MM/DD/YYYY"},
                         "m": {"type": "decimal", "decimal_sep": ","},
                         "t": {"type": "timestamp", "format": "YYYY/MM/DD HH:MM:SS"}}},
             {"id": "j", "op": "write_jsonl", "path": "out.jsonl"}]
    res = freightflow.Pipeline({"steps": steps}, Clock()).run({"a.csv": 'd,m,t\n03/07/2024,"1,50",2024/05/17 13:47:29\n'})
    assert res.outputs["out.jsonl"] == '{"d":"2024-03-07","m":"1.50","t":"2024-05-17T13:47:29Z"}\n'
