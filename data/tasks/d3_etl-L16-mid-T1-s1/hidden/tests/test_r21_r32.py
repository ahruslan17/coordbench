"""R21-R32: quality checks, reject threshold, quality report, CSV/JSON Lines output options,
partitioned output, top-N, incremental runs, idempotent merge writers, late data, explain and
dependency order, plus one test per remaining coupling edge (E9).

Expected values come from ``formulas.Rules`` (the spec text written as formulas) or from literal
facts the spec states, e.g. the sampled ``reject_ratio``, ``top_n`` and ``grace`` constants.
Reject-expecting runs go through ``oracle.run_result`` because R22 only changes how a high reject
ratio is reported; the R22 tests call ``run`` directly because they assert the error itself.
"""
import datetime
import json
from decimal import Decimal

import pytest

from oracle import (R, codes, counters, defn, error_class, has_code, issue, output, quality,
                    reader, reject_codes, reject_tuples, run_result, step, warning_tuples, writer)

UTC = datetime.timezone.utc
SID = {"id": "int"}


def _run(make, steps, inputs, state=None):
    return run_result(make(defn(*steps), state), inputs)


def _typed(schema, raw):
    """Parsed rows of a CSV input given as raw field lists (the formula side of the reader)."""
    return [{c: R.parse_cell(t, v) for c, t, v in zip(schema, schema.values(), row)} for row in raw]


# ================================================================ R21 quality checks

S21 = {"id": "int", "name": "str", "amount": "int"}


def _check_pipeline(make, rules, raw, schema=None):
    schema = schema or S21
    steps = [reader("r", "a.csv", schema), step("c", "check", rules=rules), writer("w")]
    return make(defn(*steps)), {"a.csv": R.csv(raw, list(schema))}


@pytest.mark.reqs("R21")
def test_r21_error_rules_reject_with_check_codes_and_counters(make, csv):
    rules = [{"col": "name", "rule": "not_null", "level": "error"},
             {"col": "amount", "rule": "range", "min": 0, "max": 50, "level": "error"}]
    raw = [["1", "ok", "10"], ["2", "", "20"], ["3", "ok", "99"], ["4", "ok", "10"]]
    p, inputs = _check_pipeline(make, rules, raw)
    res = run_result(p, inputs)
    assert reject_tuples(res) == [("c", "a.csv", 3, "CHECK_NOT_NULL"),
                                  ("c", "a.csv", 4, "CHECK_RANGE")]
    assert output(res) == "id,name,amount\n1,ok,10\n4,ok,10\n"
    assert counters(res, "c") == (4, 2, 2, 0, 2)


@pytest.mark.reqs("R21")
def test_r21_regex_rule_rejects_values_outside_the_pattern(make, csv):
    schema = {"id": "int", "code": "str"}
    rules = [{"col": "code", "rule": "regex", "pattern": "^[a-z]+$", "level": "error"}]
    raw = [["1", "abc"], ["2", "a1"], ["3", "ABC"]]
    p, inputs = _check_pipeline(make, rules, raw, schema=schema)
    res = run_result(p, inputs)
    assert reject_codes(res, "c") == ["CHECK_REGEX", "CHECK_REGEX"]
    assert reject_tuples(res) == [("c", "a.csv", 3, "CHECK_REGEX"),
                                  ("c", "a.csv", 4, "CHECK_REGEX")]
    assert output(res) == "id,code\n1,abc\n"


@pytest.mark.reqs("R21")
def test_r21_unique_keeps_the_first_occurrence_in_input_order(make, csv):
    schema = {"id": "int", "code": "str"}
    rules = [{"col": "code", "rule": "unique", "level": "error"}]
    raw = [["1", "a"], ["2", "b"], ["3", "a"], ["4", "c"], ["5", "a"]]
    p, inputs = _check_pipeline(make, rules, raw, schema=schema)
    res = run_result(p, inputs)
    # the second and later occurrences violate the rule, wherever they are in the stream
    assert reject_tuples(res) == [("c", "a.csv", 4, "CHECK_UNIQUE"),
                                  ("c", "a.csv", 6, "CHECK_UNIQUE")]
    assert output(res) == "id,code\n1,a\n2,b\n4,c\n"
    assert counters(res, "c") == (5, 3, 3, 0, 2)


@pytest.mark.reqs("R21")
def test_r21_warn_rules_keep_the_row_and_are_listed(make, csv):
    rules = [{"col": "amount", "rule": "range", "min": 0, "max": 50, "level": "warn"}]
    raw = [["1", "ok", "10"], ["2", "ok", "99"]]
    p, inputs = _check_pipeline(make, rules, raw)
    res = run_result(p, inputs)
    assert res.rejects == []
    assert warning_tuples(res) == [("c", "a.csv", 3, "range")]
    assert output(res) == "id,name,amount\n1,ok,10\n2,ok,99\n"
    assert counters(res, "c") == (2, 2, 2, 0, 0)


@pytest.mark.reqs("R21")
def test_r21_range_boundaries_are_inclusive(make, csv):
    rules = [{"col": "amount", "rule": "range", "min": 10, "max": 20, "level": "error"}]
    raw = [["1", "a", "9"], ["2", "a", "10"], ["3", "a", "20"], ["4", "a", "21"]]
    p, inputs = _check_pipeline(make, rules, raw)
    res = run_result(p, inputs)
    assert reject_tuples(res) == [("c", "a.csv", 2, "CHECK_RANGE"),
                                  ("c", "a.csv", 5, "CHECK_RANGE")]
    assert output(res) == "id,name,amount\n2,a,10\n3,a,20\n"


# ================================================================ R22 reject threshold

LINE_COUNT = 20


def _lines_input(bad: int, total: int = LINE_COUNT) -> str:
    """A CSV file with ``total`` data lines, ``bad`` of which are invalid ``int`` values."""
    lines = ["id"] + ["x"] * bad + [str(i) for i in range(total - bad)]
    return "\n".join(lines) + "\n"


def _threshold_input(bad: int) -> str:
    return _lines_input(bad, LINE_COUNT)


def _threshold_pipeline(make):
    return make(defn(reader("r", "a.csv", SID), writer("w")))


def _equal_rejects() -> int:
    """Reject count whose ratio over ``LINE_COUNT`` lines equals the sampled threshold exactly."""
    return int(Decimal(R.C["reject_ratio"]) * LINE_COUNT)


@pytest.mark.reqs("R22")
def test_r22_exceeding_the_threshold_raises_with_the_result(make):
    bad = _equal_rejects() + 1
    p = _threshold_pipeline(make)
    with pytest.raises(error_class()) as excinfo:
        p.run({"a.csv": _threshold_input(bad)})
    exc = excinfo.value
    assert "TOO_MANY_REJECTS" in codes(exc.issues)
    assert hasattr(exc, "result")
    res = exc.result
    assert len(res.rejects) == bad
    assert all(r.code == "BAD_VALUE" and r.step == "r" for r in res.rejects)
    assert "out.csv" in res.outputs
    assert len(res.report) == 2


