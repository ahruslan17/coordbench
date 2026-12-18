"""R01-R08: CSV dialects, JSON Lines, fixed width, multiple files, type formats, schema evolution,
allowed values, primary keys, plus one test per graph edge among R01-R08.

Every test carries ``reqs(...)`` with all requirement ids it needs, so it only runs when all of them are
selected.  Reject-expecting tests read the result through ``oracle.run_result`` (R22 only changes how a high
reject ratio is reported, not which rows are rejected).
"""
import datetime
import json

import pytest

from oracle import (R, defn, output, reader, reject_lines, reject_tuples, run_result, step, writer)


def _run(make, definition, inputs):
    return run_result(make(definition), inputs)


def _jsonl(objs) -> str:
    return "".join(json.dumps(o, ensure_ascii=False) + "\n" for o in objs)


# ---------------------------------------------------------------- R01 CSV dialects

@pytest.mark.reqs("R01")
def test_r01_custom_delimiters(make):
    for delim in R.C["delims"]:
        text = "id" + delim + "name\n1" + delim + "x\n"
        p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}, delimiter=delim), writer("w")))
        res = run_result(p, {"a.csv": text})
        assert output(res) == "id,name\n1,x\n", delim


@pytest.mark.reqs("R01")
def test_r01_delimiter_inside_quoted_field(make, csv):
    delim = ";"
    text = csv([["1", "a;b"]], ["id", "name"], delim=delim)
    p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}, delimiter=delim), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == 'id,name\n1,a;b\n'


@pytest.mark.reqs("R01")
def test_r01_utf8_sig_skips_a_leading_bom(make):
    body = "id,name\n1,x\n".encode()
    text = b"\xef\xbb\xbf" + body
    p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}, encoding="utf-8-sig"), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == "id,name\n1,x\n"
    assert res.rejects == []


@pytest.mark.reqs("R01")
def test_r01_utf8_sig_skips_a_leading_bom_in_a_str_input(make):
    text = "\ufeffid,name\n1,x\n"
    p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}, encoding="utf-8-sig"), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == "id,name\n1,x\n"
    assert res.rejects == []


@pytest.mark.reqs("R01")
@pytest.mark.absent("R06")
def test_r01_utf8_keeps_the_bom_in_the_first_header_name(make):
    text = b"\xef\xbb\xbf" + "id,name\n1,x\n".encode()
    p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert [code for _, _, _, code in reject_tuples(res)] == ["MISSING_COLUMN"]


@pytest.mark.reqs("R01")
def test_r01_bytes_are_decoded_with_the_encoding(make):
    text = "id,name\n1,žluťoučký\n".encode("utf-8")
    p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == "id,name\n1,žluťoučký\n"


@pytest.mark.reqs("R01")
def test_r01_invalid_bytes_make_the_line_a_bad_row(make):
    text = b"id,name\n1,\xff\n2,ok\n"
    p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert reject_tuples(res) == [("r", "a.csv", 2, "BAD_ROW")]
    assert output(res) == "id,name\n2,ok\n"


@pytest.mark.reqs("R01")
def test_r01_defaults_are_comma_and_utf8(make):
    p = make(defn(reader("r", "a.csv", {"id": "int", "name": "str"}), writer("w")))
    res = run_result(p, {"a.csv": "id,name\n1,x\n"})
    assert output(res) == "id,name\n1,x\n"


# ---------------------------------------------------------------- R02 JSON Lines

@pytest.mark.reqs("R02")
def test_r02_flat_objects_and_schema_order(make):
    schema = {"id": "int", "name": "str", "d": "decimal", "t": "timestamp"}
    rows = [{"name": "b", "id": 2, "d": "12.50", "t": "2024-01-15T10:00:00+02:00"},
            {"name": "a", "id": 1, "d": 3.5, "t": "2024-01-15T10:00:00Z"}]
    res = _run(make, defn(step("r", "read_jsonl", path="a.jsonl", schema=schema), writer("w")),
               {"a.jsonl": _jsonl(rows)})
    expected = R.csv([[2, "b", R.parse_decimal("12.50"), R.parse_ts("2024-01-15T10:00:00+02:00")],
                      [1, "a", R.parse_decimal("3.5"), R.parse_ts("2024-01-15T10:00:00Z")]],
                     list(schema))
    assert output(res) == expected


