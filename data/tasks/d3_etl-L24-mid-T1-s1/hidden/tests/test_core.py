"""Core behaviour, present in every D3 task.

Tests use only the public API from the spec and compute expected values with ``formulas.Rules``.  Tests that
a requirement changes the meaning of carry ``absent(...)``; reject-expecting tests read the result through
``oracle.run_result`` so that R22 (reject threshold) does not change what they assert.
"""
import re

import pytest

from oracle import (R, cond, counters, defn, filter_step, has_code, output, reader, report_tuples,
                    reject_detail, reject_lines, reject_tuples, run_issues, run_result, select_step,
                    writer)


def _read_rows(schema, raw):
    """Parsed rows of a CSV input given as raw field lists (formula side of the reader)."""
    return [{c: R.parse_cell(t, v) for c, t, v in zip(schema, schema.values(), row)} for row in raw]


def _expected(schema, rows):
    return R.csv([[row[c] for c in schema] for row in rows], list(schema))


SID = {"id": "int", "name": "str"}


# ---------------------------------------------------------------- definition validation

def test_empty_pipeline_validates_and_runs(make):
    p = make(defn())
    assert p.validate() == []
    res = run_result(p, {})
    assert res.outputs == {} and res.rejects == [] and res.report == []


def test_duplicate_id(make):
    p = make(defn(reader("r", "a.csv", SID), reader("r", "b.csv", SID)))
    issues = p.validate()
    assert has_code(issues, "DUPLICATE_ID")
    assert issues[0].step == "r"


def test_bad_step_unknown_op(make):
    p = make(defn(reader("r", "a.csv", SID), {"id": "x", "op": "frobnicate"}))
    issues = p.validate()
    assert has_code(issues, "BAD_STEP") and issues[-1].step == "x"


def test_bad_step_missing_parameter(make):
    p = make(defn({"id": "r", "op": "read_csv", "path": "a.csv"}))
    assert has_code(p.validate(), "BAD_STEP")


def test_bad_step_unknown_parameter(make):
    p = make(defn(reader("r", "a.csv", SID, bogus=1)))
    assert has_code(p.validate(), "BAD_STEP")


def test_unknown_step(make):
    p = make(defn(reader("r", "a.csv", SID), select_step("s", ["id"], input="nope")))
    issues = p.validate()
    assert has_code(issues, "UNKNOWN_STEP") and issues[0].step == "s"


@pytest.mark.absent("R32")
def test_forward_reference_is_unknown_step(make):
    p = make(defn(select_step("s", ["id"], input="r"), reader("r", "a.csv", SID)))
    assert has_code(p.validate(), "UNKNOWN_STEP")


def test_unknown_column_in_select(make):
    p = make(defn(reader("r", "a.csv", SID), select_step("s", ["nope"])))
    issues = p.validate()
    assert has_code(issues, "UNKNOWN_COLUMN") and issues[0].step == "s"


def test_bad_type_in_condition(make):
    p = make(defn(reader("r", "a.csv", SID), filter_step("f", cond("id", "==", "1"))))
    assert has_code(p.validate(), "BAD_TYPE")


def test_run_raises_with_the_validate_issues(make, csv):
    p = make(defn(reader("r", "a.csv", SID), select_step("s", ["nope"])))
    inputs = {"a.csv": csv([["1", "x"]], list(SID))}
    assert [i.code for i in run_issues(p, inputs)] == [i.code for i in p.validate()]


def test_missing_input(make):
    p = make(defn(reader("r", "a.csv", SID), writer("w")))
    issues = run_issues(p, {})
    assert [(i.code, i.step) for i in issues] == [("MISSING_INPUT", "r")]


def test_validation_issues_come_before_missing_input(make):
    p = make(defn(reader("r", "a.csv", SID), select_step("s", ["nope"])))
    issues = run_issues(p, {})
    assert [i.code for i in issues] == [i.code for i in p.validate()]
    assert "MISSING_INPUT" not in [i.code for i in issues]