@pytest.mark.reqs("R22")
def test_r22_ratio_equal_to_the_threshold_is_allowed(make):
    bad = _equal_rejects()
    p = _threshold_pipeline(make)
    res = p.run({"a.csv": _threshold_input(bad)})
    assert len(res.rejects) == bad
    assert counters(res, "r") == (LINE_COUNT, LINE_COUNT - bad, LINE_COUNT - bad, 0, bad)


@pytest.mark.reqs("R22")
def test_r22_rejects_from_every_reader_count_towards_the_ratio(make):
    bad1, bad2 = _equal_rejects() // 2, _equal_rejects() - _equal_rejects() // 2
    steps = [reader("r1", "a.csv", SID), reader("r2", "b.csv", SID), writer("w", input="r2")]
    p = make(defn(*steps))
    res = p.run({"a.csv": _lines_input(bad1, LINE_COUNT // 2),
                 "b.csv": _lines_input(bad2, LINE_COUNT // 2)})
    assert len(res.rejects) == bad1 + bad2


@pytest.mark.reqs("R22")
def test_r22_the_denominator_is_every_input_data_line(make):
    # ``max_reject_ratio`` compares rejects with the input lines, not with the output rows of the
    # last step: a filter that drops most rows must not make an equal ratio look worse.
    bad = _equal_rejects()
    steps = [reader("r", "a.csv", SID), step("f", "filter", where={"col": "id", "op": ">", "value": 9}),
             writer("w")]
    p = make(defn(*steps))
    res = p.run({"a.csv": _threshold_input(bad)})
    assert counters(res, "r")[0] == LINE_COUNT
    assert counters(res, "f")[0] == LINE_COUNT - bad
    assert counters(res, "f")[1] == LINE_COUNT - bad - 10


@pytest.mark.reqs("R22")
def test_r22_no_input_lines_never_divides_by_zero(make):
    p = _threshold_pipeline(make)
    res = p.run({"a.csv": "id\n"})
    assert res.rejects == []
    assert res.report[0].rows_in == 0


# ================================================================ R23 quality report

@pytest.mark.reqs("R23")
def test_r23_quality_maps_steps_to_reject_codes(make, csv):
    text = "id\n1\nx\n2\ny\n"
    res = _run(make, [reader("r", "a.csv", SID), writer("w")], {"a.csv": text})
    assert quality(res) == {"r": {"BAD_VALUE": 2}, "w": {}}
    assert res.quality_total == {"BAD_VALUE": 2}
    assert sum(res.quality_total.values()) == len(res.rejects)


@pytest.mark.reqs("R23")
def test_r23_quality_counts_each_code_separately(make, csv):
    text = "id\n1\nx\n1,2\n"
    res = _run(make, [reader("r", "a.csv", SID), writer("w")], {"a.csv": text})
    assert quality(res, "r") == {"BAD_VALUE": 1, "BAD_ROW": 1}
    assert res.quality_total == {"BAD_VALUE": 1, "BAD_ROW": 1}


@pytest.mark.reqs("R23")
def test_r23_steps_without_rejects_have_an_empty_dict(make, csv):
    res = _run(make, [reader("r", "a.csv", SID), writer("w")], {"a.csv": csv([["1"]], ["id"])})
    assert quality(res) == {"r": {}, "w": {}}
    assert res.quality_total == {}


@pytest.mark.reqs("R23")
def test_r23_quality_total_sums_over_the_run(make, csv):
    steps = [reader("r1", "a.csv", SID), reader("r2", "b.csv", SID), writer("w", input="r2")]
    res = run_result(make(defn(*steps)), {"a.csv": "id\nx\n", "b.csv": "id\ny\n"})
    assert quality(res) == {"r1": {"BAD_VALUE": 1}, "r2": {"BAD_VALUE": 1}, "w": {}}
    assert res.quality_total == {"BAD_VALUE": 2}


@pytest.mark.reqs("R23")
def test_r23_an_empty_pipeline_has_an_empty_quality_report(make):
    res = _run(make, [], {})
    assert res.quality == {} and res.quality_total == {}


# ================================================================ R24 CSV output options

S24 = {"id": "int", "name": "str", "d": "decimal", "ts": "timestamp"}
RAW24 = [["1", "a", "1.50", "2024-01-01T00:00:00Z"],
         ["2", "x;y", "2.000", "2024-01-02T03:04:05Z"]]


def _csv_options_pipeline(make, raw=RAW24, schema=None, **params):
    schema = schema or S24
    steps = [reader("r", "a.csv", schema), writer("w", **params)]
    return make(defn(*steps)), {"a.csv": R.csv(raw, list(schema))}


def _csv_expected(raw, schema, **params):
    rows = _typed(schema, raw)
    return R.csv([[row[c] for c in schema] for row in rows], list(schema), **params)


@pytest.mark.reqs("R24")
def test_r24_quoting_all_quotes_the_header_and_every_field(make, csv):
    p, inputs = _csv_options_pipeline(make, quoting="all")
    res = run_result(p, inputs)
    assert output(res) == _csv_expected(RAW24, S24, quoting="all")
    assert output(res).splitlines()[0] == '"id","name","d","ts"'
    assert output(res).splitlines()[1].startswith('"1","a","1.50"')


@pytest.mark.reqs("R24")
def test_r24_delimiter_changes_the_separator_and_the_quoting(make, csv):
    p, inputs = _csv_options_pipeline(make, delimiter=";")
    res = run_result(p, inputs)
    assert output(res) == _csv_expected(RAW24, S24, delim=";")
    assert 'x;y' in output(res) and '"x;y"' in output(res)
    assert output(res).splitlines()[1].startswith("1;a;1.50;2024-01-01T00:00:00Z")


@pytest.mark.reqs("R24")
def test_r24_null_option_is_written_for_null_values(make, csv):
    raw = [["1", "", "1.50", "2024-01-01T00:00:00Z"]]
    p, inputs = _csv_options_pipeline(make, raw=raw, null="NULL")
    res = run_result(p, inputs)
    assert output(res) == _csv_expected(raw, S24, null="NULL")
    assert output(res).splitlines()[1].startswith("1,NULL,1.50")


@pytest.mark.reqs("R24")
def test_r24_decimal_separator_replaces_the_point(make, csv):
    p, inputs = _csv_options_pipeline(make, decimal_sep=",")
    res = run_result(p, inputs)
    assert output(res) == _csv_expected(RAW24, S24, decimal_sep=",")
    # the decimal comma contains the separator, so minimal quoting kicks in
    assert '"1,50"' in output(res) and '"2,000"' in output(res)


@pytest.mark.reqs("R24")
def test_r24_default_options_are_minimal_rfc4180(make, csv):
    p, inputs = _csv_options_pipeline(make)
    res = run_result(p, inputs)
    assert output(res) == _csv_expected(RAW24, S24)
    assert output(res).splitlines()[0] == "id,name,d,ts"
    assert output(res).splitlines()[1] == "1,a,1.50,2024-01-01T00:00:00Z"


@pytest.mark.reqs("R24", "R05")
def test_r24_date_format_applies_to_date_columns(make, csv):
    day = datetime.date(2024, 3, 7)
    schema = {"d": {"type": "date", "format": R.C["date_format"]}}
    raw = [[R.date_text(day)]]
    p, inputs = _csv_options_pipeline(make, raw=raw, schema=schema, date_format="YYYYMMDD")
    res = run_result(p, inputs)
    assert output(res) == _csv_expected(raw, schema, date_format="YYYYMMDD")
    assert output(res).splitlines()[1] == "20240307"
    # the default is YYYY-MM-DD
    p, inputs = _csv_options_pipeline(make, raw=raw, schema=schema)
    res = run_result(p, inputs)
    assert output(res).splitlines()[1] == "2024-03-07"


# ================================================================ R25 JSON Lines output

S25 = {"id": "int", "d": "decimal", "ts": "timestamp", "name": "str"}
RAW25 = [["1", "1.50", "2024-01-01T00:00:00Z", "a"],
         ["2", "2.000", "2024-01-02T00:00:00+02:00", ""]]


def _jsonl_pipeline(make, raw=RAW25, schema=None, **params):
    schema = schema or S25
    steps = [reader("r", "a.csv", schema), step("j", "write_jsonl", path="out.jsonl", **params)]
    return make(defn(*steps)), {"a.csv": R.csv(raw, list(schema))}


@pytest.mark.reqs("R25")
def test_r25_types_null_timestamps_and_compact_separators(make, csv):
    p, inputs = _jsonl_pipeline(make)
    res = run_result(p, inputs)
    assert output(res, "out.jsonl") == (
        '{"id":1,"d":"1.50","ts":"2024-01-01T00:00:00Z","name":"a"}\n'
        '{"id":2,"d":"2.000","ts":"2024-01-01T22:00:00Z","name":null}\n')


@pytest.mark.reqs("R25")
def test_r25_columns_choose_and_order_the_keys(make, csv):
    p, inputs = _jsonl_pipeline(make, columns=["name", "id"])
    res = run_result(p, inputs)
    lines = output(res, "out.jsonl").splitlines()
    assert lines[0] == '{"name":"a","id":1}'
    assert lines[1] == '{"name":null,"id":2}'


@pytest.mark.reqs("R25")
def test_r25_nest_turns_dotted_columns_into_objects(make, csv):
    schema = {"a.b": "int", "a.c": "str"}
    raw = [["1", "x"]]
    p, inputs = _jsonl_pipeline(make, raw=raw, schema=schema, nest=True)
    res = run_result(p, inputs)
    assert output(res, "out.jsonl") == '{"a":{"b":1,"c":"x"}}\n'
    p, inputs = _jsonl_pipeline(make, raw=raw, schema=schema)
    res = run_result(p, inputs)
    assert output(res, "out.jsonl") == '{"a.b":1,"a.c":"x"}\n'


@pytest.mark.reqs("R25")
def test_r25_an_empty_stream_writes_an_empty_file(make, csv):
    p, inputs = _jsonl_pipeline(make, raw=[])
    res = run_result(p, inputs)
    assert output(res, "out.jsonl") == ""


# ================================================================ R26 partitioned output

S26 = {"region": "str", "ts": "timestamp", "amount": "int"}
RAW26 = [["b", "2024-01-01T00:00:00Z", "1"],
         ["a", "2024-01-02T00:00:00Z", "2"],
         ["a", "2024-01-03T00:00:00Z", "3"]]


def _partition_pipeline(make, raw=RAW26, schema=None, op="write_csv", path="out/data.csv",
                        partition_by="region", **params):
    schema = schema or S26
    steps = [reader("r", "a.csv", schema),
             step("w", op, path=path, partition_by=partition_by, **params)]
    return make(defn(*steps)), {"a.csv": R.csv(raw, list(schema))}


@pytest.mark.reqs("R26")
def test_r26_partitions_have_their_own_path_and_drop_the_partition_column(make, csv):
    p, inputs = _partition_pipeline(make)
    res = run_result(p, inputs)
    assert list(res.outputs) == ["out/region=a/part.csv", "out/region=b/part.csv"]
    assert output(res, "out/region=a/part.csv") == (
        "ts,amount\n2024-01-02T00:00:00Z,2\n2024-01-03T00:00:00Z,3\n")
    assert output(res, "out/region=b/part.csv") == "ts,amount\n2024-01-01T00:00:00Z,1\n"


@pytest.mark.reqs("R26")
def test_r26_timestamp_partition_uses_the_utc_date(make, csv):
    raw = [["a", "2024-01-01T23:30:00-02:00", "1"]]
    p, inputs = _partition_pipeline(make, raw=raw, partition_by="ts")
    res = run_result(p, inputs)
    assert list(res.outputs) == ["out/ts=2024-01-02/part.csv"]
    assert output(res, "out/ts=2024-01-02/part.csv") == "region,amount\na,1\n"


@pytest.mark.reqs("R26")
def test_r26_distinct_values_are_written_in_ascending_order(make, csv):
    raw = [["c", "2024-01-01T00:00:00Z", "1"], ["a", "2024-01-02T00:00:00Z", "2"],
           ["b", "2024-01-03T00:00:00Z", "3"]]
    p, inputs = _partition_pipeline(make, raw=raw)
    res = run_result(p, inputs)
    assert list(res.outputs) == ["out/region=a/part.csv", "out/region=b/part.csv",
                                 "out/region=c/part.csv"]


@pytest.mark.reqs("R26")
def test_r26_null_partition_value_uses_the_placeholder(make, csv):
    raw = [["", "2024-01-01T00:00:00Z", "1"], ["a", "2024-01-02T00:00:00Z", "2"]]
    p, inputs = _partition_pipeline(make, raw=raw)
    res = run_result(p, inputs)
    assert list(res.outputs) == ["out/region=a/part.csv", "out/region=__null__/part.csv"]
    assert output(res, "out/region=__null__/part.csv") == "ts,amount\n2024-01-01T00:00:00Z,1\n"


# ================================================================ R27 top-N summary

S27 = {"g": "str", "v": "int", "name": "str"}


def _top_pipeline(make, raw, **params):
    steps = [reader("r", "a.csv", S27), step("t", "top", **params), writer("w")]
    return make(defn(*steps)), {"a.csv": R.csv(raw, list(S27))}


def _top_expected(rows, columns=None):
    return R.csv_dicts(rows, columns or list(S27))


@pytest.mark.reqs("R27")
def test_r27_default_n_and_descending_order_come_from_the_task(make, csv):
    values = [10, 30, 20, 50, 40, 60]
    raw = [["a", str(v), f"r{v}"] for v in values]
    n = R.C["top_n"]
    p, inputs = _top_pipeline(make, raw, by="v")
    res = run_result(p, inputs)
    expected = [{"g": "a", "v": v, "name": f"r{v}"} for v in sorted(values, reverse=True)[:n]]
    assert output(res) == _top_expected(expected)
    assert [ln.split(",")[1] for ln in output(res).splitlines()[1:]] == \
        [str(v) for v in sorted(values, reverse=True)[:n]]


@pytest.mark.reqs("R27")
def test_r27_ties_at_the_boundary_follow_input_order(make, csv):
    raw = [["a", "10", "first"], ["a", "10", "second"], ["a", "10", "third"]]
    p, inputs = _top_pipeline(make, raw, by="v", n=2)
    res = run_result(p, inputs)
    assert output(res) == "g,v,name\na,10,first\na,10,second\n"


@pytest.mark.reqs("R27")
def test_r27_null_by_values_are_filtered(make, csv):
    raw = [["a", "10", "low"], ["a", "", "nan"], ["a", "30", "high"]]
    p, inputs = _top_pipeline(make, raw, by="v", n=2)
    res = run_result(p, inputs)
    assert output(res) == "g,v,name\na,30,high\na,10,low\n"
    assert counters(res, "t") == (3, 2, 2, 1, 0)
    assert res.rejects == []


@pytest.mark.reqs("R27")
def test_r27_rows_used_equals_rows_out(make, csv):
    raw = [["a", "1", "a"], ["b", "5", "b"], ["c", "3", "c"], ["d", "2", "d"], ["e", "4", "e"]]
    p, inputs = _top_pipeline(make, raw, by="v", n=2)
    res = run_result(p, inputs)
    assert counters(res, "t") == (5, 2, 2, 3, 0)


@pytest.mark.reqs("R27")
def test_r27_ascending_when_desc_is_false(make, csv):
    raw = [["a", "30", "high"], ["a", "10", "low"], ["a", "20", "mid"]]
    p, inputs = _top_pipeline(make, raw, by="v", n=2, desc=False)
    res = run_result(p, inputs)
    assert output(res) == "g,v,name\na,10,low\na,20,mid\n"


@pytest.mark.reqs("R27")
def test_r27_top_n_per_group_with_groups_ascending(make, csv):
    raw = [["a", "5", "a5"], ["b", "9", "b9"], ["a", "3", "a3"], ["b", "1", "b1"]]
    p, inputs = _top_pipeline(make, raw, by="v", n=1, group="g")
    res = run_result(p, inputs)
    assert output(res) == "g,v,name\na,5,a5\nb,9,b9\n"
    assert counters(res, "t") == (4, 2, 2, 2, 0)


@pytest.mark.reqs("R27")
def test_r27_n_larger_than_the_stream_keeps_every_row(make, csv):
    raw = [["a", "1", "one"], ["a", "3", "three"], ["a", "2", "two"]]
    p, inputs = _top_pipeline(make, raw, by="v", n=10)
    res = run_result(p, inputs)
    assert output(res) == "g,v,name\na,3,three\na,2,two\na,1,one\n"
    assert counters(res, "t") == (3, 3, 3, 0, 0)


# ================================================================ R28 incremental runs

S28 = {"ts": "timestamp", "v": "int"}


def _incremental_pipeline(make, state, **params):
    steps = [reader("r", "a.csv", S28, incremental={"column": "ts"}, **params), writer("w")]
    return make(defn(*steps), state), steps


@pytest.mark.reqs("R28")
def test_r28_first_run_emits_every_row(make, csv):
    state = {}
    raw = [["2024-01-01T00:00:00Z", "1"], ["2024-01-01T02:00:00Z", "2"],
           ["2024-01-01T03:00:00Z", "3"]]
    p, _ = _incremental_pipeline(make, state)
    res = run_result(p, {"a.csv": R.csv(raw, list(S28))})
    assert counters(res, "r") == (3, 3, 3, 0, 0)
    assert len(output(res).splitlines()) == 4


@pytest.mark.reqs("R28")
def test_r28_second_run_keeps_only_rows_above_the_watermark(make, csv):
    state = {}
    raw = [["2024-01-01T00:00:00Z", "1"], ["2024-01-01T02:00:00Z", "2"],
           ["2024-01-01T03:00:00Z", "3"]]
    text = R.csv(raw, list(S28))
    _incremental_pipeline(make, state)[0].run({"a.csv": text})
    p, _ = _incremental_pipeline(make, state)
    res = run_result(p, {"a.csv": text})
    assert counters(res, "r") == (3, 0, 0, 3, 0)
    assert output(res) == "ts,v\n"


@pytest.mark.reqs("R28")
def test_r28_watermark_is_the_maximum_not_the_last_row(make, csv):
    state = {}
    first = [["2024-01-01T03:00:00Z", "1"], ["2024-01-01T01:00:00Z", "2"],
             ["2024-01-01T02:00:00Z", "3"]]
    _incremental_pipeline(make, state)[0].run({"a.csv": R.csv(first, list(S28))})
    p, _ = _incremental_pipeline(make, state)
    res = run_result(p, {"a.csv": R.csv([["2024-01-01T02:30:00Z", "4"]], list(S28))})
    assert counters(res, "r") == (1, 0, 0, 1, 0)


@pytest.mark.reqs("R28")
def test_r28_new_rows_above_the_watermark_are_emitted(make, csv):
    state = {}
    first = [["2024-01-01T01:00:00Z", "1"], ["2024-01-01T02:00:00Z", "2"]]
    _incremental_pipeline(make, state)[0].run({"a.csv": R.csv(first, list(S28))})
    second = first + [["2024-01-01T04:00:00Z", "4"]]
    p, _ = _incremental_pipeline(make, state)
    res = run_result(p, {"a.csv": R.csv(second, list(S28))})
    assert counters(res, "r") == (3, 1, 1, 2, 0)
    assert output(res) == "ts,v\n2024-01-01T04:00:00Z,4\n"


@pytest.mark.reqs("R28")
def test_r28_watermarks_are_stored_per_step(make, csv):
    state = {}
    steps = [reader("r1", "a.csv", S28, incremental={"column": "ts"}),
             reader("r2", "b.csv", S28, incremental={"column": "ts"}),
             writer("w1", input="r1"), writer("w2", input="r2")]
    a1 = [["2024-01-01T01:00:00Z", "1"]]
    b1 = [["2024-01-01T01:00:00Z", "1"]]
    make(defn(*steps), state).run({"a.csv": R.csv(a1, list(S28)), "b.csv": R.csv(b1, list(S28))})
    a2 = a1 + [["2024-01-01T02:00:00Z", "2"]]
    res = run_result(make(defn(*steps), state),
                     {"a.csv": R.csv(a2, list(S28)), "b.csv": R.csv(b1, list(S28))})
    assert counters(res, "r1") == (2, 1, 1, 1, 0)          # new row
    assert counters(res, "r2") == (1, 0, 0, 1, 0)          # unchanged file, no new rows


@pytest.mark.reqs("R28")
def test_r28_the_state_store_is_updated(make, csv):
    state = {}
    p, _ = _incremental_pipeline(make, state)
    p.run({"a.csv": R.csv([["2024-01-01T01:00:00Z", "1"]], list(S28))})
    assert state, "the engine must store the watermark in the given state"


@pytest.mark.reqs("R28")
def test_r28_state_is_unchanged_when_run_raises(make, csv):
    # A first successful run stores a watermark; a later run that raises ``MISSING_INPUT`` must leave
    # the whole store exactly as it was, including a new row of the reader that did succeed.
    state = {}
    steps = [reader("r1", "a.csv", S28, incremental={"column": "ts"}),
             reader("r2", "b.csv", S28, incremental={"column": "ts"}),
             writer("w1", input="r1"), writer("w2", input="r2")]
    p = make(defn(*steps), state)
    p.run({"a.csv": R.csv([["2024-01-01T01:00:00Z", "1"]], list(S28)),
           "b.csv": R.csv([["2024-01-01T01:00:00Z", "1"]], list(S28))})
    before = dict(state)
    assert before, "the engine must store the watermark in the given state"
    with pytest.raises(error_class()) as excinfo:
        make(defn(*steps), state).run({"a.csv": R.csv([["2024-01-01T05:00:00Z", "2"]], list(S28))})
    assert "MISSING_INPUT" in codes(excinfo.value.issues)
    assert state == before
    p = make(defn(*steps), state)
    res = run_result(p, {"a.csv": R.csv([["2024-01-01T05:00:00Z", "2"]], list(S28)),
                         "b.csv": R.csv([["2024-01-01T01:00:00Z", "1"]], list(S28))})
    # the discarded run did not advance the watermark of r1: the 05:00 row is still new data
    assert counters(res, "r1") == (1, 1, 1, 0, 0)


@pytest.mark.reqs("R28", "R22")
def test_r28_state_is_unchanged_when_too_many_rejects_raises(make, csv):
    state = {}
    p, _ = _incremental_pipeline(make, state)
    p.run({"a.csv": R.csv([["2024-01-01T01:00:00Z", "1"]], list(S28))})
    before = dict(state)
    # two rejects over three data lines exceed every sampled threshold, and the one valid row is above
    # the watermark: the watermark update must be rolled back together with the raise.
    text = "ts,v\nx,9\ny,8\n2024-01-01T05:00:00Z,2\n"
    with pytest.raises(error_class()) as excinfo:
        make(defn(reader("r", "a.csv", S28, incremental={"column": "ts"}), writer("w")), state).run(
            {"a.csv": text})
    assert "TOO_MANY_REJECTS" in codes(excinfo.value.issues)
    assert len(excinfo.value.result.rejects) == 2
    assert state == before
    res = run_result(make(defn(reader("r", "a.csv", S28, incremental={"column": "ts"}), writer("w")), state),
                     {"a.csv": R.csv([["2024-01-01T05:00:00Z", "2"]], list(S28))})
    assert counters(res, "r") == (1, 1, 1, 0, 0)


# ================================================================ R29 idempotent outputs

S29 = {"id": "int", "name": "str"}


def _merge_pipeline(make, existing, incoming):
    steps = [reader("r", "a.csv", S29),
             step("w", "write_csv", path="out.csv", mode="merge", key=["id"])]
    inputs = {"a.csv": R.csv(incoming, list(S29))}
    if existing is not None:
        inputs["out.csv"] = R.csv(existing, list(S29))
    return make(defn(*steps)), inputs


@pytest.mark.reqs("R29")
def test_r29_merge_replaces_existing_rows_in_place(make, csv):
    existing = [["1", "a"], ["2", "b"], ["3", "c"]]
    incoming = [["2", "B"], ["4", "d"]]
    p, inputs = _merge_pipeline(make, existing, incoming)
    res = run_result(p, inputs)
    assert output(res) == "id,name\n1,a\n2,B\n3,c\n4,d\n"


@pytest.mark.reqs("R29")
def test_r29_merge_appends_new_rows_in_input_order(make, csv):
    existing = [["1", "a"]]
    incoming = [["3", "c"], ["2", "b"]]
    p, inputs = _merge_pipeline(make, existing, incoming)
    res = run_result(p, inputs)
    assert output(res) == "id,name\n1,a\n3,c\n2,b\n"


@pytest.mark.reqs("R29")
def test_r29_merge_keeps_rows_whose_key_is_not_in_the_input(make, csv):
    existing = [["1", "a"], ["2", "b"], ["3", "c"]]
    incoming = [["2", "B"]]
    p, inputs = _merge_pipeline(make, existing, incoming)
    res = run_result(p, inputs)
    assert output(res) == "id,name\n1,a\n2,B\n3,c\n"


@pytest.mark.reqs("R29")
def test_r29_merge_run_twice_leaves_the_output_unchanged(make, csv):
    existing = [["1", "a"], ["2", "b"]]
    incoming = [["2", "B"], ["3", "c"]]
    first = run_result(*_merge_pipeline(make, existing, incoming))
    second = run_result(*_merge_pipeline(make, existing, incoming))
    assert first.outputs == second.outputs
    assert output(first) == "id,name\n1,a\n2,B\n3,c\n"


@pytest.mark.reqs("R29")
def test_r29_the_same_pipeline_twice_gives_identical_outputs(make, csv):
    steps = [reader("r", "a.csv", S29), step("d", "dedupe", key=["id"], keep="first"), writer("w")]
    definition = defn(*steps)
    inputs = {"a.csv": R.csv([["1", "a"], ["1", "b"], ["2", "c"]], list(S29))}
    first = run_result(make(definition), inputs)
    second = run_result(make(definition), inputs)
    assert first.outputs == second.outputs
    assert [(r.step, r.rows_in, r.rows_out) for r in first.report] == \
        [(r.step, r.rows_in, r.rows_out) for r in second.report]


# ================================================================ R30 late data

def _grace_delta() -> datetime.timedelta:
    text = R.C["grace"]
    value, unit = int(text[:-1]), text[-1]
    units = {"m": "minutes", "h": "hours", "d": "days"}
    return datetime.timedelta(**{units[unit]: value})


BASE = datetime.datetime(2024, 5, 10, 12, 0, 0, tzinfo=UTC)


def _stamp(delta: datetime.timedelta) -> str:
    return R.fmt_ts(BASE + delta)


def _late_pipeline(make, state):
    steps = [reader("r", "a.csv", S28, incremental={"column": "ts"}, grace=R.C["grace"]),
             writer("w")]
    return make(defn(*steps), state)


@pytest.mark.reqs("R30")
def test_r30_grace_reemits_rows_inside_the_window(make, csv):
    state = {}
    g = _grace_delta()
    first = [[_stamp(datetime.timedelta(0)), "1"], [_stamp(4 * g), "2"]]
    _late_pipeline(make, state).run({"a.csv": R.csv(first, list(S28))})
    second = [[_stamp(datetime.timedelta(0)), "1"], [_stamp(3.5 * g), "9"],
              [_stamp(4 * g), "2"]]
    res = run_result(_late_pipeline(make, state), {"a.csv": R.csv(second, list(S28))})
    # 03:30 and 04:00 (the watermark) are re-processed; 00:00 stays filtered
    assert counters(res, "r") == (3, 2, 2, 1, 0)
    assert output(res) == f"ts,v\n{_stamp(3.5 * g)},9\n{_stamp(4 * g)},2\n"


@pytest.mark.reqs("R30")
def test_r30_the_grace_boundary_is_exclusive(make, csv):
    state = {}
    g = _grace_delta()
    _late_pipeline(make, state).run({"a.csv": R.csv([[_stamp(4 * g), "2"]], list(S28))})
    second = [[_stamp(3 * g), "1"], [_stamp(3 * g + datetime.timedelta(seconds=1)), "2"]]
    res = run_result(_late_pipeline(make, state), {"a.csv": R.csv(second, list(S28))})
    assert counters(res, "r") == (2, 1, 1, 1, 0)
    assert output(res) == f"ts,v\n{_stamp(3 * g + datetime.timedelta(seconds=1))},2\n"


@pytest.mark.reqs("R30")
def test_r30_rows_above_the_watermark_are_new_data(make, csv):
    state = {}
    g = _grace_delta()
    _late_pipeline(make, state).run({"a.csv": R.csv([[_stamp(datetime.timedelta(0)), "1"]], list(S28))})
    res = run_result(_late_pipeline(make, state),
                     {"a.csv": R.csv([[_stamp(g), "2"]], list(S28))})
    assert counters(res, "r") == (1, 1, 1, 0, 0)


@pytest.mark.reqs("R30")
def test_r30_grace_with_a_merge_writer_corrects_an_earlier_output(make, csv):
    state = {}
    g = _grace_delta()
    steps = [reader("r", "a.csv", S28, incremental={"column": "ts"}, grace=R.C["grace"]),
             step("w", "write_csv", path="out.csv", mode="merge", key=["ts"])]
    definition = defn(*steps)
    first = [[_stamp(g * -2), "1"], [_stamp(datetime.timedelta(0)), "2"]]
    res1 = run_result(make(definition, state),
                      {"a.csv": R.csv(first, list(S28)), "out.csv": "ts,v\n"})
    second = [[_stamp(g * -2), "1"], [_stamp(datetime.timedelta(0)), "3"]]
    res2 = run_result(make(definition, state),
                      {"a.csv": R.csv(second, list(S28)), "out.csv": res1.outputs["out.csv"]})
    assert output(res2) == f"ts,v\n{_stamp(g * -2)},1\n{_stamp(datetime.timedelta(0))},3\n"


@pytest.mark.reqs("R30")
def test_r30_the_watermark_advances_to_the_new_maximum(make, csv):
    state = {}
    g = _grace_delta()
    _late_pipeline(make, state).run({"a.csv": R.csv([[_stamp(datetime.timedelta(0)), "1"]], list(S28))})
    run_result(_late_pipeline(make, state),
               {"a.csv": R.csv([[_stamp(10 * g), "2"]], list(S28))})
    res = run_result(_late_pipeline(make, state),
                     {"a.csv": R.csv([[_stamp(5 * g), "3"]], list(S28))})
    # 05:00 would be inside the grace window of the first watermark but is below the second
    assert counters(res, "r") == (1, 0, 0, 1, 0)


# ================================================================ R31 explain

@pytest.mark.reqs("R31")
def test_r31_one_plan_step_per_step_in_execution_order(make):
    p = make(defn(reader("r", "a.csv", SID),
                  step("f", "filter", where={"col": "id", "op": ">", "value": 1}),
                  writer("w")))
    plan = p.explain()
    assert [s.step for s in plan] == ["r", "f", "w"]
    assert [s.op for s in plan] == ["read_csv", "filter", "write_csv"]
    assert [list(s.inputs) for s in plan] == [[], ["r"], ["f"]]


@pytest.mark.reqs("R31")
def test_r31_reader_columns_are_the_schema_in_order(make):
    p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}), writer("w")))
    plan = p.explain()
    assert list(plan[0].columns) == [("id", "int"), ("name", "str")]
    assert list(plan[1].columns) == [("id", "int"), ("name", "str")]