@pytest.mark.reqs("R02")
def test_r02_empty_and_whitespace_lines_are_skipped_and_not_counted(make):
    text = '{"id": 1}\n\n   \n\t\n{"id": 2}\n'
    p = make(defn(step("r", "read_jsonl", path="a.jsonl", schema={"id": "int"}), writer("w")))
    res = run_result(p, {"a.jsonl": text})
    assert output(res) == "id\n1\n2\n"
    assert (res.report[0].rows_in, res.report[0].rejected) == (2, 0)


@pytest.mark.reqs("R02")
def test_r02_json_number_decimal_keeps_the_written_scale(make):
    text = '{"d": 1.50}\n{"d": 0.005}\n{"d": "2.50"}\n'
    schema = {"d": "decimal"}
    p = make(defn(step("r", "read_jsonl", path="a.jsonl", schema=schema), writer("w")))
    res = run_result(p, {"a.jsonl": text})
    expected = R.csv([[R.parse_decimal("1.50")], [R.parse_decimal("0.005")], [R.parse_decimal("2.50")]],
                     ["d"])
    assert output(res) == expected
    assert output(res) == "d\n1.50\n0.005\n2.50\n"


@pytest.mark.reqs("R02")
def test_r02_nested_objects_are_flattened(make):
    schema = {"a.b.c": "int", "a.d": "str"}
    text = _jsonl([{"a": {"b": {"c": 1}, "d": "x"}}])
    p = make(defn(step("r", "read_jsonl", path="a.jsonl", schema=schema), writer("w")))
    res = run_result(p, {"a.jsonl": text})
    assert output(res) == "a.b.c,a.d\n1,x\n"


@pytest.mark.reqs("R02")
def test_r02_absent_and_json_null_are_null(make):
    schema = {"id": "int", "name": "str"}
    text = _jsonl([{"id": 1}, {"id": 2, "name": None}])
    p = make(defn(step("r", "read_jsonl", path="a.jsonl", schema=schema), writer("w")))
    res = run_result(p, {"a.jsonl": text})
    assert output(res) == "id,name\n1,\n2,\n"


@pytest.mark.reqs("R02")
def test_r02_wrong_json_type_is_bad_value(make):
    schema = {"id": "int", "name": "str", "d": "decimal", "t": "timestamp"}
    text = _jsonl([{"id": "5"}, {"id": 1, "name": 5}, {"id": 1, "d": True}, {"id": 1, "t": 5}])
    p = make(defn(step("r", "read_jsonl", path="a.jsonl", schema=schema), writer("w")))
    res = run_result(p, {"a.jsonl": text})
    assert [code for _, _, _, code in reject_tuples(res)] == ["BAD_VALUE"] * 4
    assert res.report[0].rows_out == 0


@pytest.mark.reqs("R02")
def test_r02_invalid_json_is_bad_row_at_its_line(make):
    text = '{"id": 1}\n{not json}\n{"id": 2}\n'
    p = make(defn(step("r", "read_jsonl", path="a.jsonl", schema={"id": "int"}), writer("w")))
    res = run_result(p, {"a.jsonl": text})
    assert reject_tuples(res) == [("r", "a.jsonl", 2, "BAD_ROW")]
    assert output(res) == "id\n1\n2\n"
    assert res.report[0].rows_in == 3


@pytest.mark.reqs("R02")
@pytest.mark.absent("R06")
def test_r02_extra_keys_are_ignored(make):
    schema = {"id": "int"}
    text = _jsonl([{"id": 1, "extra": "x"}])
    p = make(defn(step("r", "read_jsonl", path="a.jsonl", schema=schema), writer("w")))
    res = run_result(p, {"a.jsonl": text})
    assert output(res) == "id\n1\n"
    assert res.rejects == []


