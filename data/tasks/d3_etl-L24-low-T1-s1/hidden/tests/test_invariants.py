"""Global rules G1-G5 (only the selected ones run)."""
import datetime

import pytest

from oracle import (R, cond, counters, defn, filter_step, output, reader, reject_lines, reject_tuples,
                    report_tuples, run_result, step, writer)


def _run(make, definition, inputs):
    return run_result(make(definition), inputs)


# ---------------------------------------------------------------- G1 null semantics

@pytest.mark.inv("G1")
def test_g1_empty_field_is_null_for_every_type(make, csv):
    schema = {"i": "int", "s": "str", "d": "decimal", "t": "timestamp"}
    text = csv([["", "", "", ""]], list(schema))
    res = _run(make, defn(reader("r", "a.csv", schema), writer("w")), {"a.csv": text})
    assert res.rejects == []
    assert output(res) == "i,s,d,t\n,,,\n"


@pytest.mark.inv("G1")
def test_g1_null_comparisons_are_false(make, csv):
    schema = {"i": "int"}
    raw = [["1"], ["2"], [""]]
    rows = [{c: R.parse_cell(t, v) for c, t, v in zip(schema, schema.values(), row)} for row in raw]
    text = csv(raw, list(schema))
    keeps = {}
    for op, literal in (("==", 1), ("!=", 1), ("<", 2), (">=", 2)):
        where = cond("i", op, literal)
        kept = [r for r in rows if R.eval_cond(where, r)]
        res = _run(make, defn(reader("r", "a.csv", schema), filter_step("f", where), writer("w")),
                   {"a.csv": text})
        keeps[op] = output(res)
        assert keeps[op] == R.csv([[r["i"]] for r in kept], list(schema)), (op, literal)
    # the null row compares false for every operator, also for `!=`
    assert keeps["=="] == "i\n1\n"
    assert keeps["!="] == "i\n2\n"
    assert keeps["<"] == "i\n1\n"
    assert keeps[">="] == "i\n2\n"


@pytest.mark.inv("G1")
def test_g1_null_is_written_as_an_empty_field(make, csv):
    schema = {"i": "int", "s": "str"}
    text = csv([["", ""], ["1", "x"]], list(schema))
    res = _run(make, defn(reader("r", "a.csv", schema), writer("w")), {"a.csv": text})
    assert output(res) == "i,s\n,\n1,x\n"


@pytest.mark.inv("G1")
def test_g1_null_is_not_a_reject(make, csv):
    schema = {"i": "int", "s": "str", "d": "decimal"}
    text = csv([["", "", ""]], list(schema))
    res = _run(make, defn(reader("r", "a.csv", schema), writer("w")), {"a.csv": text})
    assert counters(res, "r") == (1, 1, 1, 0, 0)
    assert res.rejects == []


# ---------------------------------------------------------------- G2 time

@pytest.mark.inv("G2")
def test_g2_offsets_are_converted_to_utc(make, csv):
    schema = {"t": "timestamp"}
    raw = [["2024-01-15T10:00:00+02:00"], ["2024-01-15T10:00:00-05:00"], ["2024-01-15T10:00:00Z"]]
    text = csv(raw, list(schema))
    res = _run(make, defn(reader("r", "a.csv", schema), writer("w")), {"a.csv": text})
    expected = [R.fmt_ts(R.parse_ts(row[0])) for row in raw]
    assert output(res) == "t\n" + "".join(t + "\n" for t in expected)


@pytest.mark.inv("G2")
def test_g2_naive_timestamp_is_read_in_the_zone(make, csv):
    schema = {"t": "timestamp"}
    local = "2024-07-01T12:00:00"
    text = csv([[local]], list(schema))
    res = _run(make, defn(reader("r", "a.csv", schema), writer("w")), {"a.csv": text})
    assert output(res) == "t\n" + R.fmt_ts(R.parse_ts(local)) + "\n"


