"""R09-R20: computed columns, grouping, joins, window functions, deduplication, pivot/unpivot,
time buckets, currency conversion, SCD2, normalization, lookup, split/explode, plus one test per graph
edge that involves R09-R20 (E8).

Expected values come from ``formulas.Rules`` (the spec text written as formulas) or from literal facts
the spec states.  Reject-expecting runs go through ``oracle.run_result`` because R22 only changes how a
high reject ratio is reported.
"""
import datetime
from decimal import Decimal

import pytest

from oracle import (R, counters, defn, has_code, output, reader, reject_tuples, run_result, step,
                    writer)

UTC = datetime.timezone.utc
NOW = datetime.datetime(2024, 3, 1, 0, 0, 0, tzinfo=UTC)


def _run(make, steps, inputs, state=None):
    return run_result(make(defn(*steps), state), inputs)


def _rows(schema, raw):
    """Typed rows of a CSV input given as raw field lists (the formula side of the reader)."""
    return [{c: R.parse_cell(t, v) for c, t, v in zip(schema, schema.values(), row)} for row in raw]


# ================================================================ R09 computed columns

S09 = {"id": "int", "name": "str"}


@pytest.mark.reqs("R09")
def test_r09_appends_new_columns_in_the_given_order(make, csv):
    text = csv([["1", "a"], ["10", "b"]], list(S09))
    columns = {
        "twice": {"op": "*", "args": [{"col": "id"}, {"lit": 2, "type": "int"}]},
        "plus": {"op": "+", "args": [{"col": "id"}, {"lit": 10, "type": "int"}]},
    }
    steps = [reader("r", "a.csv", S09), step("c", "compute", columns=columns), writer("w")]
    res = _run(make, steps, {"a.csv": text})
    expected = [{"id": 1, "name": "a", "twice": 2, "plus": 11},
                {"id": 10, "name": "b", "twice": 20, "plus": 20}]
    assert output(res) == R.csv_dicts(expected, ["id", "name", "twice", "plus"])
    assert counters(res, "c") == (2, 2, 2, 0, 0)


@pytest.mark.reqs("R09")
def test_r09_replaces_an_existing_column_in_place(make, csv):
    text = csv([["1", "a"]], list(S09))
    columns = {"name": {"op": "concat", "args": [{"col": "name"}, {"lit": "!", "type": "str"}]}}
    steps = [reader("r", "a.csv", S09), step("c", "compute", columns=columns), writer("w")]
    res = _run(make, steps, {"a.csv": text})
    assert output(res) == "id,name\n1,a!\n"


@pytest.mark.reqs("R09")
def test_r09_division_uses_div_scale_and_half_even(make, csv):
    text = csv([["1", "a"], ["10", "b"], ["7", "c"]], list(S09))
    columns = {"q": {"op": "/", "args": [{"col": "id"}, {"lit": 8, "type": "int"}]}}
    steps = [reader("r", "a.csv", S09), step("c", "compute", columns=columns), writer("w")]
    res = _run(make, steps, {"a.csv": text})
    expected = [{"id": i, "name": n, "q": R.div(i, 8)} for i, n in ((1, "a"), (10, "b"), (7, "c"))]
    assert output(res) == R.csv_dicts(expected, ["id", "name", "q"])
    # the result always carries exactly div_scale decimals
    assert len(str(R.div(1, 8)).split(".")[1]) == R.C["div_scale"]
    # a decimal operand also gives div_scale (not the operand scales)
    schema = {"d": "decimal"}
    p = make(defn(reader("r", "d.csv", schema),
                  step("c", "compute", columns={"q": {"op": "/", "args": [{"col": "d"},
                                                                       {"lit": 4, "type": "int"}]}}),
                  writer("w")))
    res = run_result(p, {"d.csv": csv([["1.50"]], list(schema))})
    assert output(res) == R.csv_dicts([{"d": Decimal("1.50"), "q": R.quantize(Decimal("0.375"),
                                                                              R.C["div_scale"])}],
                                      ["d", "q"])


@pytest.mark.reqs("R09")
def test_r09_division_by_zero_and_null_arithmetic_are_null(make, csv):
    schema = {"id": "int", "den": "int"}
    text = csv([["1", "0"], ["2", ""], ["6", "4"]], list(schema))
    columns = {"q": {"op": "/", "args": [{"col": "id"}, {"col": "den"}]},
               "p": {"op": "+", "args": [{"col": "id"}, {"col": "den"}]}}
    steps = [reader("r", "a.csv", schema), step("c", "compute", columns=columns), writer("w")]
    res = _run(make, steps, {"a.csv": text})
    expected = [{"id": 1, "den": 0, "q": None, "p": 1}, {"id": 2, "den": None, "q": None, "p": None},
                {"id": 6, "den": 4, "q": R.div(6, 4), "p": 10}]
    assert output(res) == R.csv_dicts(expected, ["id", "den", "q", "p"])
    assert res.rejects == []


@pytest.mark.reqs("R09")
def test_r09_concat_and_if(make, csv):
    text = csv([["1", "a"], ["2", "b"]], list(S09))
    columns = {
        "label": {"op": "if", "args": [{"col": "id", "op": ">", "value": 1},
                                       {"lit": "big", "type": "str"}, {"lit": "small", "type": "str"}]},
        "tag": {"op": "concat", "args": [{"col": "name"}, {"lit": "-x", "type": "str"}]},
    }
    steps = [reader("r", "a.csv", S09), step("c", "compute", columns=columns), writer("w")]
    res = _run(make, steps, {"a.csv": text})
    expected = [{"id": 1, "name": "a", "label": "small", "tag": "a-x"},
                {"id": 2, "name": "b", "label": "big", "tag": "b-x"}]
    assert output(res) == R.csv_dicts(expected, ["id", "name", "label", "tag"])


@pytest.mark.reqs("R09")
def test_r09_decimal_arithmetic_scales(make, csv):
    schema = {"d": "decimal"}
    raw = [["1.50"], ["2.000"]]
    columns = {
        "plus": {"op": "+", "args": [{"col": "d"}, {"lit": "0.5", "type": "decimal"}]},
        "minus": {"op": "-", "args": [{"col": "d"}, {"lit": "0.25", "type": "decimal"}]},
        "times": {"op": "*", "args": [{"col": "d"}, {"lit": "0.5", "type": "decimal"}]},
    }
    p = make(defn(reader("r", "d.csv", schema), step("c", "compute", columns=columns), writer("w")))
    res = run_result(p, {"d.csv": csv(raw, list(schema))})
    rows = _rows(schema, raw)
    expected = [dict(row, **{name: R.compute(row, expr) for name, expr in columns.items()})
                for row in rows]
    assert output(res) == R.csv_dicts(expected, ["d", "plus", "minus", "times"])
    # + and - keep max(s1, s2); * keeps s1 + s2
    assert output(res).splitlines()[1] == "1.50,2.00,1.25,0.750"
    assert output(res).splitlines()[2] == "2.000,2.500,1.750,1.0000"


@pytest.mark.reqs("R09")
def test_r09_concat_turns_values_into_text(make, csv):
    schema = {"i": "int", "d": "decimal", "s": "str", "t": "timestamp"}
    raw = [["7", "1.50", "x", "2024-01-01T00:00:00Z"], ["", "", "", ""]]
    expr = {"op": "concat", "args": [{"col": "i"}, {"col": "d"}, {"col": "s"}, {"col": "t"}]}
    p = make(defn(reader("r", "a.csv", schema),
                  step("c", "compute", columns={"joined": expr}), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(schema))})
    rows = _rows(schema, raw)
    expected = [dict(row, joined=R.compute(row, expr)) for row in rows]
    assert output(res) == R.csv_dicts(expected, ["i", "d", "s", "t", "joined"])
    assert output(res).splitlines()[1].endswith("71.50x2024-01-01T00:00:00Z")
    assert output(res).splitlines()[2].endswith(",")          # every argument is null


@pytest.mark.reqs("R09")
def test_r09_if_branches_must_have_the_same_type(make):
    columns = {"x": {"op": "if", "args": [{"col": "id", "op": ">", "value": 1},
                                          {"lit": "big", "type": "str"},
                                          {"lit": 1, "type": "int"}]}}
    p = make(defn(reader("r", "a.csv", S09), step("c", "compute", columns=columns)))
    assert has_code(p.validate(), "BAD_TYPE")


# ================================================================ R10 grouping

S10 = {"g": "str", "v": "int"}


@pytest.mark.reqs("R10")
def test_r10_groups_ascending_with_nulls_last(make, csv):
    raw = [["b", "1"], ["a", "2"], ["", "3"], ["a", "4"]]
    aggs = {"n": {"fn": "count"}}
    p = make(defn(reader("r", "a.csv", S10), step("g", "group", by=["g"], aggs=aggs), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S10))})
    expected = R.group(_rows(S10, raw), ["g"], aggs)
    assert output(res) == R.csv_dicts(expected, ["g", "n"])
    assert output(res) == "g,n\na,2\nb,1\n,1\n"


@pytest.mark.reqs("R10")
def test_r10_count_without_column_versus_count_of_a_column(make, csv):
    raw = [["a", "1"], ["a", ""], ["a", "2"], ["b", ""]]
    aggs = {"rows": {"fn": "count"}, "vals": {"fn": "count", "col": "v"}}
    p = make(defn(reader("r", "a.csv", S10), step("g", "group", by=["g"], aggs=aggs), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S10))})
    expected = R.group(_rows(S10, raw), ["g"], aggs)
    assert output(res) == R.csv_dicts(expected, ["g", "rows", "vals"])
    assert output(res) == "g,rows,vals\na,3,2\nb,1,0\n"


@pytest.mark.reqs("R10")
def test_r10_count_distinct_ignores_nulls(make, csv):
    raw = [["a", "1"], ["a", "1"], ["a", ""], ["a", "2"], ["b", ""]]
    aggs = {"u": {"fn": "count_distinct", "col": "v"}}
    p = make(defn(reader("r", "a.csv", S10), step("g", "group", by=["g"], aggs=aggs), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S10))})
    expected = R.group(_rows(S10, raw), ["g"], aggs)
    assert output(res) == R.csv_dicts(expected, ["g", "u"])
    assert output(res) == "g,u\na,2\nb,0\n"