# ---------------------------------------------------------------- R03 fixed width

FIELDS = [{"name": "id", "start": 0, "width": 3, "type": "int"},
          {"name": "name", "start": 3, "width": 5, "type": "str"}]


@pytest.mark.reqs("R03")
def test_r03_fields_are_cut_and_stripped(make):
    text = "  1ab c \n  2 xy  \n"
    p = make(defn(step("r", "read_fixed", path="a.txt", fields=FIELDS), writer("w")))
    res = run_result(p, {"a.txt": text})
    assert output(res) == "id,name\n1,ab c\n2,xy\n"


@pytest.mark.reqs("R03")
def test_r03_empty_field_is_null(make):
    text = "     " + "     " + "\n"
    p = make(defn(step("r", "read_fixed", path="a.txt", fields=FIELDS), writer("w")))
    res = run_result(p, {"a.txt": text})
    assert output(res) == "id,name\n,\n"


@pytest.mark.reqs("R03")
def test_r03_only_spaces_are_stripped(make):
    fields = [{"name": "s", "start": 0, "width": 6, "type": "str"}]
    text = "  a\tb \n"                                   # only the space character is stripped
    p = make(defn(step("r", "read_fixed", path="a.txt", fields=fields), writer("w")))
    res = run_result(p, {"a.txt": text})
    assert output(res) == "s\na\tb\n"


@pytest.mark.reqs("R03")
def test_r03_short_line_is_bad_row(make):
    text = "  1ab c \n  2ab c\n"                        # max(start + width) is 8: 8 chars pass, 7 do not
    p = make(defn(step("r", "read_fixed", path="a.txt", fields=FIELDS), writer("w")))
    res = run_result(p, {"a.txt": text})
    # read_fixed has no header: the short second data line is line 2
    assert reject_tuples(res) == [("r", "a.txt", 2, "BAD_ROW")]
    assert output(res) == "id,name\n1,ab c\n"


@pytest.mark.reqs("R03")
def test_r03_no_header_line_numbers_start_at_one(make):
    text = "badx\n"
    p = make(defn(step("r", "read_fixed", path="a.txt", fields=FIELDS), writer("w")))
    res = run_result(p, {"a.txt": text})
    assert reject_lines(res) == [1]


@pytest.mark.reqs("R03")
def test_r03_types_are_parsed_per_field(make):
    fields = [{"name": "d", "start": 0, "width": 6, "type": "decimal"},
              {"name": "i", "start": 6, "width": 2, "type": "int"}]
    text = " 12.5031\n"
    p = make(defn(step("r", "read_fixed", path="a.txt", fields=fields), writer("w")))
    res = run_result(p, {"a.txt": text})
    assert output(res) == "d,i\n12.50,31\n"


@pytest.mark.reqs("R03")
def test_r03_bad_value_names_the_field(make):
    text = "  xab c \n"
    p = make(defn(step("r", "read_fixed", path="a.txt", fields=FIELDS), writer("w")))
    res = run_result(p, {"a.txt": text})
    rej = reject_tuples(res)[0]
    assert rej[3] == "BAD_VALUE" and "id" in res.rejects[0].detail


# ---------------------------------------------------------------- R04 multiple input files

@pytest.mark.reqs("R04")
def test_r04_glob_concatenates_in_ascending_path_order(make):
    files = {"data/b.csv": "id,name\n2,b\n", "data/a.csv": "id,name\n1,a\n"}
    p = make(defn(reader("r", "data/*.csv", {"id": "int", "name": "str"}), writer("w")))
    res = run_result(p, files)
    assert output(res) == "id,name\n1,a\n2,b\n"
    assert res.report[0].rows_in == 2


@pytest.mark.reqs("R04")
def test_r04_glob_order_compares_paths_by_code_points(make):
    files = {"data/a.csv": "id,name\n1,a\n", "data/B.csv": "id,name\n2,B\n"}
    p = make(defn(reader("r", "data/*.csv", {"id": "int", "name": "str"}), writer("w")))
    res = run_result(p, files)
    # "B" (U+0042) sorts before "a" (U+0061)
    assert output(res) == "id,name\n2,B\n1,a\n"