@pytest.mark.reqs("R31")
def test_r31_columns_after_select_and_rename(make):
    p = make(defn(reader("r", "a.csv", SID),
                  step("s", "select", columns=["id"], rename={"id": "num"}), writer("w")))
    plan = p.explain()
    assert list(plan[1].columns) == [("num", "int")]


@pytest.mark.reqs("R31", "R12", "R13", "R27")
def test_r31_columns_after_window_dedupe_and_top(make):
    fns = {"rn": {"fn": "row_number"}, "s": {"fn": "running_sum", "col": "v"}}
    p = make(defn(reader("r", "a.csv", {"g": "str", "v": "int"}),
                  step("win", "window", partition=["g"], order=[["v", "asc"]], fns=fns),
                  step("d", "dedupe", key=["g"], keep="first"),
                  step("t", "top", by="v", n=1),
                  writer("w")))
    plan = {s.step: list(s.columns) for s in p.explain()}
    base = [("g", "str"), ("v", "int")]
    assert plan["win"] == base + [("rn", "int"), ("s", "int")]
    assert plan["d"] == plan["win"]
    assert plan["t"] == plan["win"]


@pytest.mark.reqs("R31", "R15", "R16")
def test_r31_columns_after_bucket_and_convert(make):
    rates = {"currency": "str", "valid_from": "timestamp", "rate": "decimal"}
    p = make(defn(reader("r", "a.csv", {"ts": "timestamp", "amount": "decimal",
                                       "currency": "str"}),
                  reader("rt", "rates.csv", rates),
                  step("b", "bucket", input="r", ts="ts", size=R.C["bucket_size"]),
                  step("cv", "convert", input="b", amount="amount", currency="currency", at="ts",
                       rates="rt", target=R.C["target_currency"]),
                  writer("w")))
    plan = {s.step: list(s.columns) for s in p.explain()}
    assert plan["b"] == [("ts", "timestamp"), ("amount", "decimal"), ("currency", "str"),
                         ("bucket_start", "timestamp")]
    assert plan["cv"] == plan["b"] + [(f"amount_{R.C['target_currency'].lower()}", "decimal")]


