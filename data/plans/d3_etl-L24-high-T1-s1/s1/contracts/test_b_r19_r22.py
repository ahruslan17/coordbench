"""Boundary tests R19 (write_jsonl) -> R22 (merge for JSON Lines)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


DEF = {"steps": [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "d": "decimal"}},
                 {"id": "w", "op": "write_jsonl", "path": "o.jsonl", "mode": "merge", "key": ["id"]}]}


def test_jsonl_merge_replaces_in_place_and_appends():
    inputs = {"a.csv": "id,d\n2,2.50\n4,\n", "o.jsonl": '{"id":1,"d":"1.0"}\n{"id":2,"d":"9.9"}\n'}
    first = ff.Pipeline(DEF, Clock()).run(inputs)
    assert first.outputs["o.jsonl"] == '{"id":1,"d":"1.0"}\n{"id":2,"d":"2.50"}\n{"id":4,"d":null}\n'
    second = ff.Pipeline(DEF, Clock()).run({**inputs, "o.jsonl": first.outputs["o.jsonl"]})
    assert second.outputs == first.outputs
    assert [x.rows_out for x in second.report] == [2, 2]