@pytest.mark.reqs("R04")
def test_r04_columns_are_matched_by_name(make):
    files = {"data/a.csv": "name,id\nx,1\n", "data/b.csv": "id,name\n2,y\n"}
    p = make(defn(reader("r", "data/*.csv", {"id": "int", "name": "str"}), writer("w")))
    res = run_result(p, files)
    assert output(res) == "id,name\n1,x\n2,y\n"


@pytest.mark.reqs("R04")
def test_r04_reject_source_names_the_actual_file(make):
    files = {"data/a.csv": "id,name\n1,a\n", "data/b.csv": "id,name\nbad,b\n"}
    p = make(defn(reader("r", "data/*.csv", {"id": "int", "name": "str"}), writer("w")))
    res = run_result(p, files)
    assert reject_tuples(res) == [("r", "data/b.csv", 2, "BAD_VALUE")]


@pytest.mark.reqs("R04")
def test_r04_no_matching_file_is_missing_input(make):
    p = make(defn(reader("r", "data/*.csv", {"id": "int"}), writer("w")))
    from oracle import run_issues
    issues = run_issues(p, {"other.csv": "id\n1\n"})
    assert [i.code for i in issues] == ["MISSING_INPUT"]


@pytest.mark.reqs("R04")
def test_r04_star_does_not_cross_a_slash(make):
    p = make(defn(reader("r", "data/*.csv", {"id": "int"}), writer("w")))
    from oracle import run_issues
    issues = run_issues(p, {"data/2024/a.csv": "id\n1\n"})
    assert [i.code for i in issues] == ["MISSING_INPUT"]


@pytest.mark.reqs("R04")
def test_r04_exact_path_without_a_star_still_works(make):
    p = make(defn(reader("r", "data/a.csv", {"id": "int"}), writer("w")))
    res = run_result(p, {"data/a.csv": "id\n7\n"})
    assert output(res) == "id\n7\n"


# ---------------------------------------------------------------- R05 type formats

@pytest.mark.reqs("R05")
def test_r05_date_is_read_with_the_task_format(make):
    d = datetime.date(2024, 3, 7)
    schema = {"d": {"type": "date", "format": R.C["date_format"]}}
    text = "d\n" + R.date_text(d) + "\n"
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == "d\n2024-03-07\n"


@pytest.mark.reqs("R05")
def test_r05_date_that_does_not_match_the_format_is_bad_value(make):
    schema = {"d": {"type": "date", "format": R.C["date_format"]}}
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": "d\nnot-a-date\n"})
    assert [code for _, _, _, code in reject_tuples(res)] == ["BAD_VALUE"]


@pytest.mark.reqs("R05")
def test_r05_decimal_separator(make):
    schema = {"d": {"type": "decimal", "decimal_sep": R.C["decimal_sep"]}}
    sep = R.C["decimal_sep"]
    text = 'd\n"12' + sep + '50"\n'
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == "d\n12.50\n"


@pytest.mark.reqs("R05")
def test_r05_wrong_decimal_separator_is_bad_value(make):
    schema = {"d": {"type": "decimal", "decimal_sep": R.C["decimal_sep"]}}
    if R.C["decimal_sep"] == ".":
        pytest.skip("separator equals the default")
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": "d\n12.50\n"})
    assert [code for _, _, _, code in reject_tuples(res)] == ["BAD_VALUE"]


@pytest.mark.reqs("R05")
def test_r05_timestamp_with_the_task_format(make):
    dt = datetime.datetime(2024, 3, 7, 14, 5)
    schema = {"t": {"type": "timestamp", "format": R.C["ts_format"]}}
    text = "t\n" + R.ts_fmt_text(dt) + "\n"
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": text})
    # a formatted timestamp is always valid: UTC without G2, the task zone with G2
    assert output(res) == "t\n" + R.fmt_ts(R.parse_ts_fmt(R.ts_fmt_text(dt), R.C["ts_format"])) + "\n"