@pytest.mark.reqs("R31", "R19", "R20")
def test_r31_columns_after_lookup_split_and_explode(make):
    table = {"from": "str", "to": "int"}
    p = make(defn(reader("t", "t.csv", table),
                  reader("r", "a.csv", {"id": "int", "tags": "str"}),
                  step("l", "lookup", input="r", table="t", column="tags", output="code"),
                  step("s", "split", input="l", column="tags", sep=",", into=["p1", "p2"]),
                  step("e", "explode", input="s", column="tags", sep=";"),
                  writer("w")))
    plan = {s.step: list(s.columns) for s in p.explain()}
    assert plan["l"] == [("id", "int"), ("tags", "str"), ("code", "int")]
    assert plan["s"] == plan["l"] + [("p1", "str"), ("p2", "str")]
    assert plan["e"] == plan["s"]


@pytest.mark.reqs("R31")
def test_r31_issues_make_explain_raise_a_pipeline_error(make):
    p = make(defn(reader("r", "a.csv", SID), {"id": "x", "op": "frobnicate"}))
    with pytest.raises(error_class()) as excinfo:
        p.explain()
    assert has_code(excinfo.value.issues, "BAD_STEP")
    assert codes(excinfo.value.issues) == codes(p.validate())


@pytest.mark.reqs("R31")
def test_r31_explain_does_not_read_inputs(make):
    p = make(defn(reader("r", "missing.csv", SID), writer("w")))
    plan = p.explain()          # no inputs were given to the pipeline at all
    assert [s.step for s in plan] == ["r", "w"]