@pytest.mark.inv("G2")
def test_g2_ambiguous_local_time_takes_the_first_occurrence(make, csv):
    probes = R.dst_probes()
    schema = {"t": "timestamp"}
    if probes is None or probes["ambiguous"] is None:
        local = "2024-01-01T12:00:00"
        text = csv([[local]], list(schema))
        res = _run(make, defn(reader("r", "a.csv", schema), writer("w")), {"a.csv": text})
        assert output(res) == "t\n" + R.fmt_ts(R.parse_ts(local)) + "\n"
    else:
        local = probes["ambiguous"]
        text = csv([[local.isoformat(sep="T")]], list(schema))
        res = _run(make, defn(reader("r", "a.csv", schema), writer("w")), {"a.csv": text})
        assert output(res) == "t\n" + R.fmt_ts(probes["ambiguous_utc"]) + "\n"


@pytest.mark.inv("G2")
def test_g2_nonexistent_local_time_is_bad_value(make, csv):
    probes = R.dst_probes()
    schema = {"t": "timestamp"}
    if probes is None or probes["nonexistent"] is None:
        bad = "2024-02-30T12:00:00"                 # no such calendar date, whatever the zone
    else:
        bad = probes["nonexistent"].isoformat(sep="T")
    text = csv([[bad]], list(schema))
    res = _run(make, defn(reader("r", "a.csv", schema), writer("w")), {"a.csv": text})
    assert reject_tuples(res) == [("r", "a.csv", 2, "BAD_VALUE")]
    assert counters(res, "r") == (1, 0, 0, 0, 1)


@pytest.mark.inv("G2")
def test_g2_filter_compares_in_utc(make, csv):
    schema = {"t": "timestamp"}
    raw = [["2024-01-01T10:00:00+02:00"], ["2024-01-01T10:00:00Z"]]
    text = csv(raw, list(schema))
    where = cond("t", "==", "2024-01-01T08:00:00Z")
    res = _run(make, defn(reader("r", "a.csv", schema), filter_step("f", where), writer("w")),
               {"a.csv": text})
    assert output(res) == "t\n2024-01-01T08:00:00Z\n"


@pytest.mark.inv("G2")
def test_g2_every_written_timestamp_is_utc_z(make, csv):
    schema = {"t": "timestamp"}
    raw = [["2024-03-31T01:30:00+01:00"], ["2024-03-31T03:30:00+02:00"]]
    text = csv(raw, list(schema))
    res = _run(make, defn(reader("r", "a.csv", schema), writer("w")), {"a.csv": text})
    assert output(res) == "t\n2024-03-31T00:30:00Z\n2024-03-31T01:30:00Z\n"


# ---------------------------------------------------------------- G3 deterministic order

@pytest.mark.inv("G3")
def test_g3_same_pipeline_twice_gives_the_same_result(make, csv):
    raw = [["3", "c"], ["1", "a"], ["bad", "b"]]
    text = csv(raw, ["id", "name"])
    p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}),
                  filter_step("f", cond("id", ">", 1)), writer("w")))
    a = run_result(p, {"a.csv": text})
    b = run_result(p, {"a.csv": text})
    assert a.outputs == b.outputs
    assert reject_tuples(a) == reject_tuples(b)
    assert report_tuples(a) == report_tuples(b)


@pytest.mark.inv("G3")
def test_g3_fresh_pipelines_agree(make, csv):
    raw = [["3", "c"], ["1", "a"], ["2", "b"]]
    text = csv(raw, ["id", "name"])
    definition = defn(reader("r", "a.csv", {"id": "int", "name": "str"}), writer("w"))
    a = _run(make, definition, {"a.csv": text})
    b = _run(make, definition, {"a.csv": text})
    assert a.outputs == b.outputs == {"out.csv": R.csv(_read(raw), ["id", "name"])}


def _read(raw):
    return [[R.parse_int(i), n] for i, n in raw]


@pytest.mark.inv("G3")
def test_g3_row_order_is_input_order(make, csv):
    raw = [["3", "c"], ["1", "a"], ["2", "b"]]
    text = csv(raw, ["id", "name"])
    res = _run(make, defn(reader("r", "a.csv", {"id": "int", "name": "str"}), writer("w")),
               {"a.csv": text})
    assert output(res) == "id,name\n3,c\n1,a\n2,b\n"


@pytest.mark.inv("G3")
def test_g3_rejects_come_in_input_order(make, csv):
    text = csv([["bad", "a"], ["1", "b"], ["worse", "c"]], ["id", "name"])
    res = _run(make, defn(reader("r", "a.csv", {"id": "int", "name": "str"}), writer("w")),
               {"a.csv": text})
    assert [line for _, _, line, _ in reject_tuples(res)] == [2, 4]