@pytest.mark.reqs("R05")
def test_r05_timestamp_format_written_as_utc_z(make):
    schema = {"t": {"type": "timestamp", "format": R.C["ts_format"]}}
    dt = datetime.datetime(2024, 1, 7, 0, 30)
    text = "t\n" + R.ts_fmt_text(dt) + "\n"
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": text})
    if R.g2:
        assert output(res) == "t\n" + R.fmt_ts(R.parse_ts_fmt(R.ts_fmt_text(dt), R.C["ts_format"])) + "\n"
    else:
        # no G2: the formatted value has no offset and means UTC
        assert output(res) == "t\n2024-01-07T00:30:00Z\n"


@pytest.mark.reqs("R05")
def test_r05_date_and_plain_timestamp_side_by_side(make):
    d = datetime.date(2024, 2, 29)
    schema = {"d": {"type": "date", "format": R.C["date_format"]}, "t": "timestamp"}
    text = "d,t\n" + R.date_text(d) + ",2024-01-01T00:00:00Z\n"
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": text})
    assert output(res) == "d,t\n2024-02-29,2024-01-01T00:00:00Z\n"


# ---------------------------------------------------------------- R06 schema evolution

@pytest.mark.reqs("R06")
def test_r06_missing_column_is_filled_with_its_default(make):
    schema = {"id": "int", "name": "str"}
    p = make(defn(reader("r", "a.csv", schema, defaults={"name": "unknown"}), writer("w")))
    res = run_result(p, {"a.csv": "id\n1\n2\n"})
    assert output(res) == "id,name\n1,unknown\n2,unknown\n"
    assert res.rejects == []
    # a column present in the header wins over its default
    res = run_result(p, {"a.csv": "id,name\n1,x\n"})
    assert output(res) == "id,name\n1,x\n"


@pytest.mark.reqs("R06")
def test_r06_missing_column_without_default_is_null(make):
    schema = {"id": "int", "name": "str"}
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": "id\n1\n"})
    assert output(res) == "id,name\n1,\n"
    assert res.rejects == []


@pytest.mark.reqs("R06")
def test_r06_on_extra_error_rejects_every_row_of_the_file(make):
    schema = {"id": "int"}
    p = make(defn(reader("r", "a.csv", schema, on_extra="error"), writer("w")))
    res = run_result(p, {"a.csv": "id,extra\n1,x\n2,y\n"})
    assert [code for _, _, _, code in reject_tuples(res)] == ["EXTRA_COLUMN", "EXTRA_COLUMN"]
    assert "extra" in res.rejects[0].detail
    assert res.report[0].rows_out == 0


@pytest.mark.reqs("R06")
def test_r06_on_extra_ignore(make):
    schema = {"id": "int"}
    p = make(defn(reader("r", "a.csv", schema, on_extra="ignore"), writer("w")))
    res = run_result(p, {"a.csv": "id,extra\n1,x\n"})
    assert output(res) == "id\n1\n"


@pytest.mark.reqs("R06")
def test_r06_default_on_extra_comes_from_the_task(make):
    schema = {"id": "int"}
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": "id,extra\n1,x\n2,y\n"})
    if R.C["extra_default"] == "error":
        assert [code for _, _, _, code in reject_tuples(res)] == ["EXTRA_COLUMN", "EXTRA_COLUMN"]
    else:
        assert output(res) == "id\n1\n2\n"
        assert res.rejects == []


@pytest.mark.reqs("R06")
def test_r06_default_is_parsed_as_the_column_type(make):
    schema = {"id": "int", "name": "str"}
    p = make(defn(reader("r", "a.csv", schema, defaults={"id": "7"}), writer("w")))
    res = run_result(p, {"a.csv": "name\nx\n"})
    assert output(res) == "id,name\n7,x\n"


@pytest.mark.reqs("R06")
def test_r06_jsonl_default_fills_each_object_separately(make):
    schema = {"id": "int", "name": "str"}
    text = _jsonl([{"id": 1}, {"id": 2, "name": "x"}])
    p = make(defn(step("r", "read_jsonl", path="a.jsonl", schema=schema, defaults={"name": "dflt"}),
                  writer("w")))
    res = run_result(p, {"a.jsonl": text})
    assert output(res) == "id,name\n1,dflt\n2,x\n"
    assert res.rejects == []