# ================================================================ R32 dependency order

@pytest.mark.reqs("R32")
def test_r32_steps_run_in_topological_order(make, csv):
    steps = [writer("w", input="f"),
             step("f", "filter", where={"col": "id", "op": ">", "value": 1}, input="r"),
             reader("r", "a.csv", SID)]
    res = _run(make, steps, {"a.csv": csv([["1"], ["2"], ["3"]], ["id"])})
    assert [r.step for r in res.report] == ["r", "f", "w"]
    assert output(res) == "id\n2\n3\n"


@pytest.mark.reqs("R32")
def test_r32_ready_steps_run_in_list_order(make, csv):
    steps = [writer("w1", input="r1"), reader("r1", "a.csv", SID),
             writer("w2", path="other.csv", input="r2"), reader("r2", "b.csv", SID)]
    res = _run(make, steps, {"a.csv": csv([["1"]], ["id"]), "b.csv": csv([["2"]], ["id"])})
    assert [r.step for r in res.report] == ["r1", "w1", "r2", "w2"]


@pytest.mark.reqs("R32")
def test_r32_a_cycle_names_the_steps_in_list_order(make):
    p = make(defn(step("s1", "select", columns=["id"], input="s2"),
                  step("s2", "select", columns=["id"], input="s1"),
                  reader("r", "a.csv", SID)))
    found = issue(p.validate(), "CYCLE")
    assert "s1" in found.message and "s2" in found.message
    assert found.message.index("s1") < found.message.index("s2")