@pytest.mark.reqs("R10")
def test_r10_sum_min_max_ignore_nulls_and_are_null_over_nulls(make, csv):
    raw = [["a", "1"], ["a", ""], ["a", "2"], ["b", ""]]
    aggs = {"s": {"fn": "sum", "col": "v"}, "lo": {"fn": "min", "col": "v"},
            "hi": {"fn": "max", "col": "v"}}
    p = make(defn(reader("r", "a.csv", S10), step("g", "group", by=["g"], aggs=aggs), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S10))})
    expected = R.group(_rows(S10, raw), ["g"], aggs)
    assert output(res) == R.csv_dicts(expected, ["g", "s", "lo", "hi"])
    assert output(res) == "g,s,lo,hi\na,3,1,2\nb,,,\n"


@pytest.mark.reqs("R10")
def test_r10_avg_uses_avg_scale_and_half_even(make, csv):
    raw = [["a", "1"], ["a", "2"], ["b", "1"], ["b", "2"], ["b", "2"]]
    aggs = {"a": {"fn": "avg", "col": "v"}}
    p = make(defn(reader("r", "a.csv", S10), step("g", "group", by=["g"], aggs=aggs), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S10))})
    expected = R.group(_rows(S10, raw), ["g"], aggs)
    assert output(res) == R.csv_dicts(expected, ["g", "a"])
    assert str(expected[0]["a"]) == str(R.quantize(Decimal("1.5"), R.C["avg_scale"]))
    assert str(expected[1]["a"]) == str(R.quantize(Decimal(5) / Decimal(3), R.C["avg_scale"]))


@pytest.mark.reqs("R10")
def test_r10_groups_by_several_columns(make, csv):
    schema = {"g": "str", "k": "str", "v": "int"}
    raw = [["b", "z", "1"], ["a", "y", "2"], ["a", "x", "3"], ["a", "x", "4"]]
    aggs = {"n": {"fn": "count"}}
    p = make(defn(reader("r", "a.csv", schema),
                  step("grp", "group", by=["g", "k"], aggs=aggs), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(schema))})
    expected = R.group(_rows(schema, raw), ["g", "k"], aggs)
    assert output(res) == R.csv_dicts(expected, ["g", "k", "n"])
    assert output(res) == "g,k,n\na,x,2\na,y,1\nb,z,1\n"


@pytest.mark.reqs("R10")
def test_r10_sum_of_decimals_keeps_the_largest_scale(make, csv):
    schema = {"g": "str", "d": "decimal"}
    raw = [["a", "1.50"], ["a", "2.000"], ["b", "0.5"]]
    aggs = {"s": {"fn": "sum", "col": "d"}, "lo": {"fn": "min", "col": "d"},
            "hi": {"fn": "max", "col": "d"}}
    p = make(defn(reader("r", "a.csv", schema), step("g", "group", by=["g"], aggs=aggs), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(schema))})
    expected = R.group(_rows(schema, raw), ["g"], aggs)
    assert output(res) == R.csv_dicts(expected, ["g", "s", "lo", "hi"])
    assert output(res) == "g,s,lo,hi\na,3.500,1.50,2.000\nb,0.5,0.5,0.5\n"


@pytest.mark.reqs("R10")
def test_r10_aggregate_types(make, csv):
    raw = [["a", "1"], ["a", ""], ["a", "2"], ["b", ""]]
    aggs = {"rows": {"fn": "count"}, "vals": {"fn": "count", "col": "v"},
            "u": {"fn": "count_distinct", "col": "v"}}
    p = make(defn(reader("r", "a.csv", S10), step("g", "group", by=["g"], aggs=aggs), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S10))})
    # count/count_distinct are ints, so the written text has no decimal point
    assert output(res) == "g,rows,vals,u\na,3,2,2\nb,1,0,0\n"
    assert counters(res, "g") == (4, 2, 4, 0, 0)


# ================================================================ R11 joins

SL = {"id": "int", "name": "str"}
SR = {"rid": "int", "name": "str", "code": "str"}


def _join_expected(left_raw, right_raw, how, on=(("id", "rid"),)):
    left = _rows(SL, left_raw)
    right = _rows(SR, right_raw)
    on = [list(p) for p in on]
    cols = R.join_columns(list(SL), list(SR), on)
    return R.join(left, right, on, how, list(SL), list(SR)), cols


def _join_steps(how, on=(("id", "rid"),), suffix=None):
    params = {"input": "l", "right": "rr", "on": [list(p) for p in on], "how": how}
    if suffix is not None:
        params["suffix"] = suffix
    return [reader("l", "left.csv", SL), reader("rr", "right.csv", SR),
            step("j", "join", **params), writer("w")]


LEFT_RAW = [["2", "a"], ["1", "b"], ["2", "c"]]
RIGHT_RAW = [["1", "r1", "x"], ["2", "r2", "y"], ["2", "r3", "z"], ["3", "r4", "w"]]


@pytest.mark.reqs("R11")
def test_r11_inner_join_orders_by_left_then_right_input(make, csv):
    expected, cols = _join_expected(LEFT_RAW, RIGHT_RAW, "inner")
    res = _run(make, _join_steps("inner"), {"left.csv": csv(LEFT_RAW, list(SL)),
                                            "right.csv": csv(RIGHT_RAW, list(SR))})
    assert output(res) == R.csv_dicts(expected, cols)
    assert output(res).splitlines()[0] == "id,name,name_r,code"
    assert counters(res, "j")[0] == len(LEFT_RAW)
    assert counters(res, "j")[1] == len(expected)


@pytest.mark.reqs("R11")
def test_r11_left_join_fills_right_columns_with_null(make, csv):
    left = [["1", "a"], ["9", "z"]]
    expected, cols = _join_expected(left, RIGHT_RAW, "left")
    res = _run(make, _join_steps("left"), {"left.csv": csv(left, list(SL)),
                                           "right.csv": csv(RIGHT_RAW, list(SR))})
    assert output(res) == R.csv_dicts(expected, cols)
    assert output(res).splitlines()[-1] == "9,z,,"


@pytest.mark.reqs("R11")
def test_r11_right_columns_are_suffixed_and_join_columns_dropped(make, csv):
    steps = _join_steps("inner", suffix="_lookup")
    left = [["1", "a"]]
    cols = R.join_columns(list(SL), list(SR), [["id", "rid"]], "_lookup")
    expected = R.join(_rows(SL, left), _rows(SR, RIGHT_RAW), [["id", "rid"]], "inner",
                      list(SL), list(SR), "_lookup")
    res = _run(make, steps, {"left.csv": csv(left, list(SL)),
                             "right.csv": csv(RIGHT_RAW, list(SR))})
    assert output(res) == R.csv_dicts(expected, cols)
    assert output(res).splitlines()[0] == "id,name,name_lookup,code"


@pytest.mark.reqs("R11")
def test_r11_null_keys_never_match(make, csv):
    left = [["", "a"], ["1", "b"]]
    right = [["", "r", "x"], ["1", "s", "y"]]
    steps = _join_steps("inner")
    res = _run(make, steps, {"left.csv": csv(left, list(SL)),
                             "right.csv": csv(right, list(SR))})
    expected, cols = _join_expected(left, right, "inner")
    assert output(res) == R.csv_dicts(expected, cols)
    assert output(res) == "id,name,name_r,code\n1,b,s,y\n"


@pytest.mark.reqs("R11")
def test_r11_inner_unmatched_left_rows_count_as_filtered(make, csv):
    left = [["1", "a"], ["9", "z"], ["", "n"]]
    p = make(defn(*_join_steps("inner")))
    res = run_result(p, {"left.csv": csv(left, list(SL)),
                         "right.csv": csv(RIGHT_RAW, list(SR))})
    # id 9 and the null key have no match and are filtered; one left row contributed
    assert counters(res, "j") == (3, 1, 1, 2, 0)
    p = make(defn(*_join_steps("left")))
    res = run_result(p, {"left.csv": csv(left, list(SL)),
                         "right.csv": csv(RIGHT_RAW, list(SR))})
    assert counters(res, "j") == (3, 3, 3, 0, 0)


@pytest.mark.reqs("R11")
def test_r11_rows_in_excludes_the_right_side(make, csv):
    res = _run(make, _join_steps("inner"), {"left.csv": csv(LEFT_RAW, list(SL)),
                                            "right.csv": csv(RIGHT_RAW, list(SR))})
    # three left rows in, five joined rows out; the four right rows are not counted
    assert counters(res, "j") == (3, 5, 3, 0, 0)
    assert counters(res, "rr")[0] == len(RIGHT_RAW)


@pytest.mark.reqs("R11")
def test_r11_unknown_right_step_is_an_issue(make):
    steps = [reader("l", "left.csv", SL),
             step("j", "join", input="l", right="nope", on=[["id", "rid"]], how="inner")]
    assert has_code(make(defn(*steps)).validate(), "UNKNOWN_STEP")


# ================================================================ R12 window functions

S12 = {"g": "str", "v": "int"}


@pytest.mark.reqs("R12")
def test_r12_rank_versus_dense_rank_with_ties(make, csv):
    raw = [["a", "10"], ["a", "10"], ["a", "20"]]
    fns = {"rk": {"fn": "rank"}, "dr": {"fn": "dense_rank"}}
    p = make(defn(reader("r", "a.csv", S12), step("win", "window", partition=["g"],
                                                  order=[["v", "asc"]], fns=fns), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S12))})
    expected = R.window(_rows(S12, raw), ["g"], [["v", "asc"]], fns)
    assert output(res) == R.csv_dicts(expected, ["g", "v", "rk", "dr"])
    assert [r["rk"] for r in expected] == [1, 1, 3]
    assert [r["dr"] for r in expected] == [1, 1, 2]