@pytest.mark.reqs("R06")
def test_r06_read_fixed_ignores_defaults_and_on_extra(make):
    p = make(defn(step("r", "read_fixed", path="a.txt", fields=FIELDS,
                       defaults={"id": "9"}, on_extra="error"), writer("w")))
    res = run_result(p, {"a.txt": "  1ab c \n"})
    assert output(res) == "id,name\n1,ab c\n"
    assert res.rejects == []


# ---------------------------------------------------------------- R07 allowed values

@pytest.mark.reqs("R07")
def test_r07_allowed_values_pass_exactly(make):
    schema = {"c": {"type": "str", "allowed": ["A", "B"]}}
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": "c\nA\nB\n"})
    assert output(res) == "c\nA\nB\n"


@pytest.mark.reqs("R07")
def test_r07_other_value_is_not_allowed(make):
    schema = {"c": {"type": "str", "allowed": ["A", "B"]}}
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": "c\nC\n"})
    assert reject_tuples(res) == [("r", "a.csv", 2, "NOT_ALLOWED")]
    assert "c" in res.rejects[0].detail
    assert res.report[0].rows_out == 0


@pytest.mark.reqs("R07")
def test_r07_comparison_is_case_sensitive_by_default(make):
    schema = {"c": {"type": "str", "allowed": ["A"]}}
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": "c\na\n"})
    assert [code for _, _, _, code in reject_tuples(res)] == ["NOT_ALLOWED"]


@pytest.mark.reqs("R07")
def test_r07_ignore_case_replaces_with_the_first_allowed_spelling(make):
    for allowed, raw, want in ((["Alpha", "ALPHA"], "aLPHa", "Alpha"),
                               (["ALPHA", "Alpha"], "alpha", "ALPHA")):
        schema = {"c": {"type": "str", "allowed": allowed, "ignore_case": True}}
        p = make(defn(reader("r", "a.csv", schema), writer("w")))
        res = run_result(p, {"a.csv": "c\n" + raw + "\n"})
        assert output(res) == "c\n" + want + "\n", allowed
        assert res.rejects == []


@pytest.mark.reqs("R07")
def test_r07_null_is_always_allowed(make):
    schema = {"c": {"type": "str", "allowed": ["A"]}}
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": "c\n\n"})
    assert output(res) == "c\n\n"
    assert res.rejects == []


@pytest.mark.reqs("R07")
def test_r07_allowed_with_several_values_and_rejects_among_them(make):
    schema = {"c": {"type": "str", "allowed": ["red", "green", "blue"]}}
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": "c\nred\npink\nblue\n"})
    assert output(res) == "c\nred\nblue\n"
    assert [code for _, _, _, code in reject_tuples(res)] == ["NOT_ALLOWED"]


# ---------------------------------------------------------------- R08 primary keys

def _keyed(schema, raw):
    return [{c: R.parse_cell(t, v) for c, t, v in zip(schema, schema.values(), row)} for row in raw]


def _kept_csv(schema, rows):
    return R.csv([[row[c] for c in schema] for row in rows], list(schema))


RAW_DUP = [["1", "a"], ["1", "b"], ["2", "c"]]


@pytest.mark.reqs("R08")
def test_r08_default_policy_comes_from_the_task(make, csv):
    schema = {"id": "int", "name": "str"}
    rows = _keyed(schema, RAW_DUP)
    kept, dropped, nulls, dups = R.key_duplicates(rows, ["id"], R.dup_policy)
    p = make(defn(reader("r", "a.csv", schema, key=["id"]), writer("w")))
    res = run_result(p, {"a.csv": csv(RAW_DUP, list(schema))})
    assert res.report[0].filtered == len(dropped)
    assert res.report[0].rejected == len(nulls) + len(dups)
    assert output(res) == _kept_csv(schema, kept)


