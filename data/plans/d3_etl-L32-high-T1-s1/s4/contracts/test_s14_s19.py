"""Boundary tests s14_s19: new-column helper <-> lookup."""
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


def steps(output="score", default=0, code_type="str"):
    return [{"id": "l", "op": "read_csv", "path": "l.csv", "schema": {"id": "int", "code": code_type}},
            {"id": "t", "op": "read_csv", "path": "t.csv", "schema": {"from": "str", "to": "int"}},
            {"id": "k", "op": "lookup", "input": "l", "table": "t", "column": "code", "output": output,
             "default": default},
            {"id": "w", "op": "write_csv", "path": "out.csv"}]


def test_first_match_in_table_order():
    res = run(steps(), {"l.csv": "id,code\n1,aa\n2,zz\n3,\n", "t.csv": "from,to\naa,1\naa,2\n"})
    assert res.outputs["out.csv"] == "id,code,score\n1,aa,1\n2,zz,0\n3,,0\n"
    assert report(res)[2] == ("k", 3, 3, 3, 0, 0)


def test_lookup_validation():
    def codes(s):
        return [i.code for i in sensorium.Pipeline({"steps": s}, Clock()).validate()]
    assert codes(steps(output="code")) == ["BAD_STEP"]
    assert codes(steps(default="x")) == ["BAD_TYPE"]
    assert codes(steps(code_type="int")) == ["BAD_TYPE"]