@pytest.mark.reqs("R12")
def test_r12_row_number_breaks_ties_by_input_order(make, csv):
    raw = [["a", "5"], ["a", "5"], ["a", "5"]]
    fns = {"rn": {"fn": "row_number"}}
    p = make(defn(reader("r", "a.csv", S12), step("win", "window", partition=["g"],
                                                  order=[["v", "asc"]], fns=fns), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S12))})
    expected = R.window(_rows(S12, raw), ["g"], [["v", "asc"]], fns)
    assert output(res) == R.csv_dicts(expected, ["g", "v", "rn"])
    assert [r["rn"] for r in expected] == [1, 2, 3]


@pytest.mark.reqs("R12")
def test_r12_rows_stay_in_input_order_with_their_ranks(make, csv):
    raw = [["a", "5"], ["a", "1"], ["a", "3"]]
    fns = {"rk": {"fn": "rank"}}
    p = make(defn(reader("r", "a.csv", S12), step("win", "window", partition=["g"],
                                                  order=[["v", "asc"]], fns=fns), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S12))})
    expected = R.window(_rows(S12, raw), ["g"], [["v", "asc"]], fns)
    assert output(res) == R.csv_dicts(expected, ["g", "v", "rk"])
    assert [r["rk"] for r in expected] == [3, 1, 2]


@pytest.mark.reqs("R12")
def test_r12_lag_offsets(make, csv):
    raw = [["a", "10"], ["a", "20"], ["a", "30"]]
    fns = {"l1": {"fn": "lag", "col": "v", "offset": 1},
           "l2": {"fn": "lag", "col": "v", "offset": 2}}
    p = make(defn(reader("r", "a.csv", S12), step("win", "window", partition=["g"],
                                                  order=[["v", "asc"]], fns=fns), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S12))})
    expected = R.window(_rows(S12, raw), ["g"], [["v", "asc"]], fns)
    assert output(res) == R.csv_dicts(expected, ["g", "v", "l1", "l2"])
    assert output(res) == "g,v,l1,l2\na,10,,\na,20,10,\na,30,20,10\n"


@pytest.mark.reqs("R12")
def test_r12_partitions_are_independent(make, csv):
    raw = [["a", "1"], ["b", "4"], ["a", "2"], ["b", "5"]]
    fns = {"s": {"fn": "running_sum", "col": "v"}, "rn": {"fn": "row_number"}}
    p = make(defn(reader("r", "a.csv", S12), step("win", "window", partition=["g"],
                                                  order=[["v", "asc"]], fns=fns), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S12))})
    expected = R.window(_rows(S12, raw), ["g"], [["v", "asc"]], fns)
    assert output(res) == R.csv_dicts(expected, ["g", "v", "s", "rn"])
    assert output(res) == "g,v,s,rn\na,1,1,1\nb,4,4,1\na,2,3,2\nb,5,9,2\n"


@pytest.mark.reqs("R12")
def test_r12_descending_order(make, csv):
    raw = [["a", "10"], ["a", "30"], ["a", "20"]]
    fns = {"rk": {"fn": "rank"}}
    p = make(defn(reader("r", "a.csv", S12), step("win", "window", partition=["g"],
                                                  order=[["v", "desc"]], fns=fns), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S12))})
    expected = R.window(_rows(S12, raw), ["g"], [["v", "desc"]], fns)
    assert output(res) == R.csv_dicts(expected, ["g", "v", "rk"])
    assert [r["rk"] for r in expected] == [3, 1, 2]


@pytest.mark.reqs("R12")
def test_r12_nulls_sort_last_ascending_and_first_descending(make, csv):
    raw = [["a", "10"], ["a", ""], ["a", "20"]]
    fns = {"rn": {"fn": "row_number"}}
    p = make(defn(reader("r", "a.csv", S12), step("win", "window", partition=["g"],
                                                  order=[["v", "asc"]], fns=fns), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S12))})
    expected = R.window(_rows(S12, raw), ["g"], [["v", "asc"]], fns)
    assert output(res) == R.csv_dicts(expected, ["g", "v", "rn"])
    assert output(res) == "g,v,rn\na,10,1\na,,3\na,20,2\n"
    p = make(defn(reader("r", "a.csv", S12), step("win", "window", partition=["g"],
                                                  order=[["v", "desc"]], fns=fns), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S12))})
    expected = R.window(_rows(S12, raw), ["g"], [["v", "desc"]], fns)
    assert output(res) == R.csv_dicts(expected, ["g", "v", "rn"])
    assert output(res) == "g,v,rn\na,10,3\na,,1\na,20,2\n"


@pytest.mark.reqs("R12")
def test_r12_running_sum_skips_nulls_and_lag_defaults_to_one(make, csv):
    raw = [["a", ""], ["a", "3"], ["a", ""], ["a", "4"]]
    fns = {"s": {"fn": "running_sum", "col": "v"}, "l": {"fn": "lag", "col": "v"}}
    p = make(defn(reader("r", "a.csv", S12), step("win", "window", partition=["g"],
                                                  order=[["v", "asc"]], fns=fns), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S12))})
    expected = R.window(_rows(S12, raw), ["g"], [["v", "asc"]], fns)
    assert output(res) == R.csv_dicts(expected, ["g", "v", "s", "l"])
    # nulls last: 3, 4, null, null; the sum is null until 3, then skips both nulls
    assert output(res) == "g,v,s,l\na,,7,4\na,3,3,\na,,7,\na,4,7,3\n"


# ================================================================ R13 deduplication

S13 = {"k": "str", "v": "int"}
DUP_RAW = [["a", "1"], ["b", "9"], ["a", "3"], ["b", "9"], ["a", "2"]]


def _dedupe_case(make, csv, keep, raw=DUP_RAW, schema=None):
    schema = schema or S13
    p = make(defn(reader("r", "a.csv", schema), step("d", "dedupe", key=list(schema)[:1],
                                                     keep=keep), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(schema))})
    expected, removed = R.dedupe(_rows(schema, raw), list(schema)[:1], keep)
    return res, R.csv_dicts(expected, list(schema)), removed


@pytest.mark.reqs("R13")
def test_r13_keep_first_stays_at_the_first_row(make, csv):
    res, expected, removed = _dedupe_case(make, csv, "first")
    assert output(res) == expected
    assert output(res) == "k,v\na,1\nb,9\n"
    assert counters(res, "d") == (len(DUP_RAW), len(DUP_RAW) - removed, len(DUP_RAW) - removed, removed, 0)


@pytest.mark.reqs("R13")
def test_r13_keep_last_emits_the_last_row_at_the_first_position(make, csv):
    res, expected, removed = _dedupe_case(make, csv, "last")
    assert output(res) == expected
    assert output(res) == "k,v\na,2\nb,9\n"
    assert removed == 3


@pytest.mark.reqs("R13")
def test_r13_keep_max_and_min(make, csv):
    res, expected, _ = _dedupe_case(make, csv, {"max": "v"})
    assert output(res) == expected
    assert output(res) == "k,v\na,3\nb,9\n"
    res, expected, _ = _dedupe_case(make, csv, {"min": "v"})
    assert output(res) == expected
    assert output(res) == "k,v\na,1\nb,9\n"


@pytest.mark.reqs("R13")
def test_r13_max_ties_keep_the_earliest_row(make, csv):
    raw = [["a", "5", "early"], ["a", "5", "late"], ["b", "2", "x"]]
    schema = {"k": "str", "v": "int", "t": "str"}
    res, expected, _ = _dedupe_case(make, csv, {"max": "v"}, raw=raw, schema=schema)
    assert output(res) == expected
    assert output(res) == "k,v,t\na,5,early\nb,2,x\n"


@pytest.mark.reqs("R13")
def test_r13_null_never_wins(make, csv):
    raw = [["a", ""], ["a", "5"], ["a", "1"], ["b", ""], ["b", ""]]
    res, expected, _ = _dedupe_case(make, csv, {"max": "v"}, raw=raw)
    assert output(res) == expected
    assert output(res) == "k,v\na,5\nb,\n"
    res, expected, _ = _dedupe_case(make, csv, {"min": "v"}, raw=raw)
    assert output(res) == expected
    assert output(res) == "k,v\na,1\nb,\n"


@pytest.mark.reqs("R13")
def test_r13_removed_rows_count_as_filtered(make, csv):
    res, _, removed = _dedupe_case(make, csv, "first")
    assert counters(res, "d") == (len(DUP_RAW), len(DUP_RAW) - removed, len(DUP_RAW) - removed, removed, 0)


@pytest.mark.reqs("R13")
def test_r13_null_keys_are_never_duplicates(make, csv):
    raw = [["", "1"], ["a", "2"], ["", "3"], ["a", "4"]]
    res, expected, removed = _dedupe_case(make, csv, "first", raw=raw)
    assert output(res) == expected
    # both null-key rows stay; only the repeated "a" group loses a row
    assert output(res) == "k,v\n,1\na,2\n,3\n"
    assert removed == 1
    assert counters(res, "d") == (4, 3, 3, 1, 0)


# ================================================================ R14 pivot and unpivot

S14 = {"region": "str", "kind": "str", "amount": "int"}
PIVOT_RAW = [["a", "x", "1"], ["a", "y", "2"], ["b", "x", "3"], ["b", "y", "4"]]


def _pivot_case(make, csv, agg, raw=PIVOT_RAW):
    p = make(defn(reader("r", "a.csv", S14),
                  step("p", "pivot", index="region", column="kind", value="amount", agg=agg),
                  writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S14))})
    return res, R.pivot(_rows(S14, raw), "region", "kind", "amount", agg)


@pytest.mark.reqs("R14")
def test_r14_pivot_columns_and_rows_are_ascending(make, csv):
    res, expected = _pivot_case(make, csv, "sum")
    assert output(res) == R.csv_dicts(expected, ["region", "x", "y"])
    assert output(res) == "region,x,y\na,1,2\nb,3,4\n"


@pytest.mark.reqs("R14")
def test_r14_pivot_sum_of_a_cell(make, csv):
    raw = [["a", "x", "1"], ["a", "x", "2"], ["a", "y", "3"], ["b", "x", "4"], ["b", "y", "5"]]
    res, expected = _pivot_case(make, csv, "sum", raw=raw)
    assert output(res) == R.csv_dicts(expected, ["region", "x", "y"])
    assert output(res) == "region,x,y\na,3,3\nb,4,5\n"