# ---------------------------------------------------------------- G4 no crash, no silent loss

@pytest.mark.inv("G4")
def test_g4_bad_rows_never_stop_the_run(make, csv):
    raw = [["1", "a"], ["bad", "b"], ["2"], ["3", "c"]]
    text = csv(raw, ["id", "name"])
    res = _run(make, defn(reader("r", "a.csv", {"id": "int", "name": "str"}), writer("w")),
               {"a.csv": text})
    assert output(res) == "id,name\n1,a\n3,c\n"
    assert [code for _, _, _, code in reject_tuples(res)] == ["BAD_VALUE", "BAD_ROW"]


@pytest.mark.inv("G4")
def test_g4_reject_codes_are_from_the_closed_list(make, csv):
    schema = {"id": "int", "name": "str"}
    text = csv([["bad", "a"], ["1"], ["2", "b"]], list(schema))
    res = _run(make, defn(reader("r", "a.csv", schema), writer("w")), {"a.csv": text})
    assert {r.code for r in res.rejects} <= R.reject_codes()


@pytest.mark.inv("G4")
def test_g4_rejects_name_source_and_line(make, csv):
    text = csv([["bad", "a"]], ["id", "name"])
    res = _run(make, defn(reader("r", "a.csv", {"id": "int", "name": "str"}), writer("w")),
               {"a.csv": text})
    for rej in res.rejects:
        assert rej.source == "a.csv"
        assert rej.line == 2
        assert rej.step == "r"


@pytest.mark.inv("G4")
def test_g4_every_input_row_is_accounted_for(make, csv):
    text = csv([["1", "a"], ["bad", "b"], ["3", "c"], ["4", "d"], ["5", "e"]], ["id", "name"])
    p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}),
                  filter_step("f", cond("id", ">", 3)), writer("w")))
    res = run_result(p, {"a.csv": text})
    last = res.report[-1]
    total_filtered = sum(r.filtered for r in res.report)
    assert last.rows_out + total_filtered + len(res.rejects) == 5
    assert output(res) == "id,name\n4,d\n5,e\n"


# ---------------------------------------------------------------- G5 reconciliation

@pytest.mark.inv("G5")
def test_g5_per_step_identity(make, csv):
    text = csv([["1", "a"], ["bad", "b"], ["3", "c"]], ["id", "name"])
    p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}),
                  filter_step("f", cond("id", ">", 1)), writer("w")))
    res = run_result(p, {"a.csv": text})
    for r in res.report:
        assert r.rows_in == r.rows_used + r.filtered + r.rejected, r.step
        # one row per input row: rows_used and rows_out coincide
        assert r.rows_used == r.rows_out, r.step