@pytest.mark.reqs("R32", "R11")
def test_r32_a_cycle_through_a_right_reference(make):
    p = make(defn(reader("l", "l.csv", SID),
                  step("j", "join", input="l", right="c", on=[["id", "id"]], how="inner"),
                  step("c", "compute", input="j", columns={"n": {"col": "id"}})))
    assert has_code(p.validate(), "CYCLE")


@pytest.mark.reqs("R32")
def test_r32_default_input_is_the_previous_listed_step(make, csv):
    steps = [reader("r1", "a.csv", SID), writer("w"), reader("r2", "b.csv", SID)]
    res = _run(make, steps, {"a.csv": csv([["7"]], ["id"]), "b.csv": csv([["8"]], ["id"])})
    assert [r.step for r in res.report] == ["r1", "w", "r2"]
    assert output(res) == "id\n7\n"


# ================================================================ remaining coupling edges

@pytest.mark.reqs("R21", "R22")
def test_edge_r21_r22_check_rejects_count_towards_the_threshold(make):
    bad = _equal_rejects() + 1
    rules = [{"col": "id", "rule": "range", "min": 0, "max": 0, "level": "error"}]
    steps = [reader("r", "a.csv", SID), step("c", "check", rules=rules), writer("w")]
    p = make(defn(*steps))
    text = "id\n" + "\n".join(["1"] * bad + ["0"] * (LINE_COUNT - bad)) + "\n"
    with pytest.raises(error_class()) as excinfo:
        p.run({"a.csv": text})
    assert "TOO_MANY_REJECTS" in codes(excinfo.value.issues)
    assert reject_codes(excinfo.value.result, "c") == ["CHECK_RANGE"] * bad


