"""Boundary tests R24 (engine core) -> R18 (CSV output options)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


def run(opts, text, schema):
    w = {"id": "w", "op": "write_csv", "path": "o.csv"}
    w.update(opts)
    steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": schema}, w]
    return ff.Pipeline({"steps": steps}, Clock()).run({"a.csv": text})


def test_all_quoting_leaves_null_unquoted_and_timestamps_utc():
    res = run({"quoting": "all", "null": "N"}, "t,s\n2024-01-01T00:00:00+02:00,\n",
              {"t": "timestamp", "s": "str"})
    assert res.outputs["o.csv"] == '"t","s"\n"2023-12-31T22:00:00Z",N\n'


def test_minimal_quoting_uses_custom_delimiter():
    res = run({"delimiter": ";"}, 'a,b\n"x;y","p,q"\n', {"a": "str", "b": "str"})
    assert res.outputs["o.csv"] == 'a;b\n"x;y";p,q\n'


def test_bad_options_are_bad_step():
    def codes(opts):
        w = {"id": "w", "op": "write_csv", "path": "o.csv"}
        w.update(opts)
        steps = [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"a": "int"}}, w]
        return [i.code for i in ff.Pipeline({"steps": steps}, Clock()).validate()]
    assert codes({"delimiter": ";;"}) == ["BAD_STEP"]
    assert codes({"quoting": "none"}) == ["BAD_STEP"]