@pytest.mark.reqs("R14")
def test_r14_pivot_count_and_first(make, csv):
    # ``first`` ignores nulls: the first non-null value of a cell wins; a cell with only
    # null values stays null.  ``count`` counts the non-null values (only-null cell -> 0).
    raw = [["a", "x", ""], ["a", "x", "7"], ["b", "y", "9"], ["c", "x", ""]]
    res, expected = _pivot_case(make, csv, "count", raw=raw)
    assert output(res) == R.csv_dicts(expected, ["region", "x", "y"])
    assert output(res) == "region,x,y\na,1,0\nb,0,1\nc,0,0\n"
    res, expected = _pivot_case(make, csv, "first", raw=raw)
    assert output(res) == R.csv_dicts(expected, ["region", "x", "y"])
    assert output(res) == "region,x,y\na,7,\nb,,9\nc,,\n"


@pytest.mark.reqs("R14")
def test_r14_null_index_value_forms_its_own_row_last(make, csv):
    raw = [["b", "x", "1"], ["", "x", "2"], ["a", "y", "3"]]
    res, expected = _pivot_case(make, csv, "sum", raw=raw)
    assert output(res) == R.csv_dicts(expected, ["region", "x", "y"])
    # ascending index order, the null index row last
    assert output(res) == "region,x,y\na,,3\nb,1,\n,2,\n"


@pytest.mark.reqs("R14")
def test_r14_pivot_null_column_values_are_filtered(make, csv):
    raw = [["a", "x", "1"], ["a", "", "9"], ["b", "", "5"], ["c", "y", "2"]]
    res, expected = _pivot_case(make, csv, "sum", raw=raw)
    assert output(res) == R.csv_dicts(expected, ["region", "x", "y"])
    assert output(res) == "region,x,y\na,1,\nc,,2\n"
    # rows with a null pivot column are filtered, not used and not rejected
    assert counters(res, "p") == (4, 2, 2, 2, 0)


@pytest.mark.reqs("R14")
def test_r14_unpivot_one_row_per_column_in_order(make, csv):
    schema = {"id": "int", "a": "int", "b": "int"}
    raw = [["1", "10", "20"], ["2", "30", "40"]]
    p = make(defn(reader("r", "a.csv", schema),
                  step("u", "unpivot", keep=["id"], columns=["a", "b"],
                       name_col="field", value_col="cell"), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(schema))})
    expected = R.unpivot(_rows(schema, raw), ["id"], ["a", "b"], "field", "cell")
    assert output(res) == R.csv_dicts(expected, ["id", "field", "cell"])
    assert output(res) == "id,field,cell\n1,a,10\n1,b,20\n2,a,30\n2,b,40\n"


@pytest.mark.reqs("R14")
def test_r14_pivot_and_unpivot_new_columns_must_not_collide(make):
    # name_col/value_col are new columns appended to the input stream (R20's collision rule)
    schema = {"id": "int", "a": "int", "b": "int"}
    steps = [reader("r", "a.csv", schema),
             step("u", "unpivot", keep=["id"], columns=["a", "b"], name_col="id", value_col="v")]
    assert has_code(make(defn(*steps)).validate(), "BAD_STEP")
    steps = [reader("r", "a.csv", schema),
             step("u", "unpivot", keep=["id"], columns=["a", "b"], name_col="f", value_col="a")]
    assert has_code(make(defn(*steps)).validate(), "BAD_STEP")


@pytest.mark.reqs("R14")
def test_r14_unpivot_mixed_types_are_bad_type(make):
    schema = {"id": "int", "a": "int", "b": "str"}
    steps = [reader("r", "a.csv", schema),
             step("u", "unpivot", keep=["id"], columns=["a", "b"], name_col="f", value_col="v")]
    assert has_code(make(defn(*steps)).validate(), "BAD_TYPE")


# ================================================================ R15 time buckets

S15 = {"ts": "timestamp"}


def _bucket_case(make, csv, text, size):
    p = make(defn(reader("r", "a.csv", S15),
                  step("b", "bucket", ts="ts", size=size), writer("w")))
    res = run_result(p, {"a.csv": csv([[text]], ["ts"])})
    return res, R.bucket(R.parse_ts(text), size)


@pytest.mark.reqs("R15")
def test_r15_bucket_size_comes_from_the_task(make, csv):
    text = "2024-05-17T13:47:29Z"
    res, expected = _bucket_case(make, csv, text, R.C["bucket_size"])
    assert output(res) == "ts,bucket_start\n" + text + "," + R.fmt_ts(expected) + "\n"


@pytest.mark.reqs("R15")
def test_r15_buckets_align_to_the_epoch(make, csv):
    text = "2024-05-17T13:47:29Z"
    for size in ("15m", "1h", "1d"):
        res, expected = _bucket_case(make, csv, text, size)
        assert output(res) == "ts,bucket_start\n" + text + "," + R.fmt_ts(expected) + "\n", size
    res, _ = _bucket_case(make, csv, text, "15m")
    assert output(res).splitlines()[1].endswith("2024-05-17T13:45:00Z")
    res, _ = _bucket_case(make, csv, text, "1h")
    assert output(res).splitlines()[1].endswith("2024-05-17T13:00:00Z")
    res, _ = _bucket_case(make, csv, text, "1d")
    assert output(res).splitlines()[1].endswith("2024-05-17T00:00:00Z")


@pytest.mark.reqs("R15")
def test_r15_week_buckets_start_on_thursday(make, csv):
    res, _ = _bucket_case(make, csv, "2024-01-01T00:00:00Z", "7d")
    assert output(res) == "ts,bucket_start\n2024-01-01T00:00:00Z,2023-12-28T00:00:00Z\n"
    res, _ = _bucket_case(make, csv, "2024-01-04T00:00:00Z", "7d")
    assert output(res) == "ts,bucket_start\n2024-01-04T00:00:00Z,2024-01-04T00:00:00Z\n"


@pytest.mark.reqs("R15")
def test_r15_null_timestamp_gives_a_null_bucket(make, csv):
    p = make(defn(reader("r", "a.csv", S15), step("b", "bucket", ts="ts", size="1h"), writer("w")))
    res = run_result(p, {"a.csv": csv([[""]], ["ts"])})
    assert output(res) == "ts,bucket_start\n,\n"
    assert res.rejects == []


@pytest.mark.reqs("R15")
def test_r15_bucket_keeps_row_order_and_appends_the_column(make, csv):
    late, early = "2024-05-17T13:47:29Z", "2024-05-16T01:02:03Z"
    p = make(defn(reader("r", "a.csv", S15), step("b", "bucket", ts="ts", size="1d"), writer("w")))
    res = run_result(p, {"a.csv": csv([[late], [early]], ["ts"])})
    expected = [{"ts": R.parse_ts(late), "bucket_start": R.bucket(R.parse_ts(late), "1d")},
                {"ts": R.parse_ts(early), "bucket_start": R.bucket(R.parse_ts(early), "1d")}]
    assert output(res) == R.csv_dicts(expected, ["ts", "bucket_start"])


# ================================================================ R16 currency conversion

TARGET = R.C["target_currency"]
OTHER = "USD" if TARGET != "USD" else "GBP"
AMOUNT_COL = f"amount_{TARGET.lower()}"
S16 = {"amount": "decimal", "currency": "str", "at": "timestamp"}
SRATES = {"currency": "str", "valid_from": "timestamp", "rate": "decimal"}


def _rates(raw):
    return _rows(SRATES, raw)


def _convert_pipeline(make, main_raw, rates_raw, target=None):
    steps = [
        reader("r", "main.csv", S16),
        reader("rates", "rates.csv", SRATES),
        step("cv", "convert", input="r", amount="amount", currency="currency", at="at",
             rates="rates", target=target or TARGET),
        writer("w"),
    ]
    return make(defn(*steps)), {"main.csv": R.csv(main_raw, list(S16)),
                                "rates.csv": R.csv(rates_raw, list(SRATES))}


def _convert_expected(main_raw, rates_raw):
    rates = _rates(rates_raw)
    out = []
    for row in _rows(S16, main_raw):
        rate = Decimal(1) if row["currency"] == TARGET else R.as_of_rate(rates, row["currency"], row["at"])
        if rate is None:
            continue
        out.append({**row, AMOUNT_COL: R.convert(row["amount"], rate)})
    return out


@pytest.mark.reqs("R16")
def test_r16_as_of_rate_is_the_latest_not_after_at(make, csv):
    main = [["10.00", OTHER, "2024-03-01T00:00:00Z"], ["10.00", OTHER, "2024-07-01T00:00:00Z"]]
    rates = [[OTHER, "2024-01-01T00:00:00Z", "2.0"], [OTHER, "2024-06-01T00:00:00Z", "3.0"]]
    p, inputs = _convert_pipeline(make, main, rates)
    res = run_result(p, inputs)
    assert output(res) == R.csv_dicts(_convert_expected(main, rates),
                                      ["amount", "currency", "at", AMOUNT_COL])
    assert output(res) == (f"amount,currency,at,{AMOUNT_COL}\n"
                           f"10.00,{OTHER},2024-03-01T00:00:00Z,20.00\n"
                           f"10.00,{OTHER},2024-07-01T00:00:00Z,30.00\n")


@pytest.mark.reqs("R16")
def test_r16_rate_at_the_exact_boundary_applies(make, csv):
    main = [["10.00", OTHER, "2024-06-01T00:00:00Z"]]
    rates = [[OTHER, "2024-01-01T00:00:00Z", "2.0"], [OTHER, "2024-06-01T00:00:00Z", "3.0"]]
    p, inputs = _convert_pipeline(make, main, rates)
    res = run_result(p, inputs)
    assert output(res).endswith(",30.00\n")


@pytest.mark.reqs("R16")
def test_r16_the_target_currency_has_rate_one(make, csv):
    main = [["5.00", TARGET, "2024-03-01T00:00:00Z"]]
    rates = [[TARGET, "2024-01-01T00:00:00Z", "9.0"]]
    p, inputs = _convert_pipeline(make, main, rates)
    res = run_result(p, inputs)
    assert output(res).endswith(",5.00\n")
    assert res.rejects == []