@pytest.mark.reqs("R21", "R23")
def test_edge_r21_r23_check_codes_appear_in_the_quality_report(make, csv):
    rules = [{"col": "amount", "rule": "range", "min": 0, "max": 50, "level": "error"}]
    raw = [["1", "a", "10"], ["2", "a", "99"], ["3", "a", "100"]]
    p, inputs = _check_pipeline(make, rules, raw)
    res = run_result(p, inputs)
    assert quality(res, "c") == {"CHECK_RANGE": 2}
    assert res.quality_total == {"CHECK_RANGE": 2}


@pytest.mark.reqs("R22", "R23")
def test_edge_r22_r23_the_threshold_result_carries_quality(make):
    bad = _equal_rejects() + 1
    p = _threshold_pipeline(make)
    with pytest.raises(error_class()) as excinfo:
        p.run({"a.csv": _threshold_input(bad)})
    res = excinfo.value.result
    assert quality(res, "r") == {"BAD_VALUE": bad}
    assert res.quality_total == {"BAD_VALUE": bad}


@pytest.mark.reqs("R07", "R23")
def test_edge_r07_r23_not_allowed_appears_in_the_quality_report(make, csv):
    schema = {"s": {"type": "str", "allowed": ["a"]}}
    res = _run(make, [reader("r", "a.csv", schema), writer("w")],
               {"a.csv": csv([["a"], ["b"]], ["s"])})
    assert quality(res, "r") == {"NOT_ALLOWED": 1}
    assert res.quality_total == {"NOT_ALLOWED": 1}


@pytest.mark.reqs("R08", "R23")
def test_edge_r08_r23_null_key_appears_in_the_quality_report(make, csv):
    res = _run(make, [reader("r", "a.csv", SID, key=["id"]), writer("w")],
               {"a.csv": csv([["1"], [""], ["2"]], ["id"])})
    assert quality(res, "r")["NULL_KEY"] == 1
    assert res.quality_total["NULL_KEY"] == 1


@pytest.mark.reqs("R31", "R06")
def test_edge_r31_r06_explain_reports_columns_filled_by_defaults(make):
    schema = {"id": "int", "name": "str"}
    p = make(defn(reader("r", "a.csv", schema, defaults={"name": "x"}), writer("w")))
    plan = p.explain()
    assert list(plan[0].columns) == [("id", "int"), ("name", "str")]


