"""Boundary tests R06 (primary keys) -> R21 (incremental): stage order and counters."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


DEF = {"steps": [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"id": "int", "ts": "timestamp"},
                  "key": ["id"], "on_duplicate": "last", "incremental": {"column": "ts"}},
                 {"id": "w", "op": "write_csv", "path": "o.csv"}]}


def test_key_stage_runs_before_watermark_and_counters_add_up():
    state = {}
    ff.Pipeline(DEF, Clock(), state).run({"a.csv": "id,ts\n9,2024-01-01T05:00:00Z\n"})
    text = "id,ts\n1,2024-01-01T09:00:00Z\n1,2024-01-01T04:00:00Z\n2,2024-01-01T06:00:00Z\n,2024-01-01T07:00:00Z\n"
    res = ff.Pipeline(DEF, Clock(), state).run({"a.csv": text})
    # key 'last' keeps (1, 04:00) which is below the watermark 05:00 -> filtered; (2, 06:00) is emitted
    assert res.outputs["o.csv"] == "id,ts\n2,2024-01-01T06:00:00Z\n"
    r = res.report[0]
    assert (r.rows_in, r.rows_out, r.rows_used, r.filtered, r.rejected) == (4, 1, 1, 2, 1)