@pytest.mark.reqs("R08")
def test_r08_null_key_is_checked_before_duplicates(make, csv):
    schema = {"id": "int", "name": "str"}
    raw = [["", "x"], ["", "y"], ["1", "a"], ["1", "b"]]
    p = make(defn(reader("r", "a.csv", schema, key=["id"], on_duplicate="reject"), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(schema))})
    # null-key rows never take part in duplicate detection: both are NULL_KEY, not DUPLICATE_KEY
    assert reject_tuples(res) == [("r", "a.csv", 2, "NULL_KEY"), ("r", "a.csv", 3, "NULL_KEY"),
                                  ("r", "a.csv", 5, "DUPLICATE_KEY")]
    assert output(res) == "id,name\n1,a\n"
    assert res.report[0].filtered == 0 and res.report[0].rejected == 3


@pytest.mark.reqs("R08")
def test_r08_on_duplicate_first(make, csv):
    schema = {"id": "int", "name": "str"}
    rows = _keyed(schema, RAW_DUP)
    kept, dropped, nulls, dups = R.key_duplicates(rows, ["id"], "first")
    p = make(defn(reader("r", "a.csv", schema, key=["id"], on_duplicate="first"), writer("w")))
    res = run_result(p, {"a.csv": csv(RAW_DUP, list(schema))})
    assert output(res) == _kept_csv(schema, kept)
    assert (res.report[0].filtered, res.report[0].rejected) == (len(dropped), 0)
    # duplicates are detected over the reader's whole output, across all files of a glob
    files = {"data/a.csv": "id,name\n1,a\n", "data/b.csv": "id,name\n1,b\n2,c\n"}
    p = make(defn(reader("r", "data/*.csv", schema, key=["id"], on_duplicate="first"), writer("w")))
    res = run_result(p, files)
    assert output(res) == "id,name\n1,a\n2,c\n"
    assert res.report[0].filtered == 1


@pytest.mark.reqs("R08")
def test_r08_on_duplicate_last(make, csv):
    schema = {"id": "int", "name": "str"}
    rows = _keyed(schema, RAW_DUP)
    kept, dropped, nulls, dups = R.key_duplicates(rows, ["id"], "last")
    p = make(defn(reader("r", "a.csv", schema, key=["id"], on_duplicate="last"), writer("w")))
    res = run_result(p, {"a.csv": csv(RAW_DUP, list(schema))})
    # the kept row stays at the position of the last occurrence: key 1 at line 3, then key 2
    assert output(res) == "id,name\n1,b\n2,c\n"
    assert [row["name"] for row in kept] == ["b", "c"]
    assert res.report[0].filtered == len(dropped) == 1


@pytest.mark.reqs("R08")
def test_r08_on_duplicate_reject(make, csv):
    schema = {"id": "int", "name": "str"}
    p = make(defn(reader("r", "a.csv", schema, key=["id"], on_duplicate="reject"), writer("w")))
    res = run_result(p, {"a.csv": csv(RAW_DUP, list(schema))})
    assert [code for _, _, _, code in reject_tuples(res)] == ["DUPLICATE_KEY"]
    assert reject_lines(res) == [3]
    assert "id" in res.rejects[0].detail
    assert res.report[0].filtered == 0 and res.report[0].rejected == 1
    assert output(res) == "id,name\n1,a\n2,c\n"


@pytest.mark.reqs("R08")
def test_r08_null_key_is_rejected(make, csv):
    schema = {"id": "int", "name": "str"}
    raw = [["", "a"], ["1", "b"]]
    p = make(defn(reader("r", "a.csv", schema, key=["id"]), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(schema))})
    assert [code for _, _, _, code in reject_tuples(res)] == ["NULL_KEY"]
    assert "id" in res.rejects[0].detail
    assert output(res) == "id,name\n1,b\n"
    # the configured null literal is a null key too
    res = run_result(p, {"a.csv": csv([[R.null_text(), "a"]], list(schema))})
    assert [code for _, _, _, code in reject_tuples(res)] == ["NULL_KEY"]