@pytest.mark.reqs("R16")
def test_r16_no_applicable_rate_is_a_no_rate_reject(make, csv):
    # NO_RATE covers a missing rate, a null currency, a null ``at`` and a matching rate row
    # whose rate is null; it is checked before the amount, so a null amount without a rate is
    # still rejected while a null amount with an applicable rate gives a null result.
    null_rate_ccy = next(c for c in ("CHF", "JPY", "CZK") if c not in (TARGET, OTHER))
    main = [["10.00", OTHER, "2024-03-01T00:00:00Z"], ["10.00", "JPY", "2024-03-01T00:00:00Z"],
            ["10.00", "", "2024-03-01T00:00:00Z"], ["10.00", OTHER, ""],
            ["10.00", null_rate_ccy, "2024-03-01T00:00:00Z"], ["", "JPY", "2024-03-01T00:00:00Z"],
            ["", OTHER, "2024-03-01T00:00:00Z"]]
    rates = [[OTHER, "2024-01-01T00:00:00Z", "2.0"], [null_rate_ccy, "2024-01-01T00:00:00Z", ""]]
    p, inputs = _convert_pipeline(make, main, rates)
    res = run_result(p, inputs)
    assert reject_tuples(res) == [("cv", "main.csv", 3, "NO_RATE"), ("cv", "main.csv", 4, "NO_RATE"),
                                  ("cv", "main.csv", 5, "NO_RATE"), ("cv", "main.csv", 6, "NO_RATE"),
                                  ("cv", "main.csv", 7, "NO_RATE")]
    assert output(res) == f"amount,currency,at,{AMOUNT_COL}\n" \
                          f"10.00,{OTHER},2024-03-01T00:00:00Z,20.00\n" \
                          f",{OTHER},2024-03-01T00:00:00Z,\n"
    assert counters(res, "cv") == (7, 2, 2, 0, 5)


@pytest.mark.reqs("R16")
def test_r16_same_valid_from_later_rate_wins(make, csv):
    main = [["10.00", OTHER, "2024-03-01T00:00:00Z"]]
    rates = [[OTHER, "2024-01-01T00:00:00Z", "2.0"], [OTHER, "2024-01-01T00:00:00Z", "3.0"]]
    p, inputs = _convert_pipeline(make, main, rates)
    res = run_result(p, inputs)
    assert output(res) == R.csv_dicts(_convert_expected(main, rates),
                                      ["amount", "currency", "at", AMOUNT_COL])
    assert output(res).endswith(",30.00\n")


@pytest.mark.reqs("R16")
def test_r16_null_amount_gives_null(make, csv):
    main = [["", OTHER, "2024-03-01T00:00:00Z"]]
    rates = [[OTHER, "2024-01-01T00:00:00Z", "2.0"]]
    p, inputs = _convert_pipeline(make, main, rates)
    res = run_result(p, inputs)
    assert res.rejects == []
    assert output(res) == f"amount,currency,at,{AMOUNT_COL}\n,{OTHER},2024-03-01T00:00:00Z,\n"
    assert counters(res, "cv") == (1, 1, 1, 0, 0)


@pytest.mark.reqs("R16")
def test_r16_result_is_rounded_to_two_decimals_half_even(make, csv):
    main = [["3.01", OTHER, "2024-03-01T00:00:00Z"], ["10.005", TARGET, "2024-03-01T00:00:00Z"]]
    rates = [[OTHER, "2024-01-01T00:00:00Z", "0.5"]]
    p, inputs = _convert_pipeline(make, main, rates)
    res = run_result(p, inputs)
    rows = output(res).splitlines()[1:]
    assert rows[0].endswith(",1.50")                 # 1.505 -> 1.50 (half-even)
    assert rows[1].endswith(",10.00")                # 10.005 -> 10.00 (half-even)


@pytest.mark.reqs("R16")
def test_r16_result_column_is_named_after_the_target(make, csv):
    main = [["10.00", OTHER, "2024-03-01T00:00:00Z"]]
    rates = [[OTHER, "2024-01-01T00:00:00Z", "2.0"]]
    p, inputs = _convert_pipeline(make, main, rates)
    res = run_result(p, inputs)
    assert output(res).splitlines()[0] == f"amount,currency,at,{AMOUNT_COL}"
    assert set(output(res).splitlines()[1].split(",")) == {"10.00", OTHER, "2024-03-01T00:00:00Z", "20.00"}


# ================================================================ R17 slowly changing dimension

SDIM = {"id": "int", "plan": "str", "valid_from": "timestamp", "valid_to": "timestamp"}
SIN = {"id": "int", "plan": "str"}
DIM_COLUMNS = ["id", "plan", "valid_from", "valid_to"]


def _scd2_pipeline(make, clock, current_raw, input_raw, schema_in=SIN, tracked=("plan",)):
    clock.set(NOW)
    steps = [reader("cur", "cur.csv", {**{c: SDIM[c] for c in DIM_COLUMNS}}),
             reader("r", "in.csv", schema_in),
             step("s", "scd2", input="r", key=["id"], tracked=list(tracked), current="cur"),
             writer("w")]
    inputs = {"cur.csv": R.csv(current_raw, list(SDIM)),
              "in.csv": R.csv(input_raw, list(schema_in))}
    return make(defn(*steps)), inputs


def _scd2_expected(current_raw, input_raw, schema_in=SIN, tracked=("plan",), columns=None):
    return R.scd2(_rows(schema_in, input_raw),
                  [{c: R.parse_cell(SDIM[c], v) for c, v in zip(DIM_COLUMNS, raw)}
                   for raw in current_raw],
                  ["id"], list(tracked), NOW, columns or DIM_COLUMNS)


@pytest.mark.reqs("R17")
def test_r17_new_key_starts_a_version_at_now(make, clock):
    current, incoming = [], [["1", "a"]]
    p, inputs = _scd2_pipeline(make, clock, current, incoming)
    res = run_result(p, inputs)
    assert output(res) == R.csv_dicts(_scd2_expected(current, incoming), DIM_COLUMNS)
    assert output(res) == "id,plan,valid_from,valid_to\n1,a,2024-03-01T00:00:00Z,\n"
    assert counters(res, "s") == (1, 1, 1, 0, 0)


@pytest.mark.reqs("R17")
def test_r17_unchanged_key_changes_nothing(make, clock):
    current = [["1", "a", "2024-01-01T00:00:00Z", ""]]
    incoming = [["1", "a"]]
    p, inputs = _scd2_pipeline(make, clock, current, incoming)
    res = run_result(p, inputs)
    assert output(res) == R.csv_dicts(_scd2_expected(current, incoming), DIM_COLUMNS)
    assert output(res) == "id,plan,valid_from,valid_to\n1,a,2024-01-01T00:00:00Z,\n"


@pytest.mark.reqs("R17")
def test_r17_changed_key_closes_the_current_version(make, clock):
    current = [["1", "a", "2024-01-01T00:00:00Z", ""]]
    incoming = [["1", "b"]]
    p, inputs = _scd2_pipeline(make, clock, current, incoming)
    res = run_result(p, inputs)
    assert output(res) == R.csv_dicts(_scd2_expected(current, incoming), DIM_COLUMNS)
    assert output(res) == ("id,plan,valid_from,valid_to\n"
                           "1,a,2024-01-01T00:00:00Z,2024-03-01T00:00:00Z\n"
                           "1,b,2024-03-01T00:00:00Z,\n")


@pytest.mark.reqs("R17")
def test_r17_repeated_keys_are_applied_in_input_order(make, clock):
    # Several rows with the same key: each closes the version opened by the previous one;
    # the versions share valid_from = now and keep their processing order.
    incoming = [["1", "a"], ["1", "b"], ["1", "c"]]
    p, inputs = _scd2_pipeline(make, clock, [], incoming)
    res = run_result(p, inputs)
    assert output(res) == R.csv_dicts(_scd2_expected([], incoming), DIM_COLUMNS)
    lines = output(res).splitlines()[1:]
    assert [ln.split(",")[:2] for ln in lines] == [["1", "a"], ["1", "b"], ["1", "c"]]
    assert lines[0].endswith("2024-03-01T00:00:00Z") and lines[1].endswith("2024-03-01T00:00:00Z")
    assert lines[2].endswith(",")
    assert counters(res, "s") == (3, 3, 3, 0, 0)


@pytest.mark.reqs("R17")
def test_r17_output_is_sorted_by_key_and_valid_from(make, clock):
    current = [["2", "x", "2024-01-01T00:00:00Z", ""],
               ["1", "a", "2024-01-01T00:00:00Z", ""]]
    incoming = []
    p, inputs = _scd2_pipeline(make, clock, current, incoming)
    res = run_result(p, inputs)
    assert output(res) == R.csv_dicts(_scd2_expected(current, incoming), DIM_COLUMNS)
    assert [row.split(",")[0] for row in output(res).splitlines()[1:]] == ["1", "2"]


@pytest.mark.reqs("R17")
def test_r17_any_tracked_column_change_starts_a_version(make, clock):
    schema_in = {"id": "int", "plan": "str", "tier": "str"}
    current = [["1", "a", "2024-01-01T00:00:00Z", ""]]
    incoming = [["1", "a", "gold"]]
    clock.set(NOW)
    steps = [reader("cur", "cur.csv", SDIM), reader("r", "in.csv", schema_in),
             step("s", "scd2", input="r", key=["id"], tracked=["plan", "tier"], current="cur"),
             writer("w")]
    res = run_result(make(defn(*steps)),
                     {"cur.csv": R.csv([["1", "a", "2024-01-01T00:00:00Z", ""]], list(SDIM)),
                      "in.csv": R.csv(incoming, list(schema_in))})
    columns = ["id", "plan", "tier", "valid_from", "valid_to"]
    expected = R.scd2(_rows(schema_in, incoming),
                      [{c: R.parse_cell(SDIM[c], v) for c, v in zip(DIM_COLUMNS, row)}
                       for row in [["1", "a", "2024-01-01T00:00:00Z", ""]]],
                      ["id"], ["plan", "tier"], NOW, columns)
    # output columns: key, tracked in the given order, valid_from, valid_to
    assert output(res).splitlines()[0] == "id,plan,tier,valid_from,valid_to"
    assert output(res) == R.csv_dicts(expected, columns)
    assert len(output(res).splitlines()) == 3
    assert output(res).splitlines()[1].endswith("2024-03-01T00:00:00Z")
    assert counters(res, "s") == (1, 2, 1, 0, 0)