@pytest.mark.reqs("R31", "R32")
def test_edge_r31_r32_explain_is_in_execution_order(make):
    p = make(defn(writer("w", input="c"), step("c", "compute", input="r",
                                               columns={"n": {"col": "id"}}),
                  reader("r", "a.csv", SID)))
    plan = p.explain()
    assert [s.step for s in plan] == ["r", "c", "w"]
    assert list(plan[1].columns) == [("id", "int"), ("n", "int")]


@pytest.mark.reqs("R24", "R05")
def test_edge_r24_r05_a_written_date_uses_the_date_format(make, csv):
    day = datetime.date(2024, 12, 31)
    schema = {"d": {"type": "date", "format": R.C["date_format"]}}
    p, inputs = _csv_options_pipeline(make, raw=[[R.date_text(day)]], schema=schema,
                                      date_format="DD.MM.YYYY")
    res = run_result(p, inputs)
    assert output(res) == _csv_expected([[R.date_text(day)]], schema, date_format="DD.MM.YYYY")
    assert output(res).splitlines()[1] == "31.12.2024"


@pytest.mark.reqs("R25", "R02")
def test_edge_r25_r02_jsonl_round_trip_with_nesting(make, csv):
    schema = {"a.b": "int"}
    steps = [step("r", "read_jsonl", path="a.jsonl", schema=schema),
             step("w", "write_jsonl", path="out.jsonl", nest=True)]
    res = _run(make, steps, {"a.jsonl": '{"a":{"b":1}}\n{"a":{"b":2}}\n'})
    assert output(res, "out.jsonl") == '{"a":{"b":1}}\n{"a":{"b":2}}\n'


@pytest.mark.reqs("R28", "R30")
def test_edge_r28_r30_grace_extends_the_incremental_reader(make, csv):
    g = _grace_delta()
    plain_state, grace_state = {}, {}
    first = [[_stamp(datetime.timedelta(0)), "1"]]
    steps_plain = [reader("r", "a.csv", S28, incremental={"column": "ts"}), writer("w")]
    steps_grace = [reader("r", "a.csv", S28, incremental={"column": "ts"}, grace=R.C["grace"]),
                   writer("w")]
    run_result(make(defn(*steps_plain), plain_state), {"a.csv": R.csv(first, list(S28))})
    run_result(make(defn(*steps_grace), grace_state), {"a.csv": R.csv(first, list(S28))})
    again = [[_stamp(datetime.timedelta(0)), "2"]]
    plain = run_result(make(defn(*steps_plain), plain_state),
                       {"a.csv": R.csv(again, list(S28))})
    grace = run_result(make(defn(*steps_grace), grace_state),
                       {"a.csv": R.csv(again, list(S28))})
    assert counters(plain, "r") == (1, 0, 0, 1, 0)
    assert counters(grace, "r") == (1, 1, 1, 0, 0)


@pytest.mark.reqs("R29", "R30")
def test_edge_r29_r30_grace_repairs_a_merged_output(make, csv):
    state = {}
    steps = [reader("r", "a.csv", S28, incremental={"column": "ts"}, grace=R.C["grace"]),
             step("w", "write_csv", path="out.csv", mode="merge", key=["ts"])]
    definition = defn(*steps)
    first = run_result(make(definition, state),
                       {"a.csv": R.csv([[_stamp(datetime.timedelta(0)), "1"]], list(S28)),
                        "out.csv": "ts,v\n"})
    second = run_result(make(definition, state),
                        {"a.csv": R.csv([[_stamp(datetime.timedelta(0)), "9"]], list(S28)),
                         "out.csv": first.outputs["out.csv"]})
    assert output(second) == f"ts,v\n{_stamp(datetime.timedelta(0))},9\n"


@pytest.mark.reqs("R29", "R08")
def test_edge_r29_r08_a_keyed_reader_feeds_a_merge_writer(make, csv):
    incoming = [["1", "a"], ["1", "b"], ["2", "c"]]
    existing = [["3", "z"]]
    steps = [reader("r", "a.csv", S29, key=["id"]),
             step("w", "write_csv", path="out.csv", mode="merge", key=["id"])]
    p = make(defn(*steps))
    res = run_result(p, {"a.csv": R.csv(incoming, list(S29)), "out.csv": R.csv(existing, list(S29))})
    kept, _, _, _ = R.key_duplicates(_typed(S29, incoming), ["id"], R.dup_policy)
    expected = _typed(S29, existing) + kept
    assert output(res) == R.csv_dicts(expected, list(S29))


@pytest.mark.reqs("R28", "R29")
def test_edge_r28_r29_an_incremental_merge_run_is_idempotent(make, csv):
    state = {}
    steps = [reader("r", "a.csv", S28, incremental={"column": "ts"}),
             step("w", "write_csv", path="out.csv", mode="merge", key=["ts"])]
    definition = defn(*steps)
    raw = [["2024-01-01T01:00:00Z", "1"], ["2024-01-01T02:00:00Z", "2"]]
    first = run_result(make(definition, state),
                       {"a.csv": R.csv(raw, list(S28)), "out.csv": "ts,v\n"})
    second = run_result(make(definition, state),
                        {"a.csv": R.csv(raw, list(S28)), "out.csv": first.outputs["out.csv"]})
    assert second.outputs == first.outputs


@pytest.mark.reqs("R26", "R24")
def test_edge_r26_r24_partitioned_csv_honours_writer_options(make, csv):
    schema = {"region": "str", "d": "decimal"}
    raw = [["a", "1.50"], ["b", "2.000"]]
    p, inputs = _partition_pipeline(make, raw=raw, schema=schema, quoting="all",
                                    decimal_sep=",", null="NULL")
    res = run_result(p, inputs)
    rows = _typed(schema, raw)
    assert list(res.outputs) == ["out/region=a/part.csv", "out/region=b/part.csv"]
    assert output(res, "out/region=a/part.csv") == \
        R.csv([[rows[0]["d"]]], ["d"], quoting="all", decimal_sep=",")


@pytest.mark.reqs("R26", "R25")
def test_edge_r26_r25_partitioned_jsonl_output(make, csv):
    p, inputs = _partition_pipeline(make, op="write_jsonl", path="out/data.jsonl")
    res = run_result(p, inputs)
    # the partition file of a JSON Lines writer is ``part.jsonl``, not ``part.csv``
    assert list(res.outputs) == ["out/region=a/part.jsonl", "out/region=b/part.jsonl"]
    for text in res.outputs.values():
        assert not text.startswith("ts,"), "a JSON Lines partition has no header"
        for line in text.splitlines():
            record = json.loads(line)
            assert "region" not in record
            assert set(record) == {"ts", "amount"}