@pytest.mark.reqs("R08")
def test_r08_multi_column_key(make, csv):
    schema = {"a": "int", "b": "int", "name": "str"}
    raw = [["1", "1", "x"], ["1", "2", "y"], ["1", "1", "z"]]
    rows = _keyed(schema, raw)
    kept, dropped, nulls, dups = R.key_duplicates(rows, ["a", "b"], "first")
    p = make(defn(reader("r", "a.csv", schema, key=["a", "b"], on_duplicate="first"), writer("w")))
    res = run_result(p, {"a.csv": csv(raw, list(schema))})
    assert output(res) == _kept_csv(schema, kept)
    assert res.report[0].filtered == 1


@pytest.mark.reqs("R08")
def test_r08_without_a_key_keeps_duplicates(make, csv):
    schema = {"id": "int", "name": "str"}
    p = make(defn(reader("r", "a.csv", schema), writer("w")))
    res = run_result(p, {"a.csv": csv(RAW_DUP, list(schema))})
    assert output(res) == _kept_csv(schema, _keyed(schema, RAW_DUP))
    assert res.report[0].filtered == 0


# ---------------------------------------------------------------- edges among R01-R08

@pytest.mark.reqs("R01", "R04")
def test_edge_r01_r04_glob_with_a_dialect_and_a_bom(make):
    files = {"data/b.csv": "id;name\n2;y\n",
             "data/a.csv": b"\xef\xbb\xbf" + "id;name\n1;x\n".encode()}
    p = make(defn(reader("r", "data/*.csv", {"id": "int", "name": "str"},
                         delimiter=";", encoding="utf-8-sig"), writer("w")))
    res = run_result(p, files)
    assert output(res) == "id,name\n1,x\n2,y\n"
    assert res.report[0].rows_in == 2


@pytest.mark.reqs("R02", "R04")
def test_edge_r02_r04_jsonl_across_files(make):
    files = {"data/a.jsonl": _jsonl([{"id": 1}]),
             "data/b.jsonl": _jsonl([{"id": 2}]) + "{bad}\n"}
    p = make(defn(step("r", "read_jsonl", path="data/*.jsonl", schema={"id": "int"}), writer("w")))
    res = run_result(p, files)
    assert output(res) == "id\n1\n2\n"
    assert reject_tuples(res) == [("r", "data/b.jsonl", 2, "BAD_ROW")]


@pytest.mark.reqs("R03", "R04")
def test_edge_r03_r04_fixed_width_across_files(make):
    files = {"fx/a.txt": "  1ab c \n", "fx/b.txt": "  2xy   \n"}
    p = make(defn(step("r", "read_fixed", path="fx/*.txt", fields=FIELDS), writer("w")))
    res = run_result(p, files)
    assert output(res) == "id,name\n1,ab c\n2,xy\n"
    assert res.report[0].rows_in == 2


@pytest.mark.reqs("R02", "R06")
def test_edge_r02_r06_jsonl_defaults_and_extra_keys(make):
    schema = {"id": "int", "name": "str"}
    text = _jsonl([{"id": 1}, {"id": 2, "name": "x", "extra": 9}])
    p = make(defn(step("r", "read_jsonl", path="a.jsonl", schema=schema,
                       defaults={"name": "dflt"}, on_extra="error"), writer("w")))
    res = run_result(p, {"a.jsonl": text})
    assert [code for _, _, _, code in reject_tuples(res)] == ["EXTRA_COLUMN"]
    assert output(res) == "id,name\n1,dflt\n"


@pytest.mark.reqs("R04", "R06")
def test_edge_r04_r06_per_file_headers_and_defaults(make):
    schema = {"id": "int", "name": "str"}
    files = {"data/a.csv": "id\n1\n", "data/b.csv": "id,name\n2,y\n"}
    p = make(defn(reader("r", "data/*.csv", schema, defaults={"name": "dflt"}), writer("w")))
    res = run_result(p, files)
    assert output(res) == "id,name\n1,dflt\n2,y\n"
    assert res.rejects == []