@pytest.mark.reqs("R17")
def test_r17_new_changed_and_unchanged_in_one_run(make, clock):
    current = [["1", "a", "2024-01-01T00:00:00Z", ""],
               ["2", "b", "2024-01-01T00:00:00Z", ""]]
    incoming = [["1", "a"], ["2", "B"], ["3", "c"]]
    p, inputs = _scd2_pipeline(make, clock, current, incoming)
    res = run_result(p, inputs)
    assert output(res) == R.csv_dicts(_scd2_expected(current, incoming), DIM_COLUMNS)
    lines = output(res).splitlines()[1:]
    assert [ln.split(",")[:2] for ln in lines] == [["1", "a"], ["2", "b"], ["2", "B"], ["3", "c"]]


# ================================================================ R18 normalization

S18 = {"s": "str", "n": "int"}


def _normalize_case(make, csv, columns, raw):
    p = make(defn(reader("r", "a.csv", S18), step("n", "normalize", columns=columns), writer("w")))
    return run_result(p, {"a.csv": csv(raw, list(S18))})


@pytest.mark.reqs("R18")
def test_r18_trim_lower_and_upper(make, csv):
    raw = [["  Ab  ", "1"], ["CD", "2"], ["\tAb\r\n", "3"]]
    res = _normalize_case(make, csv, {"s": ["trim", "lower"]}, raw)
    assert output(res) == "s,n\nab,1\ncd,2\nab,3\n"
    res = _normalize_case(make, csv, {"s": ["upper"]}, raw)
    expected = [dict(row, s=R.normalize(row["s"], ["upper"])) for row in _rows(S18, raw)]
    assert output(res) == R.csv_dicts(expected, ["s", "n"])


@pytest.mark.reqs("R18")
def test_r18_operations_apply_in_list_order(make, csv):
    raw = [["Ab", "1"]]
    res = _normalize_case(make, csv, {"s": ["upper", "lower"]}, raw)
    assert output(res) == "s,n\nab,1\n"
    res = _normalize_case(make, csv, {"s": ["lower", "upper"]}, raw)
    assert output(res) == "s,n\nAB,1\n"


@pytest.mark.reqs("R18")
def test_r18_collapse_spaces_and_nfc(make, csv):
    raw = [["  a\t\tb  ", "1"], ["e\u0301", "2"]]
    res = _normalize_case(make, csv, {"s": ["collapse_spaces", "trim", "nfc"]}, raw)
    assert output(res) == "s,n\na b,1\n\u00e9,2\n"


@pytest.mark.reqs("R18")
def test_r18_null_and_non_str_values_are_untouched(make, csv):
    raw = [["", "7"], [" x ", "8"]]
    res = _normalize_case(make, csv, {"s": ["trim"], "n": ["trim"]}, raw)
    assert output(res) == "s,n\n,7\nx,8\n"


@pytest.mark.reqs("R18")
def test_r18_trim_removes_only_the_ends(make, csv):
    raw = [[" a\t b ", "1"]]
    res = _normalize_case(make, csv, {"s": ["trim"]}, raw)
    assert output(res) == "s,n\na\t b,1\n"


# ================================================================ R19 lookup tables

STAB = {"from": "str", "to": "str"}
SLK = {"c": "str", "v": "int"}


def _lookup_pipeline(make, table_raw, main_raw, **params):
    steps = [reader("t", "t.csv", STAB), reader("r", "main.csv", SLK),
             step("lk", "lookup", input="r", table="t", column="c", **params), writer("w")]
    return make(defn(*steps)), {"t.csv": R.csv(table_raw, list(STAB)),
                                "main.csv": R.csv(main_raw, list(SLK))}


def _lookup_expected(table_raw, main_raw, default=None):
    table = [{"from": f, "to": t} for f, t in table_raw]
    return [{**row, "o": R.lookup(row["c"], table, default)} for row in _rows(SLK, main_raw)]


@pytest.mark.reqs("R19")
def test_r19_first_matching_table_row_wins(make):
    table = [["a", "1"], ["a", "2"]]
    main = [["a", "10"]]
    p, inputs = _lookup_pipeline(make, table, main, output="o", default="d")
    res = run_result(p, inputs)
    assert output(res) == R.csv_dicts(_lookup_expected(table, main, "d"), ["c", "v", "o"])
    assert output(res) == "c,v,o\na,10,1\n"


@pytest.mark.reqs("R19")
def test_r19_no_match_uses_the_default(make):
    table = [["a", "1"]]
    main = [["z", "10"]]
    p, inputs = _lookup_pipeline(make, table, main, output="o", default="dflt")
    res = run_result(p, inputs)
    assert output(res) == "c,v,o\nz,10,dflt\n"


@pytest.mark.reqs("R19")
def test_r19_null_default_gives_null(make):
    table = [["a", "1"]]
    main = [["z", "10"]]
    p, inputs = _lookup_pipeline(make, table, main, output="o", default=None)
    res = run_result(p, inputs)
    assert output(res) == "c,v,o\nz,10,\n"


@pytest.mark.reqs("R19")
def test_r19_output_column_is_appended_and_input_kept(make):
    table = [["a", "1"], ["b", "2"]]
    main = [["a", "10"], ["b", "20"]]
    p, inputs = _lookup_pipeline(make, table, main, output="o", default=None)
    res = run_result(p, inputs)
    assert output(res) == R.csv_dicts(_lookup_expected(table, main, None), ["c", "v", "o"])
    assert output(res).splitlines()[0] == "c,v,o"


@pytest.mark.reqs("R19")
def test_r19_null_value_uses_the_default(make):
    table = [["a", "1"]]
    main = [["", "10"]]
    p, inputs = _lookup_pipeline(make, table, main, output="o", default="dflt")
    res = run_result(p, inputs)
    assert output(res) == "c,v,o\n,10,dflt\n"
    assert res.rejects == []


@pytest.mark.reqs("R19")
def test_r19_output_column_must_not_collide(make):
    # ``output`` is a new column appended to the input stream (R20's collision rule)
    table = [{"id": "int", "to": "str"}]
    p = make(defn(reader("t", "t.csv", table),
                  reader("r", "a.csv", {"id": "int"}),
                  step("l", "lookup", input="r", table="t", column="id", output="id")))
    assert has_code(p.validate(), "BAD_STEP")


@pytest.mark.reqs("R19")
def test_r19_unknown_table_step_is_an_issue(make):
    steps = [reader("r", "main.csv", SLK),
             step("lk", "lookup", input="r", table="nope", column="c", output="o")]
    assert has_code(make(defn(*steps)).validate(), "UNKNOWN_STEP")


# ================================================================ R20 split and explode

S20 = {"id": "int", "tags": "str"}


def _split_case(make, csv, raw):
    p = make(defn(reader("r", "a.csv", S20),
                  step("s", "split", column="tags", sep=",", into=["a", "b", "c"]), writer("w")))
    return run_result(p, {"a.csv": csv(raw, list(S20))})


@pytest.mark.reqs("R20")
def test_r20_split_fills_missing_parts_with_null(make, csv):
    raw = [["1", "x,y"]]
    res = _split_case(make, csv, raw)
    assert output(res) == 'id,tags,a,b,c\n1,"x,y",x,y,\n'


@pytest.mark.reqs("R20")
def test_r20_split_drops_extra_parts(make, csv):
    raw = [["1", "x,y,z,w"]]
    res = _split_case(make, csv, raw)
    assert output(res) == 'id,tags,a,b,c\n1,"x,y,z,w",x,y,z\n'


@pytest.mark.reqs("R20")
def test_r20_split_of_a_null_value_is_all_null(make, csv):
    raw = [["1", ""]]
    res = _split_case(make, csv, raw)
    assert output(res) == "id,tags,a,b,c\n1,,,,\n"
    assert res.rejects == []


@pytest.mark.reqs("R20")
def test_r20_split_new_column_names_must_not_collide(make):
    # ``into`` names are new columns appended to the input stream
    p = make(defn(reader("r", "a.csv", S20),
                  step("s", "split", column="tags", sep=",", into=["a", "id"])))
    assert has_code(p.validate(), "BAD_STEP")


@pytest.mark.reqs("R20")
def test_r20_explode_emits_parts_in_order(make, csv):
    raw = [["1", "x;y;z"]]
    p = make(defn(reader("r", "a.csv", S20), step("e", "explode", column="tags", sep=";"),
                  writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S20))})
    assert output(res) == "id,tags\n1,x\n1,y\n1,z\n"


@pytest.mark.reqs("R20")
def test_r20_explode_of_a_null_value_is_one_null_row(make, csv):
    p = make(defn(reader("r", "a.csv", S20), step("e", "explode", column="tags", sep=";"),
                  writer("w")))
    res = run_result(p, {"a.csv": csv([["1", ""]], list(S20))})
    assert output(res) == "id,tags\n1,\n"
    assert counters(res, "e") == (1, 1, 1, 0, 0)


@pytest.mark.reqs("R20")
def test_r20_explode_counters_reconcile(make, csv):
    p = make(defn(reader("r", "a.csv", S20), step("e", "explode", column="tags", sep=";"),
                  writer("w")))
    res = run_result(p, {"a.csv": csv([["1", "a;b"], ["2", "c"]], list(S20))})
    assert counters(res, "e") == (2, 3, 2, 0, 0)
    assert output(res) == "id,tags\n1,a\n1,b\n2,c\n"


# ================================================================ edges involving R09-R20

@pytest.mark.reqs("R11", "R08")
def test_edge_r11_r08_reader_key_then_join(make, csv):
    left = [["1", "first"], ["1", "second"]]
    right = [["1", "r1", "x"]]
    steps = [reader("l", "left.csv", SL, key=["id"], on_duplicate="first"),
             reader("rr", "right.csv", SR),
             step("j", "join", input="l", right="rr", on=[["id", "rid"]], how="inner"), writer("w")]
    res = _run(make, steps, {"left.csv": csv(left, list(SL)),
                             "right.csv": csv(right, list(SR))})
    assert output(res) == "id,name,name_r,code\n1,first,r1,x\n"
    assert counters(res, "l") == (2, 1, 1, 1, 0)


