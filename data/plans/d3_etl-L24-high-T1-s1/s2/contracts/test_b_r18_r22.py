"""Boundary tests R18 (CSV options) -> R22 (merge uses the same options)."""
import datetime as _dt

import freightflow as ff


class Clock:
    def now(self):
        return _dt.datetime(2024, 1, 1, 12, 0, 0, tzinfo=_dt.timezone.utc)


DEF = {"steps": [{"id": "r", "op": "read_csv", "path": "a.csv", "schema": {"k": "decimal", "name": "str"}},
                 {"id": "w", "op": "write_csv", "path": "o.csv", "mode": "merge", "key": ["k"],
                  "delimiter": ";", "decimal_sep": ",", "null": "NULL"}]}


def test_merge_with_custom_options_is_idempotent():
    inputs = {"a.csv": "k,name\n1.50,B\n2.00,\n", "o.csv": "k;name\n1,50;b\nNULL;x\n"}
    first = ff.Pipeline(DEF, Clock()).run(inputs)
    assert first.outputs["o.csv"] == "k;name\n1,50;B\nNULL;x\n2,00;NULL\n"
    second = ff.Pipeline(DEF, Clock()).run({**inputs, "o.csv": first.outputs["o.csv"]})
    assert second.outputs == first.outputs