@pytest.mark.inv("G5")
@pytest.mark.reqs("R10", "R11", "R14", "R20")
def test_g5_rows_used_of_reshaping_steps(make, csv):
    # group: every input row contributes; one output row per group
    g_schema = {"g": "str", "v": "int"}
    p = make(defn(reader("r", "g.csv", g_schema),
                  step("grp", "group", by=["g"], aggs={"n": {"fn": "count"}}), writer("w")))
    res = run_result(p, {"g.csv": csv([["a", "1"], ["a", "2"], ["b", "3"]], list(g_schema))})
    assert counters(res, "grp") == (3, 2, 3, 0, 0)
    # inner join: left rows without a match are filtered; right rows are not in rows_in
    l_schema = {"id": "int", "name": "str"}
    r_schema = {"rid": "int", "code": "str"}
    p = make(defn(reader("l", "l.csv", l_schema), reader("rr", "r.csv", r_schema),
                  step("j", "join", input="l", right="rr", on=[["id", "rid"]], how="inner"),
                  writer("w")))
    res = run_result(p, {"l.csv": csv([["1", "a"], ["2", "b"]], list(l_schema)),
                         "r.csv": csv([["2", "x"]], list(r_schema))})
    assert counters(res, "j") == (2, 1, 1, 1, 0)
    # left join: nothing is filtered
    p = make(defn(reader("l", "l.csv", l_schema), reader("rr", "r.csv", r_schema),
                  step("j", "join", input="l", right="rr", on=[["id", "rid"]], how="left"),
                  writer("w")))
    res = run_result(p, {"l.csv": csv([["1", "a"], ["2", "b"]], list(l_schema)),
                          "r.csv": csv([["2", "x"]], list(r_schema))})
    assert counters(res, "j") == (2, 2, 2, 0, 0)
    # pivot: rows with a null pivot column are filtered, the rest are used
    pv_schema = {"region": "str", "kind": "str", "amount": "int"}
    p = make(defn(reader("r", "p.csv", pv_schema),
                  step("pv", "pivot", index="region", column="kind", value="amount", agg="sum"),
                  writer("w")))
    res = run_result(p, {"p.csv": csv([["a", "x", "1"], ["a", "", "2"], ["b", "x", "3"]],
                                      list(pv_schema))})
    assert counters(res, "pv") == (3, 2, 2, 1, 0)
    # unpivot: one input row contributes; it expands to one row per listed column
    up_schema = {"id": "int", "a": "int", "b": "int"}
    p = make(defn(reader("r", "u.csv", up_schema),
                  step("up", "unpivot", keep=["id"], columns=["a", "b"],
                       name_col="f", value_col="v"), writer("w")))
    res = run_result(p, {"u.csv": csv([["1", "10", "20"], ["2", "30", "40"]], list(up_schema))})
    assert counters(res, "up") == (2, 4, 2, 0, 0)
    # explode: one input row contributes, the output has one row per part
    e_schema = {"id": "int", "tags": "str"}
    p = make(defn(reader("r", "e.csv", e_schema), step("ex", "explode", column="tags", sep=";"),
                  writer("w")))
    res = run_result(p, {"e.csv": csv([["1", "a;b"], ["2", "c"]], list(e_schema))})
    assert counters(res, "ex") == (2, 3, 2, 0, 0)


@pytest.mark.inv("G5")
@pytest.mark.reqs("R17")
def test_g5_rows_used_of_scd2(make, clock, csv):
    clock.set(datetime.datetime(2024, 3, 1, tzinfo=datetime.timezone.utc))
    dim = {"id": "int", "plan": "str", "valid_from": "timestamp", "valid_to": "timestamp"}
    inc = {"id": "int", "plan": "str"}
    p = make(defn(reader("cur", "cur.csv", dim), reader("r", "in.csv", inc),
                  step("s", "scd2", input="r", key=["id"], tracked=["plan"], current="cur"),
                  writer("w")))
    res = run_result(p, {"cur.csv": csv([], list(dim)),
                         "in.csv": csv([["1", "a"], ["2", "b"]], list(inc))})
    # two input rows used; the dimension has two output rows
    assert counters(res, "s") == (2, 2, 2, 0, 0)


@pytest.mark.inv("G5")
def test_g5_reader_counters(make, csv):
    text = csv([["1", "a"], ["bad", "b"], ["2", "c"], ["3", "d"]], ["id", "name"])
    res = _run(make, defn(reader("r", "a.csv", {"id": "int", "name": "str"}), writer("w")),
               {"a.csv": text})
    assert counters(res, "r") == (4, 3, 3, 0, 1)


@pytest.mark.inv("G5")
def test_g5_writer_does_not_drop(make, csv):
    text = csv([["1", "a"], ["2", "b"]], ["id", "name"])
    res = _run(make, defn(reader("r", "a.csv", {"id": "int", "name": "str"}), writer("w")),
               {"a.csv": text})
    assert counters(res, "w") == (2, 2, 2, 0, 0)


@pytest.mark.inv("G5")
def test_g5_whole_run_identity(make, csv):
    text = csv([["1", "a"], ["bad", "b"], ["3", "c"], ["4", "d"]], ["id", "name"])
    p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}),
                  filter_step("f", cond("id", ">=", 3)), writer("w")))
    res = run_result(p, {"a.csv": text})
    out_rows = len(output(res).strip().splitlines()) - 1
    filtered = sum(r.filtered for r in res.report)
    assert out_rows == 2
    assert counters(res, "r")[1] + len(res.rejects) == 4
    assert out_rows + filtered + len(res.rejects) == 4