@pytest.mark.reqs("R11", "R18")
def test_edge_r11_r18_normalize_then_join(make, csv):
    left_schema = {"id": "int", "name": "str"}
    right_schema = {"rname": "str", "code": "str"}
    left = [["1", "  Alpha "], ["2", "beta"]]
    right = [["alpha", "A"], ["beta", "B"]]
    steps = [reader("l", "left.csv", left_schema),
             step("n", "normalize", input="l", columns={"name": ["trim", "lower"]}),
             reader("rr", "right.csv", right_schema),
             step("j", "join", input="n", right="rr", on=[["name", "rname"]], how="inner"),
             writer("w")]
    res = _run(make, steps, {"left.csv": csv(left, list(left_schema)),
                             "right.csv": csv(right, list(right_schema))})
    assert output(res) == "id,name,code\n1,alpha,A\n2,beta,B\n"


@pytest.mark.reqs("R11", "R19")
def test_edge_r11_r19_lookup_then_join(make, csv):
    main_schema = {"code": "str", "v": "int"}
    table = [["a", "1"], ["b", "2"]]
    right_schema = {"rid": "str", "label": "str"}
    right = [["1", "one"], ["2", "two"]]
    steps = [reader("t", "t.csv", STAB), reader("l", "main.csv", main_schema),
             step("lk", "lookup", input="l", table="t", column="code", output="id", default=None),
             reader("rr", "right.csv", right_schema),
             step("j", "join", input="lk", right="rr", on=[["id", "rid"]], how="inner"),
             writer("w")]
    res = _run(make, steps, {"t.csv": R.csv(table, list(STAB)),
                             "main.csv": R.csv([["a", "10"], ["b", "20"]], list(main_schema)),
                             "right.csv": R.csv(right, list(right_schema))})
    assert output(res) == "code,v,id,label\na,10,1,one\nb,20,2,two\n"


@pytest.mark.reqs("R13", "R08")
def test_edge_r13_r08_reader_key_then_dedupe(make, csv):
    schema = {"id": "int", "g": "str", "v": "int"}
    raw = [["1", "a", "5"], ["1", "a", "9"], ["2", "a", "7"], ["3", "b", "1"]]
    steps = [reader("r", "a.csv", schema, key=["id"], on_duplicate="first"),
             step("d", "dedupe", key=["g"], keep={"max": "v"}), writer("w")]
    res = run_result(make(defn(*steps)), {"a.csv": csv(raw, list(schema))})
    assert counters(res, "r") == (4, 3, 3, 1, 0)
    assert output(res) == "id,g,v\n2,a,7\n3,b,1\n"


@pytest.mark.reqs("R16", "R05")
def test_edge_r16_r05_formatted_timestamps_and_decimal_separator(make, csv):
    sep = R.C["decimal_sep"]
    amount_text = "10" + sep + "00"
    local = datetime.datetime(2024, 1, 1, 0, 0)
    valid_text = R.ts_fmt_text(local)
    main_schema = {"amount": {"type": "decimal", "decimal_sep": sep},
                   "currency": "str", "at": "timestamp"}
    rates_schema = {"currency": "str",
                    "valid_from": {"type": "timestamp", "format": R.C["ts_format"]},
                    "rate": "decimal"}
    steps = [reader("r", "main.csv", main_schema), reader("rates", "rates.csv", rates_schema),
             step("cv", "convert", input="r", amount="amount", currency="currency", at="at",
                  rates="rates", target=TARGET), writer("w")]
    res = run_result(make(defn(*steps)),
                     {"main.csv": R.csv([[amount_text, OTHER, "2024-03-01T00:00:00Z"]],
                                        list(main_schema)),
                      "rates.csv": R.csv([[OTHER, valid_text, "2.0"]], list(rates_schema))})
    rate = R.as_of_rate([{"currency": OTHER,
                          "valid_from": R.parse_ts_fmt(valid_text, R.C["ts_format"]),
                          "rate": Decimal("2.0")}], OTHER, R.parse_ts("2024-03-01T00:00:00Z"))
    expected = R.convert(R.parse_decimal(amount_text, sep), rate)
    assert output(res).splitlines()[1].endswith("," + str(expected))


@pytest.mark.reqs("R16", "R11")
def test_edge_r16_r11_convert_then_join(make, csv):
    main = [["10.00", OTHER, "2024-03-01T00:00:00Z"]]
    rates = [[OTHER, "2024-01-01T00:00:00Z", "2.0"]]
    left_schema = S16
    names_schema = {"code": "str", "label": "str"}
    steps = [reader("r", "main.csv", left_schema), reader("rates", "rates.csv", SRATES),
             step("cv", "convert", input="r", amount="amount", currency="currency", at="at",
                  rates="rates", target=TARGET),
             reader("nm", "names.csv", names_schema),
             step("j", "join", input="cv", right="nm", on=[["currency", "code"]], how="inner"),
             writer("w")]
    res = run_result(make(defn(*steps)),
                     {"main.csv": R.csv(main, list(left_schema)),
                      "rates.csv": R.csv(rates, list(SRATES)),
                      "names.csv": R.csv([[OTHER, "Other"]], list(names_schema))})
    assert output(res).splitlines()[0] == f"amount,currency,at,{AMOUNT_COL},label"
    assert output(res).splitlines()[1].endswith(",Other")


@pytest.mark.reqs("R17", "R28")
def test_edge_r17_r28_incremental_reader_feeds_scd2(make, clock):
    clock.set(NOW)
    schema_in = {"id": "int", "plan": "str", "ts": "timestamp"}
    steps = [reader("cur", "cur.csv", SDIM),
             reader("r", "in.csv", schema_in, incremental={"column": "ts"}),
             step("s", "scd2", input="r", key=["id"], tracked=["plan"], current="cur"),
             writer("w")]
    incoming = [["1", "a", "2024-02-01T00:00:00Z"]]
    res = run_result(make(defn(*steps), {}),
                     {"cur.csv": R.csv([], list(SDIM)),
                      "in.csv": R.csv(incoming, list(schema_in))})
    assert output(res) == "id,plan,valid_from,valid_to\n1,a,2024-03-01T00:00:00Z,\n"


@pytest.mark.reqs("R17", "R08")
def test_edge_r17_r08_keyed_input_before_scd2(make, clock):
    clock.set(NOW)
    steps = [reader("cur", "cur.csv", SDIM),
             reader("r", "in.csv", SIN, key=["id"], on_duplicate="first"),
             step("s", "scd2", input="r", key=["id"], tracked=["plan"], current="cur"),
             writer("w")]
    incoming = [["1", "a"], ["1", "b"]]
    res = run_result(make(defn(*steps)),
                     {"cur.csv": R.csv([], list(SDIM)),
                      "in.csv": R.csv(incoming, list(SIN))})
    assert output(res) == "id,plan,valid_from,valid_to\n1,a,2024-03-01T00:00:00Z,\n"
    assert counters(res, "r") == (2, 1, 1, 1, 0)


@pytest.mark.reqs("R14", "R06")
def test_edge_r14_r06_pivot_after_a_default_column(make, csv):
    schema = {"region": "str", "amount": "int", "kind": "str"}
    raw = [["a", "1"], ["b", "2"]]
    steps = [reader("r", "a.csv", schema, defaults={"kind": "x"}),
             step("p", "pivot", index="region", column="kind", value="amount", agg="sum"),
             writer("w")]
    res = run_result(make(defn(*steps)), {"a.csv": R.csv(raw, ["region", "amount"])})
    assert output(res) == "region,x\na,1\nb,2\n"


@pytest.mark.reqs("R14", "R31")
def test_edge_r14_r31_explain_includes_the_pivot_step(make):
    p = make(defn(reader("r", "a.csv", S14),
                  step("p", "pivot", index="region", column="kind", value="amount", agg="sum"),
                  writer("w")))
    plan = p.explain()
    plan_step = next(s for s in plan if s.step == "p")
    assert plan_step.op == "pivot"
    assert list(plan_step.inputs) == ["r"]


@pytest.mark.reqs("R31", "R09")
def test_edge_r31_r09_explain_reports_computed_column_types(make):
    columns = {"n": {"op": "*", "args": [{"col": "id"}, {"lit": 2, "type": "int"}]}}
    p = make(defn(reader("r", "a.csv", {"id": "int"}),
                  step("c", "compute", columns=columns), writer("w")))
    plan = p.explain()
    plan_step = next(s for s in plan if s.step == "c")
    assert list(plan_step.columns) == [("id", "int"), ("n", "int")]


@pytest.mark.reqs("R31", "R10")
def test_edge_r31_r10_explain_reports_group_columns(make):
    p = make(defn(reader("r", "a.csv", S10),
                  step("g", "group", by=["g"],
                       aggs={"n": {"fn": "count"}, "s": {"fn": "sum", "col": "v"}}), writer("w")))
    plan = p.explain()
    plan_step = next(s for s in plan if s.step == "g")
    assert list(plan_step.columns) == [("g", "str"), ("n", "int"), ("s", "int")]


@pytest.mark.reqs("R31", "R11")
def test_edge_r31_r11_explain_reports_join_columns(make):
    steps = _join_steps("inner")
    p = make(defn(*steps))
    plan = p.explain()
    plan_step = next(s for s in plan if s.step == "j")
    assert list(plan_step.columns) == [("id", "int"), ("name", "str"), ("name_r", "str"),
                                       ("code", "str")]