# ---------------------------------------------------------------- read_csv

def test_read_csv_parses_values_and_schema_order(make, csv):
    text = csv([["b", "2"], ["c", "3"]], ["name", "id"])       # file order differs from the schema
    p = make(defn(reader("r", "a.csv", SID), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == _expected(SID, _read_rows(SID, [["2", "b"], ["3", "c"]]))
    assert counters(res, "r") == (2, 2, 2, 0, 0)


def test_read_csv_header_order_does_not_matter(make, csv):
    schema = {"a": "int", "b": "int", "c": "int"}
    text = csv([["3", "1", "2"]], ["c", "a", "b"])
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == "a,b,c\n1,2,3\n"


def test_read_csv_rfc4180_quoting(make, csv):
    raw = [["1", 'x,y'], ["2", 'say "hi"'], ["3", "a\nb"]]
    text = csv(raw, ["id", "name"])
    p = make(defn(reader("r", "a.csv", SID), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == _expected(SID, _read_rows(SID, raw))


def test_read_csv_crlf_line_endings(make):
    text = 'id,name\r\n1,x\r\n2,y\r\n'
    p = make(defn(reader("r", "a.csv", SID), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == _expected(SID, _read_rows(SID, [["1", "x"], ["2", "y"]]))


@pytest.mark.absent("R06")
def test_read_csv_extra_columns_are_ignored(make):
    text = "id,name,extra\n1,x,z\n"
    p = make(defn(reader("r", "a.csv", SID), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == "id,name\n1,x\n"
    assert res.rejects == []


@pytest.mark.absent("R06")
def test_read_csv_missing_column_rejects_every_row(make):
    text = "id\n1\n2\n"
    p = make(defn(reader("r", "a.csv", SID), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert reject_tuples(res) == [("r", "a.csv", 2, "MISSING_COLUMN"),
                                  ("r", "a.csv", 3, "MISSING_COLUMN")]
    assert all("name" in rej.detail for rej in res.rejects)
    assert counters(res, "r") == (2, 0, 0, 0, 2)
    assert output(res) == "id,name\n"


def test_read_csv_bad_row_field_count(make, csv):
    text = csv([["1", "x"], ["2"], ["3", "y", "z"]], ["id", "name"])
    p = make(defn(reader("r", "a.csv", SID), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert [code for _, _, _, code in reject_tuples(res)] == ["BAD_ROW", "BAD_ROW"]
    assert reject_lines(res) == [3, 4]
    assert counters(res, "r") == (3, 1, 1, 0, 2)
    assert output(res) == "id,name\n1,x\n"


def test_read_csv_bad_value_names_the_column(make, csv):
    text = csv([["not-an-int", "x"]], ["id", "name"])
    p = make(defn(reader("r", "a.csv", SID), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert reject_tuples(res) == [("r", "a.csv", 2, "BAD_VALUE")]
    assert "id" in reject_detail(res, "BAD_VALUE")
    assert counters(res, "r") == (1, 0, 0, 0, 1)


def test_read_csv_line_numbers_count_physical_lines(make, csv):
    # the second record contains a quoted newline, so the following record starts on physical line 4
    text = csv([["1", "x\ny"], ["bad", "z"]], ["id", "name"])
    p = make(defn(reader("r", "a.csv", SID), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert counters(res, "r")[0] == 2                      # two data lines, not three
    assert reject_lines(res) == [4]


def test_read_csv_header_is_line_one(make, csv):
    text = csv([["bad", "x"]], ["id", "name"])
    res = run_result(make(defn(reader("r", "a.csv", SID), writer("w"))), {"a.csv": text})
    assert reject_lines(res) == [2]


def test_read_csv_rows_in_counts_data_lines(make, csv):
    text = csv([["1", "a"], ["2", "b"], ["3", "c"]], ["id", "name"])
    res = run_result(make(defn(reader("r", "a.csv", SID), writer("w"))), {"a.csv": text})
    assert counters(res, "r") == (3, 3, 3, 0, 0)


def test_read_csv_empty_field_is_null(make, csv):
    text = csv([["", ""], ["1", "x"]], ["id", "name"])
    res = run_result(make(defn(reader("r", "a.csv", SID), writer("w"))), {"a.csv": text})
    assert output(res) == "id,name\n,\n1,x\n"


# ---------------------------------------------------------------- values

def test_int_format_is_strict(make, csv):
    text = csv([["+1", "a"], ["1.0", "b"], [" 1", "c"], ["1 ", "d"], ["1e3", "e"], ["- 1", "f"]],
               ["id", "name"])
    res = run_result(make(defn(reader("r", "a.csv", SID), writer("w"))), {"a.csv": text})
    assert [code for _, _, _, code in reject_tuples(res)] == ["BAD_VALUE"] * 6
    assert counters(res, "r") == (6, 0, 0, 0, 6)


def test_decimal_keeps_written_scale(make, csv):
    schema = {"d": "decimal"}
    raw = [["12.50"], ["0.5"], ["-3.00"]]
    text = csv(raw, list(schema))
    res = run_result(make(defn(reader("r", "a.csv", schema), writer("w"))), {"a.csv": text})
    assert output(res) == 'd\n12.50\n0.5\n-3.00\n'


def test_timestamp_with_offset_converts_to_utc(make, csv):
    schema = {"t": "timestamp"}
    text = csv([["2024-01-15T10:00:00+02:00"], ["2024-01-15T10:00:00Z"]], list(schema))
    res = run_result(make(defn(reader("r", "a.csv", schema), writer("w"))), {"a.csv": text})
    assert output(res) == "t\n2024-01-15T08:00:00Z\n2024-01-15T10:00:00Z\n"


def test_naive_timestamp_depends_on_g2(make, csv):
    schema = {"t": "timestamp"}
    local = "2024-07-01T12:00:00"
    text = csv([[local]], list(schema))
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": text})
    if R.g2:
        assert output(res) == "t\n" + R.fmt_ts(R.parse_ts(local)) + "\n"
    else:
        assert reject_tuples(res) == [("r", "a.csv", 2, "BAD_VALUE")]


def test_str_keeps_text_verbatim(make, csv):
    text = csv([["1", "  spaced  "]], ["id", "name"])
    res = run_result(make(defn(reader("r", "a.csv", SID), writer("w"))), {"a.csv": text})
    assert output(res) == 'id,name\n1,  spaced  \n'


def test_null_literal(make, csv):
    schema = {"a": "int", "b": "str"}
    if R.null_literal is not None:
        raw = [[R.null_literal, R.null_literal]]
        text = csv(raw, list(schema))
        res = run_result(make(defn(reader("r", "a.csv", schema), writer("w"))), {"a.csv": text})
        assert output(res) == "a,b\n,\n"
    # an empty field is null for every configuration
    text = csv([["", ""]], list(schema))
    res = run_result(make(defn(reader("r", "a.csv", schema), writer("w"))), {"a.csv": text})
    assert output(res) == "a,b\n,\n"


def test_quoted_null_literal_is_text(make):
    if R.null_literal is None:
        pytest.skip("no null literal configured")
    # a quoted "NULL" is the text NULL: a valid str, an unparsable int (BAD_VALUE)
    text = 'a\n"' + R.null_literal + '"\n' + R.null_literal + '\n'
    res = run_result(make(defn(reader("r", "a.csv", {"a": "str"}), writer("w"))), {"a.csv": text})
    assert output(res) == "a\n" + R.null_literal + "\n\n"
    res = run_result(make(defn(reader("r", "a.csv", {"a": "int"}), writer("w"))), {"a.csv": text})
    assert reject_tuples(res) == [("r", "a.csv", 2, "BAD_VALUE")]
    assert "a" in res.rejects[0].detail
    assert output(res) == "a\n\n"


def test_null_written_as_an_empty_field(make, csv):
    schema = {"a": "int", "b": "decimal", "c": "str"}
    text = csv([["", "", ""]], list(schema))
    res = run_result(make(defn(reader("r", "a.csv", schema), writer("w"))), {"a.csv": text})
    assert output(res) == "a,b,c\n,,\n"


# ---------------------------------------------------------------- select

def test_select_orders_and_renames(make, csv):
    schema = {"a": "int", "b": "str", "c": "int"}
    text = csv([["1", "x", "2"]], list(schema))
    p = make(defn(reader("r", "a.csv", schema),
                  select_step("s", ["c", "b", "a"], rename={"b": "B"}),
                  writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == "c,B,a\n2,x,1\n"
    assert counters(res, "s") == (1, 1, 1, 0, 0)


def test_select_keeps_values_and_types(make, csv):
    schema = {"a": "int", "b": "decimal"}
    text = csv([["1", "2.50"]], list(schema))
    p = make(defn(reader("r", "a.csv", schema), select_step("s", ["b"]), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == "b\n2.50\n"


# ---------------------------------------------------------------- filter

def test_filter_int_comparisons(make, csv):
    raw = [["1", "a"], ["2", "b"], ["3", "c"]]
    typed = _read_rows(SID, raw)
    text = csv(raw, list(SID))
    for where in (cond("id", ">=", 2), cond("id", "<", 2), cond("id", "!=", 2)):
        kept = [r for r in typed if R.eval_cond(where, r)]
        p = make(defn(reader("r", "a.csv", SID), filter_step("f", where), writer("w")))
        res = run_result(p, {"a.csv": text})
        assert output(res) == _expected(SID, kept), where


def test_filter_and_or_not(make, csv):
    raw = [["1", "a"], ["2", "b"], ["3", "c"]]
    typed = _read_rows(SID, raw)
    text = csv(raw, list(SID))
    wheres = [
        {"and": [cond("id", ">", 1), cond("name", "!=", "c")]},
        {"or": [cond("id", "==", 1), cond("name", "==", "c")]},
        {"not": cond("name", "==", "b")},
    ]
    for where in wheres:
        kept = [r for r in typed if R.eval_cond(where, r)]
        p = make(defn(reader("r", "a.csv", SID), filter_step("f", where), writer("w")))
        assert output(run_result(p, {"a.csv": text})) == _expected(SID, kept), where


def test_filter_null_comparisons_are_false(make, csv):
    raw = [["1", "a"], ["", "b"], ["2", "c"]]
    typed = _read_rows(SID, raw)
    text = csv(raw, list(SID))
    for where in (cond("id", "==", 1), cond("id", "!=", 0), cond("id", "<", 99)):
        kept = [r for r in typed if R.eval_cond(where, r)]
        assert all(r["id"] is not None for r in kept)
        p = make(defn(reader("r", "a.csv", SID), filter_step("f", where), writer("w")))
        assert output(run_result(p, {"a.csv": text})) == _expected(SID, kept), where


def test_filter_not_of_null_comparison_is_true(make, csv):
    raw = [["1", "a"], ["", "b"]]
    typed = _read_rows(SID, raw)
    text = csv(raw, list(SID))
    where = {"not": cond("id", "==", 1)}
    kept = [r for r in typed if R.eval_cond(where, r)]
    p = make(defn(reader("r", "a.csv", SID), filter_step("f", where), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == _expected(SID, kept)
    assert counters(res, "f") == (2, 1, 1, 1, 0)


def test_filter_decimal_and_timestamp_literals_are_strings(make, csv):
    schema = {"d": "decimal", "t": "timestamp"}
    raw = [["1.50", "2024-01-01T00:00:00Z"], ["3.00", "2024-06-01T00:00:00Z"]]
    typed = _read_rows(schema, raw)
    text = csv(raw, list(schema))
    where = cond("d", ">", "2.00")
    kept = [r for r in typed if R.eval_cond(where, r)]
    p = make(defn(reader("r", "a.csv", schema), filter_step("f", where), writer("w")))
    assert output(run_result(p, {"a.csv": text})) == _expected(schema, kept)
    # a non-string literal for a decimal column is a type mismatch
    bad = make(defn(reader("r", "a.csv", schema), filter_step("f", cond("d", ">", 2.0))))
    assert has_code(bad.validate(), "BAD_TYPE")


def test_filter_counts_filtered(make, csv):
    text = csv([["1", "a"], ["2", "b"], ["3", "c"]], list(SID))
    p = make(defn(reader("r", "a.csv", SID), filter_step("f", cond("id", ">=", 3)), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert counters(res, "f") == (3, 1, 1, 2, 0)


# ---------------------------------------------------------------- write_csv

def test_write_csv_exact_bytes(make, csv):
    raw = [["1", 'a,b'], ["2", 'q"q']]
    typed = _read_rows(SID, raw)
    text = csv(raw, list(SID))
    res = run_result(make(defn(reader("r", "a.csv", SID), writer("w"))), {"a.csv": text})
    assert output(res) == R.csv([[r[c] for c in SID] for r in typed], list(SID))
    assert output(res) == 'id,name\n1,"a,b"\n2,"q""q"\n'
    # every line, including the last, ends with \n and line endings are \n
    assert output(res).endswith("\n") and "\r" not in output(res)


def test_write_csv_empty_stream_writes_the_header(make, csv):
    text = csv([["1", "a"]], list(SID))
    p = make(defn(reader("r", "a.csv", SID), filter_step("f", cond("id", "==", 99)), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == "id,name\n"
    assert output(res).endswith("\n")


def test_write_csv_columns_subset(make, csv):
    schema = {"a": "int", "b": "str", "c": "int"}
    text = csv([["1", "x", "2"]], list(schema))
    p = make(defn(reader("r", "a.csv", schema), writer("w", columns=["c", "a"])))
    assert output(run_result(p, {"a.csv": text})) == "c,a\n2,1\n"


def test_write_csv_passes_the_stream_on(make, csv):
    text = csv([["1", "x"]], list(SID))
    p = make(defn(reader("r", "a.csv", SID), writer("w1", "one.csv"), writer("w2", "two.csv")))
    res = run_result(p, {"a.csv": text})
    assert output(res, "one.csv") == output(res, "two.csv") == "id,name\n1,x\n"
    assert counters(res, "w1") == (1, 1, 1, 0, 0)


def test_outputs_are_text_files(make, csv):
    text = csv([["1", "x"]], list(SID))
    res = run_result(make(defn(reader("r", "a.csv", SID), writer("w"))), {"a.csv": text})
    assert set(res.outputs) == {"out.csv"}
    assert all(isinstance(v, str) for v in res.outputs.values())


# ---------------------------------------------------------------- report and order

def test_report_order_and_counters(make, csv):
    text = csv([["1", "a"], ["2", "b"]], list(SID))
    p = make(defn(reader("r", "a.csv", SID), filter_step("f", cond("id", ">", 1)), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert [r[0] for r in report_tuples(res)] == ["r", "f", "w"]
    assert report_tuples(res) == [R.counters("r", 2, 2), R.counters("f", 2, 1, 1), R.counters("w", 1, 1)]


def test_default_input_is_the_previous_step(make, csv):
    text = csv([["1", "a"], ["2", "b"]], list(SID))
    p = make(defn(reader("r", "a.csv", SID), filter_step("f", cond("id", "==", 2)), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == _expected(SID, [r for r in _read_rows(SID, [["1", "a"], ["2", "b"]])
                                          if r["id"] == 2])


def test_rows_keep_their_input_order(make, csv):
    raw = [["3", "c"], ["1", "a"], ["2", "b"]]
    text = csv(raw, list(SID))
    res = run_result(make(defn(reader("r", "a.csv", SID), writer("w"))), {"a.csv": text})
    assert output(res) == _expected(SID, _read_rows(SID, raw))