@pytest.mark.reqs("R10", "R09")
def test_edge_r10_r09_group_by_a_computed_column(make, csv):
    raw = [["1", "a"], ["1", "b"], ["2", "c"]]
    columns = {"bucket": {"op": "*", "args": [{"col": "id"}, {"lit": 2, "type": "int"}]}}
    steps = [reader("r", "a.csv", S09), step("c", "compute", columns=columns),
             step("g", "group", by=["bucket"], aggs={"n": {"fn": "count"}}), writer("w")]
    res = _run(make, steps, {"a.csv": csv(raw, list(S09))})
    rows = [{"id": i, "name": n} for i, n in ((1, "a"), (1, "b"), (2, "c"))]
    computed = [{"id": r["id"], "name": r["name"], "bucket": r["id"] * 2} for r in rows]
    expected = R.group(computed, ["bucket"], {"n": {"fn": "count"}})
    assert output(res) == R.csv_dicts(expected, ["bucket", "n"])
    assert output(res) == "bucket,n\n2,2\n4,1\n"


@pytest.mark.reqs("R10", "R15")
def test_edge_r10_r15_group_by_bucket_start(make, csv):
    raw = [["2024-05-17T13:05:00Z"], ["2024-05-17T13:55:00Z"], ["2024-05-17T14:10:00Z"]]
    p = make(defn(reader("r", "a.csv", S15), step("b", "bucket", ts="ts", size="1h"),
                  step("g", "group", by=["bucket_start"], aggs={"n": {"fn": "count"}}),
                  writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(S15))})
    rows = [{"ts": R.parse_ts(t), "bucket_start": R.bucket(R.parse_ts(t), "1h")} for (t,) in raw]
    expected = R.group(rows, ["bucket_start"], {"n": {"fn": "count"}})
    assert output(res) == R.csv_dicts(expected, ["bucket_start", "n"])
    assert output(res).splitlines()[1].split(",")[1] == "2"


@pytest.mark.reqs("R26", "R15")
def test_edge_r26_r15_partitioned_bucket_output(make, csv):
    raw = [["2024-01-01T00:10:00Z"], ["2024-01-02T00:20:00Z"]]
    p = make(defn(reader("r", "a.csv", S15), step("b", "bucket", ts="ts", size="1d"),
                  writer("w", "out/x.csv", partition_by="bucket_start")))
    res = run_result(p, {"a.csv": csv(raw, list(S15))})
    assert set(res.outputs) == {"out/bucket_start=2024-01-01/part.csv",
                                "out/bucket_start=2024-01-02/part.csv"}
    one = res.outputs["out/bucket_start=2024-01-01/part.csv"]
    # the partition column is not written inside the file
    assert one.splitlines()[0] == "ts"
    assert one.splitlines()[1] == "2024-01-01T00:10:00Z"


@pytest.mark.reqs("R27", "R10")
def test_edge_r27_r10_top_per_group_over_grouped_rows(make, csv):
    schema = {"g": "str", "k": "str", "v": "int"}
    raw = [["a", "x", "1"], ["a", "y", "2"], ["a", "z", "3"], ["b", "x", "4"], ["b", "y", "5"]]
    steps = [reader("r", "a.csv", schema),
             step("g", "group", by=["g", "k"], aggs={"n": {"fn": "count"}}),
             step("t", "top", by="n", n=1, group="g"), writer("w")]
    res = run_result(make(defn(*steps)), {"a.csv": csv(raw, list(schema))})
    lines = output(res).splitlines()
    assert lines[0] == "g,k,n"
    # one row per group of g, ordered by rank (groups ascending); ties resolved by input order
    assert lines[1:] == ["a,x,1", "b,x,1"]
    # rows outside the top n are filtered; the kept rows are one-to-one
    assert counters(res, "t") == (5, 2, 2, 3, 0)


@pytest.mark.reqs("R07", "R18")
def test_edge_r07_r18_allowed_spelling_then_lower(make, csv):
    schema = {"c": {"type": "str", "allowed": ["Alpha"], "ignore_case": True}}
    steps = [reader("r", "a.csv", schema),
             step("n", "normalize", columns={"c": ["lower"]}), writer("w")]
    res = run_result(make(defn(*steps)), {"a.csv": "c\naLPHa\n"})
    assert output(res) == "c\nalpha\n"


@pytest.mark.reqs("R12", "R15")
def test_edge_r12_r15_window_over_bucket_starts(make, csv):
    raw = [["2024-05-17T13:10:00Z", "1", "all"], ["2024-05-17T13:50:00Z", "2", "all"],
           ["2024-05-17T14:05:00Z", "3", "all"]]
    schema = {"ts": "timestamp", "v": "int", "c": "str"}
    fns = {"s": {"fn": "running_sum", "col": "v"}}
    steps = [reader("r", "a.csv", schema), step("b", "bucket", ts="ts", size="1h"),
             step("win", "window", partition=["c"], order=[["bucket_start", "asc"]], fns=fns),
             writer("w")]
    res = run_result(make(defn(*steps)), {"a.csv": csv(raw, list(schema))})
    rows = [{"ts": R.parse_ts(t), "v": int(v), "c": c, "bucket_start": R.bucket(R.parse_ts(t), "1h")}
            for t, v, c in raw]
    expected = R.window(rows, ["c"], [["bucket_start", "asc"]], fns)
    assert output(res) == R.csv_dicts(expected, ["ts", "v", "c", "bucket_start", "s"])


@pytest.mark.reqs("R12", "R13")
def test_edge_r12_r13_dedupe_then_window(make, csv):
    schema = {"k": "str", "g": "str", "v": "int"}
    raw = [["a", "x", "9"], ["a", "x", "3"], ["b", "x", "5"], ["c", "y", "1"]]
    fns = {"s": {"fn": "running_sum", "col": "v"}}
    steps = [reader("r", "a.csv", schema), step("d", "dedupe", key=["k"], keep={"max": "v"}),
             step("win", "window", partition=["g"], order=[["v", "asc"]], fns=fns), writer("w")]
    res = run_result(make(defn(*steps)), {"a.csv": csv(raw, list(schema))})
    rows = _rows(schema, raw)
    kept, _ = R.dedupe(rows, ["k"], {"max": "v"})
    expected = R.window(kept, ["g"], [["v", "asc"]], fns)
    assert output(res) == R.csv_dicts(expected, ["k", "g", "v", "s"])
    assert output(res) == "k,g,v,s\na,x,9,14\nb,x,5,5\nc,y,1,1\n"


@pytest.mark.reqs("R20", "R21")
def test_edge_r20_r21_explode_then_check(make, csv):
    steps = [reader("r", "a.csv", S20), step("e", "explode", column="tags", sep=";"),
             step("chk", "check", rules=[{"col": "tags", "rule": "not_null", "level": "error"}]),
             writer("w")]
    res = run_result(make(defn(*steps)), {"a.csv": csv([["1", "a;b"], ["2", ""]], list(S20))})
    assert output(res) == "id,tags\n1,a\n1,b\n"
    assert reject_tuples(res) == [("chk", "a.csv", 3, "CHECK_NOT_NULL")]


@pytest.mark.reqs("R05", "R15")
def test_edge_r05_r15_date_column_and_bucketed_timestamp(make, csv):
    schema = {"d": {"type": "date", "format": R.C["date_format"]}, "ts": "timestamp"}
    date_text = R.date_text(datetime.date(2024, 2, 29))
    ts_text = "2024-02-29T23:30:00Z"
    steps = [reader("r", "a.csv", schema), step("b", "bucket", ts="ts", size="1d"), writer("w")]
    res = run_result(make(defn(*steps)), {"a.csv": csv([[date_text, ts_text]], list(schema))})
    assert output(res) == "d,ts,bucket_start\n2024-02-29," + ts_text + ",2024-02-29T00:00:00Z\n"


@pytest.mark.reqs("R09", "R05")
def test_edge_r09_r05_compute_next_to_a_date_column(make, csv):
    schema = {"d": {"type": "date", "format": R.C["date_format"]}, "id": "int"}
    columns = {"quarter": {"op": "/", "args": [{"col": "id"}, {"lit": 4, "type": "int"}]}}
    steps = [reader("r", "a.csv", schema), step("c", "compute", columns=columns), writer("w")]
    res = run_result(make(defn(*steps)),
                     {"a.csv": csv([[R.date_text(datetime.date(2024, 3, 7)), "10"]], list(schema))})
    assert output(res) == "d,id,quarter\n2024-03-07,10," + str(R.div(10, 4)) + "\n"


@pytest.mark.reqs("R32", "R11")
def test_edge_r32_r11_join_before_its_inputs(make, csv):
    steps = [step("j", "join", input="l", right="rr", on=[["id", "rid"]], how="inner"),
             writer("w"), reader("l", "left.csv", SL), reader("rr", "right.csv", SR)]
    expected, cols = _join_expected([["1", "a"]], [["1", "r", "x"]], "inner")
    res = _run(make, steps, {"left.csv": csv([["1", "a"]], list(SL)),
                             "right.csv": csv([["1", "r", "x"]], list(SR))})
    assert output(res) == R.csv_dicts(expected, cols)


@pytest.mark.reqs("R32", "R16")
def test_edge_r32_r16_rates_declared_after_convert(make, csv):
    main = [["10.00", OTHER, "2024-03-01T00:00:00Z"]]
    rates = [[OTHER, "2024-01-01T00:00:00Z", "2.0"]]
    steps = [reader("r", "main.csv", S16),
             step("cv", "convert", input="r", amount="amount", currency="currency", at="at",
                  rates="rates", target=TARGET),
             writer("w"), reader("rates", "rates.csv", SRATES)]
    res = run_result(make(defn(*steps)),
                     {"main.csv": R.csv(main, list(S16)), "rates.csv": R.csv(rates, list(SRATES))})
    assert output(res) == R.csv_dicts(_convert_expected(main, rates),
                                      ["amount", "currency", "at", AMOUNT_COL])


@pytest.mark.reqs("R32", "R19")
def test_edge_r32_r19_table_declared_after_lookup(make, csv):
    table = [["a", "1"]]
    main = [["a", "10"]]
    steps = [reader("r", "main.csv", SLK),
             step("lk", "lookup", input="r", table="t", column="c", output="o", default="d"),
             writer("w"), reader("t", "t.csv", STAB)]
    res = run_result(make(defn(*steps)), {"main.csv": R.csv(main, list(SLK)),
                                         "t.csv": R.csv(table, list(STAB))})
    assert output(res) == "c,v,o\na,10,1\n"
