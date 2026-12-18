"""Worked examples for domain D3 (declarative ETL pipeline engine).

Every expected value is computed by ``formulas.Rules`` from the task constants or is a literal fact
stated by the spec text; nothing here runs an implementation.  ``examples(S, C)`` returns a dict with
the key ``"CORE"`` plus one key per selected requirement.

Each example is a pair: a Markdown sentence for ``spec.md`` and a pytest test for the starting
repository's ``tests/test_examples.py``.  The tests use only the public API (``Pipeline``,
``PipelineError``, the result types) through the ``pkg`` and ``clock`` fixtures of the generated
``conftest.py``.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("d3_example_formulas", HERE / "formulas.py")
_formulas = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _formulas
_spec.loader.exec_module(_formulas)
Rules = _formulas.Rules

TASK_REQS = [f"R{i:02d}" for i in range(1, 33)]
UTC = timezone.utc


@dataclass
class Example:
    text: str
    test: str


# ---------------------------------------------------------------- code helpers

def _inline(text: str) -> str:
    return str(text).replace("\r", "\\r").replace("\n", "\\n")


def _csv_txt(text: str) -> str:
    return "`" + _inline(text) + "`"


def _fn(name: str, body: str) -> str:
    lines = body.strip("\n").split("\n")
    return f"def {name}(pkg, clock):\n" + "\n".join("    " + ln for ln in lines)


def _dt_src(moment: datetime) -> str:
    return (f"datetime({moment.year}, {moment.month}, {moment.day}, {moment.hour}, "
            f"{moment.minute}, {moment.second}, tzinfo=timezone.utc)")


def _reader(sid: str, path: str, schema: dict, **params) -> dict:
    step = {"id": sid, "op": "read_csv", "path": path, "schema": schema}
    step.update(params)
    return step


def _step(sid: str, op: str, **params) -> dict:
    step = {"id": sid, "op": op}
    step.update(params)
    return step


def _writer(sid: str = "w", path: str = "out.csv", op: str = "write_csv", **params) -> dict:
    step = {"id": sid, "op": op, "path": path}
    step.update(params)
    return step


def _jsonl_writer(sid: str = "w", path: str = "out.jsonl", **params) -> dict:
    return _writer(sid, path, op="write_jsonl", **params)


def _typed(r: Rules, schema: dict, raw: list[list[str]]) -> list[dict]:
    return [{c: r.parse_cell(spec, value)
             for c, spec, value in zip(schema, schema.values(), row)} for row in raw]


def _out(path: str, value: str) -> str:
    return f"assert res.outputs[{path!r}] == {value!r}"


def _rejs(tuples: list[tuple]) -> str:
    return ("assert [(x.step, x.source, x.line, x.code) for x in res.rejects] == " + f"{tuples!r}")


def _report(tuples: list[tuple]) -> str:
    return ("assert [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) "
            "for x in res.report] == " + f"{tuples!r}")


def _quality(value: dict) -> str:
    return f"assert res.quality == {value!r}"


def _ex(r: Rules, name: str, text: str, steps: list[dict], inputs: dict, checks: list[str],
        state: bool = False, ratio: bool = False, run: bool = True) -> Example:
    definition = {"steps": list(steps)}
    # R22 raises when the reject ratio exceeds the sampled default; an example that shows a reject is
    # not about the threshold, so it disables the threshold when the requirement is selected.
    if ratio and r.has("R22"):
        definition["max_reject_ratio"] = 1.0
    body = [f"definition = {definition!r}"]
    if not run:
        body += checks
        return Example(text, _fn(name, "\n".join(body)))
    if state:
        body.append("state = {}")
        body.append(f"res = pkg.Pipeline(definition, clock, state).run({inputs!r})")
    else:
        body.append(f"res = pkg.Pipeline(definition, clock).run({inputs!r})")
    body += checks
    return Example(text, _fn(name, "\n".join(body)))


def _grace_delta(r: Rules) -> timedelta:
    text = r.C["grace"]
    value, unit = int(text[:-1]), text[-1]
    units = {"m": "minutes", "h": "hours", "d": "days"}
    return timedelta(**{units[unit]: value})


def _top_rows(rows: list[dict], by: str, n: int, desc: bool = True,
              group: str | None = None) -> list[dict]:
    """The spec's top-N rule: stable sort, ties by input order, null ``by`` filtered."""
    def rank(members: list[dict]) -> list[dict]:
        present = [row for row in members if row.get(by) is not None]
        ordered = sorted(present, key=lambda row: row[by], reverse=desc)
        return ordered[:n]

    if group is None:
        return rank(rows)
    buckets: dict = {}
    for row in rows:
        buckets.setdefault(row.get(group), []).append(row)
    out = []
    for key in sorted(buckets, key=lambda v: (v is None, v)):
        out.extend(rank(buckets[key]))
    return out


# ---------------------------------------------------------------- CORE

def _core(r: Rules) -> list[Example]:
    schema = {"id": "int", "name": "str"}
    raw = [["1", "a"], ["2", "b"], ["3", "c"]]
    kept = _typed(r, schema, [["2", "b"], ["3", "c"]])
    text = ("`read_csv` of " + _csv_txt(r.csv(raw, list(schema))) + " with schema "
            "`{id: int, name: str}`, then `filter` `id > 1` and `write_csv`: " +
            _csv_txt(r.csv_dicts(kept, list(schema))))
    core_read_filter = _ex(r, "test_examples_core_read_filter_write", text, [
        _reader("r", "a.csv", schema),
        _step("f", "filter", where={"col": "id", "op": ">", "value": 1}),
        _writer(),
    ], {"a.csv": r.csv(raw, list(schema))}, [
        _out("out.csv", r.csv_dicts(kept, list(schema))),
        _report([r.counters("r", 3, 3), r.counters("f", 3, 2, filtered=1),
                 r.counters("w", 2, 2)]),
    ])

    schema2 = {"id": "int", "name": "str"}
    raw2 = [["1", "a,b"], ["2", 'q"q']]
    rows2 = [{"id": row["id"], "title": row["name"]} for row in _typed(r, schema2, raw2)]
    expected2 = r.csv_dicts(rows2, ["id", "title"])
    text2 = ("`select` of `id`, `name` renamed to `title` over " +
             _csv_txt(r.csv(raw2, list(schema2))) + " keeps the RFC 4180 quoting when `write_csv` "
             "writes " + _csv_txt(expected2))
    core_select = _ex(r, "test_examples_core_select_rename_and_quoting", text2, [
        _reader("r", "a.csv", schema2),
        _step("s", "select", columns=["id", "name"], rename={"name": "title"}),
        _writer(),
    ], {"a.csv": r.csv(raw2, list(schema2))}, [
        _out("out.csv", expected2),
        _report([r.counters("r", 2, 2), r.counters("s", 2, 2), r.counters("w", 2, 2)]),
    ])

    schema3 = {"id": "int"}
    text3 = ("`read_csv` of `id\\n1\\nx\\n3\\n` rejects the line `x` with `BAD_VALUE` on line 3 and "
             "still writes " + _csv_txt(r.csv([[1], [3]], ["id"])))
    core_reject = _ex(r, "test_examples_core_bad_value_reject", text3, [
        _reader("r", "a.csv", schema3),
        _writer(),
    ], {"a.csv": "id\n1\nx\n3\n"}, [
        _out("out.csv", r.csv([[1], [3]], ["id"])),
        _rejs([("r", "a.csv", 3, "BAD_VALUE")]),
        _report([r.counters("r", 3, 2, rejected=1), r.counters("w", 2, 2)]),
    ], ratio=True)
    return [core_read_filter, core_select, core_reject]


# ---------------------------------------------------------------- R01 CSV dialects

def _r01(r: Rules) -> list[Example]:
    schema = {"id": "int", "name": "str"}
    raw = [["1", "a"], ["2", "b"]]
    text = ("`read_csv` with `delimiter=\";\"` reads " + _csv_txt(r.csv(raw, list(schema), delim=";")) +
            "; `write_csv` writes commas: " + _csv_txt(r.csv_dicts(_typed(r, schema, raw), list(schema))))
    delim = _ex(r, "test_examples_r01_delimiter", text, [
        _reader("r", "a.csv", schema, delimiter=";"), _writer()],
        {"a.csv": r.csv(raw, list(schema), delim=";")}, [
            _out("out.csv", r.csv_dicts(_typed(r, schema, raw), list(schema)))])

    text2 = ("`read_csv` with `encoding=\"utf-8-sig\"` skips the leading BOM of " +
             _csv_txt("\\ufeff" + r.csv(raw[:1], list(schema))) + " and reads column `id`")
    bom = _ex(r, "test_examples_r01_bom", text2, [
        _reader("r", "a.csv", schema, encoding="utf-8-sig"), _writer()],
        {"a.csv": "\ufeff" + r.csv(raw[:1], list(schema))}, [
            _out("out.csv", r.csv_dicts(_typed(r, schema, raw[:1]), list(schema)))])

    text3 = "`read_csv` turns an invalid UTF-8 byte sequence on line 3 into a `BAD_ROW` reject"
    badbytes = _ex(r, "test_examples_r01_invalid_bytes", text3, [
        _reader("r", "a.csv", {"id": "int"}), _writer()],
        {"a.csv": b"id\n1\n\xff\n"}, [
            _out("out.csv", r.csv([[1]], ["id"])),
            _rejs([("r", "a.csv", 3, "BAD_ROW")]),
        ], ratio=True)
    return [delim, bom, badbytes]


# ---------------------------------------------------------------- R02 JSON Lines

def _r02(r: Rules) -> list[Example]:
    schema = {"a.b": "int", "s": "str"}
    text = ("`read_jsonl` flattens `a.b` and writes " +
            _csv_txt(r.csv([[1, "x"]], ["a.b", "s"])))
    nested = _ex(r, "test_examples_r02_nested", text, [
        _step("r", "read_jsonl", path="a.jsonl", schema=schema), _writer()],
        {"a.jsonl": '{"a":{"b":1},"s":"x"}\n'}, [
            _out("out.csv", r.csv([[1, "x"]], ["a.b", "s"]))])

    schema2 = {"d": "decimal"}
    expected = r.csv([[Decimal("1.50")], [Decimal("2.0")]], ["d"])
    text2 = ("`read_jsonl` keeps the written scale of a decimal: " +
             _csv_txt('{"d":1.50}\n{"d":2.0}\n') + " is written as " + _csv_txt(expected))
    scale = _ex(r, "test_examples_r02_decimal_scale", text2, [
        _step("r", "read_jsonl", path="a.jsonl", schema=schema2), _writer()],
        {"a.jsonl": '{"d":1.50}\n{"d":2.0}\n'}, [_out("out.csv", expected)])

    schema3 = {"id": "int", "s": "str"}
    text3 = ("`read_jsonl` skips a blank line, makes an absent column null and counts two data lines")
    absent = _ex(r, "test_examples_r02_absent_and_blank", text3, [
        _step("r", "read_jsonl", path="a.jsonl", schema=schema3), _writer()],
        {"a.jsonl": '{"id":1}\n\n{"id":2,"s":"y"}\n'}, [
            _out("out.csv", r.csv([[1, None], [2, "y"]], ["id", "s"])),
            _report([r.counters("r", 2, 2), r.counters("w", 2, 2)])])
    return [nested, scale, absent]


# ---------------------------------------------------------------- R03 fixed width

def _r03(r: Rules) -> list[Example]:
    schema = [{"name": "id", "start": 0, "width": 3, "type": "int"},
              {"name": "code", "start": 3, "width": 3, "type": "str"}]
    text = ("`read_fixed` cuts `  1ab \\n  2cd \\n` into `id` (0..3) and `code` (3..6), strips spaces "
            "and writes " + _csv_txt(r.csv([[1, "ab"], [2, "cd"]], ["id", "code"])))
    fields = _ex(r, "test_examples_r03_fields", text, [
        _step("r", "read_fixed", path="a.txt", fields=schema), _writer()],
        {"a.txt": "  1ab \n  2cd \n"}, [
            _out("out.csv", r.csv([[1, "ab"], [2, "cd"]], ["id", "code"]))])

    text2 = ("`read_fixed` rejects a line shorter than the six characters the fields need with `BAD_ROW`")
    short = _ex(r, "test_examples_r03_short_line", text2, [
        _step("r", "read_fixed", path="a.txt", fields=schema), _writer()],
        {"a.txt": "  1ab\n  2cd \n"}, [
            _out("out.csv", r.csv([[2, "cd"]], ["id", "code"])),
            _rejs([("r", "a.txt", 1, "BAD_ROW")])], ratio=True)
    return [fields, short]


# ---------------------------------------------------------------- R04 multiple input files

def _r04(r: Rules) -> list[Example]:
    schema = {"id": "int", "name": "str"}
    a = r.csv([["1", "a"]], ["id", "name"])
    b = r.csv([["b", "2"]], ["name", "id"])
    text = ("`read_csv` of the glob `parts/*.csv` reads `parts/a.csv` then `parts/b.csv` in ascending "
            "path order, matching columns by name, and writes " +
            _csv_txt(r.csv([[1, "a"], [2, "b"]], ["id", "name"])))
    glob = _ex(r, "test_examples_r04_glob", text, [
        _reader("r", "parts/*.csv", schema), _writer()],
        {"parts/a.csv": a, "parts/b.csv": b}, [
            _out("out.csv", r.csv([[1, "a"], [2, "b"]], ["id", "name"])),
            _report([r.counters("r", 2, 2), r.counters("w", 2, 2)])])

    text2 = "`run` raises `PipelineError` with `MISSING_INPUT` when the glob matches no file"
    missing = _ex(r, "test_examples_r04_missing_input", text2, [
        _reader("r", "parts/*.csv", schema), _writer()], {}, run=False, checks=[
        'with pytest.raises(pkg.PipelineError) as excinfo:',
        '    pkg.Pipeline(definition, clock).run({})',
        'assert [i.code for i in excinfo.value.issues] == ["MISSING_INPUT"]',
        'assert excinfo.value.issues[0].step == "r"'])
    return [glob, missing]


# ---------------------------------------------------------------- R05 type formats

def _r05(r: Rules) -> list[Example]:
    schema = {"d": {"type": "decimal", "decimal_sep": ","}}
    text = ("`read_csv` with `{\"type\": \"decimal\", \"decimal_sep\": \",\"}` reads `1,50` as the "
            "decimal `1.50` and `write_csv` writes " + _csv_txt(r.csv([[Decimal("1.50")]], ["d"])))
    dec = _ex(r, "test_examples_r05_decimal_sep", text, [
        _reader("r", "a.csv", schema), _writer()],
        {"a.csv": r.csv([["1,50"]], ["d"])}, [_out("out.csv", r.csv([[Decimal("1.50")]], ["d"]))])

    day = date(2024, 3, 7)
    schema2 = {"d": {"type": "date", "format": r.C["date_format"]}}
    text2 = ("a `date` read with the format `" + r.C["date_format"] + "` from `" + r.date_text(day) +
             "` is written in ISO form " + _csv_txt(r.csv([[day]], ["d"])))
    dt = _ex(r, "test_examples_r05_date_format", text2, [
        _reader("r", "a.csv", schema2), _writer()],
        {"a.csv": "d\n" + r.date_text(day) + "\n"}, [_out("out.csv", r.csv([[day]], ["d"]))])
    return [dec, dt]


# ---------------------------------------------------------------- R06 schema evolution

def _r06(r: Rules) -> list[Example]:
    schema = {"id": "int", "name": "str"}
    text = ("`read_csv` fills the schema column `name`, missing from the header, with the default "
            "`x` and writes " + _csv_txt(r.csv([[1, "x"], [2, "x"]], ["id", "name"])))
    defaults = _ex(r, "test_examples_r06_defaults", text, [
        _reader("r", "a.csv", schema, defaults={"name": "x"}), _writer()],
        {"a.csv": "id\n1\n2\n"}, [
            _out("out.csv", r.csv([[1, "x"], [2, "x"]], ["id", "name"]))])

    text2 = ("`on_extra=\"ignore\"` ignores the header column `extra` that is not in the schema and "
             "writes " + _csv_txt(r.csv([[1]], ["id"])))
    ignore = _ex(r, "test_examples_r06_ignore_extra", text2, [
        _reader("r", "a.csv", {"id": "int"}, on_extra="ignore"), _writer()],
        {"a.csv": "id,extra\n1,z\n"}, [_out("out.csv", r.csv([[1]], ["id"]))])

    text3 = ("`on_extra=\"error\"` rejects every row of a file whose header has the extra column "
             "`extra` with `EXTRA_COLUMN`")
    error = _ex(r, "test_examples_r06_error_extra", text3, [
        _reader("r", "a.csv", {"id": "int"}, on_extra="error"), _writer()],
        {"a.csv": "id,extra\n1,z\n2,y\n"}, [
            _out("out.csv", r.csv([], ["id"])),
            _rejs([("r", "a.csv", 2, "EXTRA_COLUMN"), ("r", "a.csv", 3, "EXTRA_COLUMN")])],
        ratio=True)
    return [defaults, ignore, error]


# ---------------------------------------------------------------- R07 allowed values

def _r07(r: Rules) -> list[Example]:
    schema = {"s": {"type": "str", "allowed": ["a", "b"]}}
    text = ("`allowed` values are compared exactly: `c` on line 3 is rejected with `NOT_ALLOWED` and " +
            _csv_txt(r.csv([["a"]], ["s"])) + " is written")
    exact = _ex(r, "test_examples_r07_exact", text, [
        _reader("r", "a.csv", schema), _writer()],
        {"a.csv": "s\na\nc\n"}, [
            _out("out.csv", r.csv([["a"]], ["s"])),
            _rejs([("r", "a.csv", 3, "NOT_ALLOWED")])], ratio=True)

    schema2 = {"s": {"type": "str", "allowed": ["Gold"], "ignore_case": True}}
    text2 = ("with `ignore_case` the value `GOLD` is replaced by the first matching spelling `Gold`")
    icase = _ex(r, "test_examples_r07_ignore_case", text2, [
        _reader("r", "a.csv", schema2), _writer()],
        {"a.csv": "s\nGOLD\n"}, [_out("out.csv", r.csv([["Gold"]], ["s"]))])
    return [exact, icase]


# ---------------------------------------------------------------- R08 primary keys

def _r08(r: Rules) -> list[Example]:
    schema = {"id": "int", "name": "str"}
    raw = [["1", "a"], ["1", "b"], ["2", "c"], ["", "d"]]
    typed = _typed(r, schema, raw)
    kept, dropped, nulls, dups = r.key_duplicates(typed, ["id"], r.dup_policy)
    expected = r.csv_dicts(kept, ["id", "name"])
    rejected = len(nulls) + len(dups)
    text = (f"`read_csv` with `key=[\"id\"]` applies the default policy `{r.dup_policy}` to " +
            _csv_txt(r.csv(raw, list(schema))) + f": it keeps {len(kept)} of 4 rows, filters {len(dropped)} "
            f"duplicate and rejects {rejected} row (null key) and writes " + _csv_txt(expected))
    default = _ex(r, "test_examples_r08_default_policy", text, [
        _reader("r", "a.csv", schema, key=["id"]), _writer()],
        {"a.csv": r.csv(raw, list(schema))}, [
            _out("out.csv", expected),
            _report([r.counters("r", 4, len(kept), filtered=len(dropped), rejected=rejected),
                     r.counters("w", len(kept), len(kept))])], ratio=True)

    raw2 = [["1", "a"], ["1", "b"], ["1", "c"]]
    typed2 = _typed(r, schema, raw2)
    kept2, _, _, dups2 = r.key_duplicates(typed2, ["id"], r.dup_policy)
    text2 = ("`on_duplicate=\"reject\"` rejects every row after the first with the same key with "
             "`DUPLICATE_KEY`")
    override = _ex(r, "test_examples_r08_on_duplicate_reject", text2, [
        _reader("r", "a.csv", schema, key=["id"], on_duplicate="reject"), _writer()],
        {"a.csv": r.csv(raw2, list(schema))}, [
            _out("out.csv", r.csv([["1", "a"]], ["id", "name"])),
            _rejs([("r", "a.csv", 3, "DUPLICATE_KEY"), ("r", "a.csv", 4, "DUPLICATE_KEY")])],
        ratio=True)
    return [default, override]


# ---------------------------------------------------------------- R09 computed columns

def _r09(r: Rules) -> list[Example]:
    schema = {"a": "int", "b": "int"}
    quoc = r.div(7, 2)
    div_expr = {"op": "/", "args": [{"col": "a"}, {"col": "b"}]}
    text = (f"`compute` of `a / b` over `7` and `2` gives the decimal `{quoc}` with scale "
            f"{r.C['div_scale']} and writes " + _csv_txt(r.csv([[7, 2, quoc]], ["a", "b", "q"])))
    div = _ex(r, "test_examples_r09_division", text, [
        _reader("r", "a.csv", schema),
        _step("c", "compute", columns={"q": div_expr}),
        _writer(),
    ], {"a.csv": r.csv([["7", "2"]], list(schema))}, [
        _out("out.csv", r.csv([[7, 2, quoc]], ["a", "b", "q"])),
        _report([r.counters("r", 1, 1), r.counters("c", 1, 1), r.counters("w", 1, 1)]),
    ])

    schema2 = {"d": "decimal"}
    row = {"d": Decimal("1.50")}
    plus = {"op": "+", "args": [{"col": "d"}, {"lit": "0.5", "type": "decimal"}]}
    times = {"op": "*", "args": [{"col": "d"}, {"lit": "0.5", "type": "decimal"}]}
    p, m = r.compute(row, plus), r.compute(row, times)
    text2 = (f"`d + 0.5` keeps the largest scale (`{p}`) and `d * 0.5` sums the scales (`{m}`) for "
             f"`d = 1.50`")
    scales = _ex(r, "test_examples_r09_decimal_scales", text2, [
        _reader("r", "a.csv", schema2),
        _step("c", "compute", columns={"p": plus, "m": times}),
        _writer(),
    ], {"a.csv": "d\n1.50\n"}, [
        _out("out.csv", r.csv([[Decimal("1.50"), p, m]], ["d", "p", "m"]))])
    return [div, scales]


# ---------------------------------------------------------------- R10 grouping

def _r10(r: Rules) -> list[Example]:
    schema = {"g": "str", "v": "int"}
    raw = [["a", "1"], ["b", "2"], ["a", "3"]]
    rows = _typed(r, schema, raw)
    aggs = {"n": {"fn": "count"}, "s": {"fn": "sum", "col": "v"}, "a": {"fn": "avg", "col": "v"}}
    grouped = r.group(rows, ["g"], aggs)
    text = ("`group` by `g` with `count`, `sum` and `avg` over `v` emits groups in ascending key "
            "order and writes " + _csv_txt(r.csv_dicts(grouped, ["g", "n", "s", "a"])))
    groups = _ex(r, "test_examples_r10_group", text, [
        _reader("r", "a.csv", schema), _step("g", "group", by=["g"], aggs=aggs), _writer()],
        {"a.csv": r.csv(raw, list(schema))}, [
            _out("out.csv", r.csv_dicts(grouped, ["g", "n", "s", "a"])),
            _report([r.counters("r", 3, 3), r.counters("g", 3, 2, rows_used=3),
                     r.counters("w", 2, 2)])])

    raw2 = [["", "1"], ["a", ""], ["a", "2"]]
    rows2 = _typed(r, schema, raw2)
    aggs2 = {"s": {"fn": "sum", "col": "v"}, "c": {"fn": "count_distinct", "col": "v"}}
    grouped2 = r.group(rows2, ["g"], aggs2)
    text2 = ("groups with a null key come last; aggregates ignore nulls, so the group `a` sums to 2 "
             "and the null group is written last: " + _csv_txt(r.csv_dicts(grouped2, ["g", "s", "c"])))
    nulls = _ex(r, "test_examples_r10_null_group", text2, [
        _reader("r", "a.csv", schema), _step("g", "group", by=["g"], aggs=aggs2), _writer()],
        {"a.csv": r.csv(raw2, list(schema))}, [
            _out("out.csv", r.csv_dicts(grouped2, ["g", "s", "c"]))])
    return [groups, nulls]


# ---------------------------------------------------------------- R11 joins

def _r11(r: Rules) -> list[Example]:
    left_schema = {"id": "int", "name": "str"}
    right_schema = {"rid": "int", "dept": "str"}
    left_raw = [["1", "a"], ["2", "b"], ["3", "c"]]
    right_raw = [["1", "x"], ["3", "z"]]
    left = _typed(r, left_schema, left_raw)
    right = _typed(r, right_schema, right_raw)
    on = [["id", "rid"]]
    cols = r.join_columns(list(left_schema), list(right_schema), on)
    joined = r.join(left, right, on, "inner", list(left_schema), list(right_schema))
    used, filtered = r.join_counts(left, right, on, "inner")
    text = ("an `inner` join on `id = rid` keeps left order and writes " +
            _csv_txt(r.csv_dicts(joined, cols)) + f"; the unmatched left row counts as filtered")
    inner = _ex(r, "test_examples_r11_inner", text, [
        _reader("l", "l.csv", left_schema),
        _reader("rr", "r.csv", right_schema),
        _step("j", "join", input="l", right="rr", on=on, how="inner"),
        _writer(),
    ], {"l.csv": r.csv(left_raw, list(left_schema)), "r.csv": r.csv(right_raw, list(right_schema))}, [
        _out("out.csv", r.csv_dicts(joined, cols)),
        _report([r.counters("l", 3, 3), r.counters("rr", 2, 2),
                 r.counters("j", 3, len(joined), rows_used=used, filtered=filtered),
                 r.counters("w", len(joined), len(joined))]),
    ])

    right_schema2 = {"rid": "int", "name": "str"}
    right2 = _typed(r, right_schema2, [["1", "R"]])
    right_raw2 = [["1", "R"]]
    on2 = [["id", "rid"]]
    cols2 = r.join_columns(list(left_schema), list(right_schema2), on2)
    left_joined = r.join(left, right2, on2, "left", list(left_schema), list(right_schema2))
    text2 = ("a `left` join suffixes the clashing `name` to `name_r` and fills unmatched right "
             "columns with null: " + _csv_txt(r.csv_dicts(left_joined, cols2)))
    left_join = _ex(r, "test_examples_r11_left", text2, [
        _reader("l", "l.csv", left_schema),
        _reader("rr", "r.csv", right_schema2),
        _step("j", "join", input="l", right="rr", on=on2, how="left"),
        _writer(),
    ], {"l.csv": r.csv(left_raw, list(left_schema)), "r.csv": r.csv(right_raw2, list(right_schema2))}, [
        _out("out.csv", r.csv_dicts(left_joined, cols2))])
    return [inner, left_join]


# ---------------------------------------------------------------- R12 window functions

def _r12(r: Rules) -> list[Example]:
    schema = {"g": "str", "v": "int"}
    raw = [["a", "10"], ["a", "10"], ["a", "20"]]
    rows = _typed(r, schema, raw)
    fns = {"rn": {"fn": "row_number"}, "rk": {"fn": "rank"}, "dr": {"fn": "dense_rank"}}
    out = r.window(rows, ["g"], [["v", "asc"]], fns)
    text = ("`window` ordered by `v` gives equal values the same `rank` with gaps, a dense rank "
            "without gaps and a row number per row: " + _csv_txt(r.csv_dicts(out, ["g", "v", "rn", "rk", "dr"])))
    ranks = _ex(r, "test_examples_r12_rank", text, [
        _reader("r", "a.csv", schema),
        _step("w", "window", partition=["g"], order=[["v", "asc"]], fns=fns),
        _writer("out", "out.csv"),
    ], {"a.csv": r.csv(raw, list(schema))}, [
        _out("out.csv", r.csv_dicts(out, ["g", "v", "rn", "rk", "dr"]))])

    raw2 = [["a", ""], ["a", "3"], ["a", "1"]]
    rows2 = _typed(r, schema, raw2)
    fns2 = {"s": {"fn": "running_sum", "col": "v"}, "l": {"fn": "lag", "col": "v", "offset": 2}}
    out2 = r.window(rows2, ["g"], [["v", "asc"]], fns2)
    text2 = ("`running_sum` skips nulls and `lag` with offset 2 looks two rows back in `v` order; the "
             "rows stay in input order: " + _csv_txt(r.csv_dicts(out2, ["g", "v", "s", "l"])))
    nulls = _ex(r, "test_examples_r12_running_sum_lag", text2, [
        _reader("r", "a.csv", schema),
        _step("w", "window", partition=["g"], order=[["v", "asc"]], fns=fns2),
        _writer("out", "out.csv"),
    ], {"a.csv": r.csv(raw2, list(schema))}, [
        _out("out.csv", r.csv_dicts(out2, ["g", "v", "s", "l"]))])
    return [ranks, nulls]


# ---------------------------------------------------------------- R13 deduplication

def _r13(r: Rules) -> list[Example]:
    schema = {"k": "str", "v": "int"}
    raw = [["a", "1"], ["b", "9"], ["a", "3"]]
    rows = _typed(r, schema, raw)
    kept, removed = r.dedupe(rows, ["k"], {"max": "v"})
    text = ("`dedupe` with `keep={\"max\": \"v\"}` keeps one row per key at the position of the "
            "first row and counts the removed row as filtered: " +
            _csv_txt(r.csv_dicts(kept, ["k", "v"])))
    maxi = _ex(r, "test_examples_r13_max", text, [
        _reader("r", "a.csv", schema), _step("d", "dedupe", key=["k"], keep={"max": "v"}),
        _writer()],
        {"a.csv": r.csv(raw, list(schema))}, [
            _out("out.csv", r.csv_dicts(kept, ["k", "v"])),
            _report([r.counters("r", 3, 3), r.counters("d", 3, len(kept), filtered=removed),
                     r.counters("w", len(kept), len(kept))])])

    raw2 = [["", "1"], ["a", "2"], ["", "3"], ["a", "4"]]
    rows2 = _typed(r, schema, raw2)
    kept2, removed2 = r.dedupe(rows2, ["k"], "first")
    text2 = ("rows with a null in the key are never duplicates of each other when `keep=\"first\"`: " +
             _csv_txt(r.csv_dicts(kept2, ["k", "v"])))
    nulls = _ex(r, "test_examples_r13_null_keys", text2, [
        _reader("r", "a.csv", schema), _step("d", "dedupe", key=["k"], keep="first"), _writer()],
        {"a.csv": r.csv(raw2, list(schema))}, [_out("out.csv", r.csv_dicts(kept2, ["k", "v"]))])
    return [maxi, nulls]


# ---------------------------------------------------------------- R14 pivot and unpivot

def _r14(r: Rules) -> list[Example]:
    schema = {"r": "str", "k": "str", "v": "int"}
    raw = [["a", "x", "1"], ["a", "y", "2"], ["b", "x", "3"], ["b", "", "4"]]
    rows = _typed(r, schema, raw)
    pivoted = r.pivot(rows, "r", "k", "v", "sum")
    used, filtered = r.pivot_counts(rows, "k")
    text = ("`pivot` by `r` over non-null `k` values, aggregating `sum(v)`, names columns by the "
            "value as written and puts `index` first: " + _csv_txt(r.csv_dicts(pivoted, ["r", "x", "y"])))
    pivot = _ex(r, "test_examples_r14_pivot", text, [
        _reader("r", "a.csv", schema),
        _step("p", "pivot", index="r", column="k", value="v", agg="sum"),
        _writer()],
        {"a.csv": r.csv(raw, list(schema))}, [
            _out("out.csv", r.csv_dicts(pivoted, ["r", "x", "y"])),
            _report([r.counters("r", 4, 4),
                     r.counters("p", 4, len(pivoted), rows_used=used, filtered=filtered),
                     r.counters("w", len(pivoted), len(pivoted))])])

    schema2 = {"r": "str", "x": "int", "y": "int"}
    rows2 = _typed(r, schema2, [["a", "1", "2"]])
    unpivoted = r.unpivot(rows2, ["r"], ["x", "y"], "metric", "value")
    text2 = ("`unpivot` emits one row per input row and listed column in column order: " +
             _csv_txt(r.csv_dicts(unpivoted, ["r", "metric", "value"])))
    unpivot = _ex(r, "test_examples_r14_unpivot", text2, [
        _reader("r", "a.csv", schema2),
        _step("u", "unpivot", keep=["r"], columns=["x", "y"], name_col="metric", value_col="value"),
        _writer()],
        {"a.csv": r.csv([["a", "1", "2"]], list(schema2))}, [
            _out("out.csv", r.csv_dicts(unpivoted, ["r", "metric", "value"])),
            _report([r.counters("r", 1, 1), r.counters("u", 1, 2, rows_used=1),
                     r.counters("w", 2, 2)])])
    return [pivot, unpivot]


# ---------------------------------------------------------------- R15 time windows

def _r15(r: Rules) -> list[Example]:
    ts = r.parse_ts("2024-05-17T13:47:29Z")
    size = r.C["bucket_size"]
    bucket = r.bucket(ts, size)
    text = (f"`bucket` with size `{size}` aligns `{r.fmt_ts(ts)}` to the start of its bucket "
            f"`{r.fmt_ts(bucket)}` and appends the column `bucket_start`")
    bucketed = _ex(r, "test_examples_r15_bucket", text, [
        _reader("r", "a.csv", {"ts": "timestamp"}),
        _step("b", "bucket", ts="ts", size=size),
        _writer()],
        {"a.csv": r.csv([[r.fmt_ts(ts)]], ["ts"])}, [
            _out("out.csv", r.csv([[r.fmt_ts(ts), r.fmt_ts(bucket)]], ["ts", "bucket_start"]))])

    text2 = "`bucket` of a null timestamp gives a null bucket and is written as an empty field"
    nulls = _ex(r, "test_examples_r15_null", text2, [
        _reader("r", "a.csv", {"ts": "timestamp"}),
        _step("b", "bucket", ts="ts", size=size),
        _writer()],
        {"a.csv": "ts\n\n"}, [_out("out.csv", "ts,bucket_start\n,\n")])
    return [bucketed, nulls]


# ---------------------------------------------------------------- R16 currency conversion

def _rates_rows(r: Rules):
    return [
        ["X", r.fmt_ts(r.utc(2024, 1, 1)), "2.0"],
        ["X", r.fmt_ts(r.utc(2024, 6, 1)), "3.0"],
        ["Y", r.fmt_ts(r.utc(2024, 1, 1)), "0.5"],
    ]


def _r16(r: Rules) -> list[Example]:
    main_schema = {"amount": "decimal", "currency": "str", "at": "timestamp"}
    rate_schema = {"currency": "str", "valid_from": "timestamp", "rate": "decimal"}
    at1 = r.utc(2024, 3, 1)
    at2 = r.utc(2024, 7, 1)
    main_raw = [["10.00", "X", r.fmt_ts(at1)], ["5.00", "Y", r.fmt_ts(at2)],
                ["", "X", r.fmt_ts(at2)]]
    main = _typed(r, main_schema, main_raw)
    rates = _typed(r, rate_schema, _rates_rows(r))
    result_col = "amount_" + r.C["target_currency"].lower()
    converted = []
    for row in main:
        rate = r.as_of_rate(rates, row["currency"], row["at"])
        converted.append({**row, result_col: r.convert(row["amount"], rate)})
    cols = ["amount", "currency", "at", result_col]
    text = ("`convert` picks the as-of rate (the greatest `valid_from` not after `at`), multiplies, "
            "rounds half-even to 2 decimals and appends `" + result_col + "`: " +
            _csv_txt(r.csv_dicts(converted, cols)))
    convert = _ex(r, "test_examples_r16_convert", text, [
        _reader("l", "a.csv", main_schema),
        _reader("rates", "rates.csv", rate_schema),
        _step("c", "convert", input="l", amount="amount", currency="currency", at="at",
              rates="rates", target=r.C["target_currency"]),
        _writer(),
    ], {"a.csv": r.csv(main_raw, list(main_schema)), "rates.csv": r.csv(_rates_rows(r), list(rate_schema))}, [
        _out("out.csv", r.csv_dicts(converted, cols)),
        _report([r.counters("l", 3, 3), r.counters("rates", 3, 3),
                 r.counters("c", 3, 3), r.counters("w", 3, 3)])])

    no_raw = [["1.00", "Z", r.fmt_ts(at2)]]
    text2 = "`convert` rejects a row with no applicable rate with `NO_RATE`"
    no_rate = _ex(r, "test_examples_r16_no_rate", text2, [
        _reader("l", "a.csv", main_schema),
        _reader("rates", "rates.csv", rate_schema),
        _step("c", "convert", input="l", amount="amount", currency="currency", at="at",
              rates="rates", target=r.C["target_currency"]),
        _writer(),
    ], {"a.csv": r.csv(no_raw, list(main_schema)), "rates.csv": r.csv(_rates_rows(r), list(rate_schema))}, [
        _out("out.csv", r.csv([], ["amount", "currency", "at", result_col])),
        _rejs([("c", "a.csv", 2, "NO_RATE")])], ratio=True)
    return [convert, no_rate]


# ---------------------------------------------------------------- R17 slowly changing dimension

def _r17(r: Rules) -> list[Example]:
    dim_schema = {"id": "int", "plan": "str", "valid_from": "timestamp", "valid_to": "timestamp"}
    dim_raw = [["1", "basic", r.fmt_ts(r.utc(2024, 1, 1)), ""]]
    src_schema = {"id": "int", "plan": "str"}
    now = r.utc(2024, 3, 1)
    cols = ["id", "plan", "valid_from", "valid_to"]
    dim = _typed(r, dim_schema, dim_raw)
    src_raw = [["1", "pro"], ["2", "free"]]
    src = _typed(r, src_schema, src_raw)
    changed = r.scd2(src, dim, ["id"], ["plan"], now, cols)
    text = ("`scd2` closes the current version of a changed key at the clock time and opens a new "
            "version for the new key: " + _csv_txt(r.csv_dicts(changed, cols)))
    body = [
        _reader("s", "src.csv", src_schema),
        _reader("cur", "dim.csv", dim_schema),
        _step("d", "scd2", input="s", current="cur", key=["id"], tracked=["plan"]),
        _writer(),
    ]
    open_new = Example(text, _fn("test_examples_r17_scd2", f"""
definition = {({'steps': body})!r}
clock.set({_dt_src(now)})
res = pkg.Pipeline(definition, clock).run({{"src.csv": {r.csv(src_raw, list(src_schema))!r}, "dim.csv": {r.csv(dim_raw, list(dim_schema))!r}}})
assert res.outputs["out.csv"] == {r.csv_dicts(changed, cols)!r}
assert [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report] == {
    [r.counters("s", 2, 2), r.counters("cur", 1, 1), r.counters("d", 2, len(changed), rows_used=2),
     r.counters("w", len(changed), len(changed))]!r}
"""))

    src_raw2 = [["1", "basic"]]
    src2 = _typed(r, src_schema, src_raw2)
    unchanged = r.scd2(src2, dim, ["id"], ["plan"], now, cols)
    text2 = ("`scd2` leaves the dimension unchanged when the tracked values of a key match the "
             "current version: " + _csv_txt(r.csv_dicts(unchanged, cols)))
    same = Example(text2, _fn("test_examples_r17_scd2_unchanged", f"""
definition = {({'steps': [
        _reader("s", "src.csv", src_schema),
        _reader("cur", "dim.csv", dim_schema),
        _step("d", "scd2", input="s", current="cur", key=["id"], tracked=["plan"]),
        _writer(),
    ]})!r}
clock.set({_dt_src(now)})
res = pkg.Pipeline(definition, clock).run({{"src.csv": {r.csv(src_raw2, list(src_schema))!r}, "dim.csv": {r.csv(dim_raw, list(dim_schema))!r}}})
assert res.outputs["out.csv"] == {r.csv_dicts(unchanged, cols)!r}
"""))
    return [open_new, same]


# ---------------------------------------------------------------- R18 string normalization

def _r18(r: Rules) -> list[Example]:
    schema = {"s": "str"}
    raw = [["  A   b "], ["x"]]
    ops = ["trim", "lower", "collapse_spaces"]
    normalized = [{"s": r.normalize(row[0], ops)} for row in raw]
    text = ("`normalize` applies `trim`, `lower` and `collapse_spaces` in list order: " +
            _csv_txt(r.csv_dicts(normalized, ["s"])))
    trim = _ex(r, "test_examples_r18_trim_lower_collapse", text, [
        _reader("r", "a.csv", schema), _step("n", "normalize", columns={"s": ops}), _writer()],
        {"a.csv": r.csv(raw, list(schema))}, [_out("out.csv", r.csv_dicts(normalized, ["s"]))])

    raw2 = [["a\u0301"]]
    ops2 = ["nfc", "upper"]
    up = [{"s": r.normalize(row[0], ops2)} for row in raw2]
    text2 = ("`nfc` composes the decomposed `a` plus combining acute accent and `upper` uppercases it: " +
             _csv_txt(r.csv_dicts(up, ["s"])))
    nfc = _ex(r, "test_examples_r18_nfc_upper", text2, [
        _reader("r", "a.csv", schema), _step("n", "normalize", columns={"s": ops2}), _writer()],
        {"a.csv": r.csv(raw2, list(schema))}, [_out("out.csv", r.csv_dicts(up, ["s"]))])
    return [trim, nfc]


# ---------------------------------------------------------------- R19 lookup tables

def _r19(r: Rules) -> list[Example]:
    main_schema = {"id": "int", "code": "str"}
    table_schema = {"from": "str", "to": "int"}
    main_raw = [["1", "aa"], ["2", "cc"], ["3", ""]]
    table_raw = [["aa", "10"], ["bb", "20"]]
    main = _typed(r, main_schema, main_raw)
    table = _typed(r, table_schema, table_raw)
    looked = [{**row, "score": r.lookup(row["code"], table, 0)} for row in main]
    text = ("`lookup` takes the first matching `to` in table order and uses the default `0` for an "
            "unknown or null value: " + _csv_txt(r.csv_dicts(looked, ["id", "code", "score"])))
    lookup = _ex(r, "test_examples_r19_lookup", text, [
        _reader("l", "l.csv", main_schema),
        _reader("t", "t.csv", table_schema),
        _step("k", "lookup", input="l", table="t", column="code", output="score", default=0),
        _writer(),
    ], {"l.csv": r.csv(main_raw, list(main_schema)), "t.csv": r.csv(table_raw, list(table_schema))}, [
        _out("out.csv", r.csv_dicts(looked, ["id", "code", "score"]))])

    text2 = ("`lookup` keeps the original column and appends `score`; a null `default` leaves the "
             "output null")
    null_default = _ex(r, "test_examples_r19_default_null", text2, [
        _reader("l", "l.csv", main_schema),
        _reader("t", "t.csv", table_schema),
        _step("k", "lookup", input="l", table="t", column="code", output="score", default=None),
        _writer(),
    ], {"l.csv": r.csv([["1", "zz"]], list(main_schema)), "t.csv": r.csv(table_raw, list(table_schema))}, [
        _out("out.csv", r.csv([[1, "zz", None]], ["id", "code", "score"]))])
    return [lookup, null_default]


# ---------------------------------------------------------------- R20 explode and split

def _r20(r: Rules) -> list[Example]:
    schema = {"id": "int", "tags": "str"}
    raw = [["1", "x,y"], ["2", "x"]]
    rows = _typed(r, schema, raw)
    into = ["t1", "t2", "t3"]
    split_rows = [{**row, **{name: part for name, part in zip(into, r.split_parts(row["tags"], ",", 3))}}
                  for row in rows]
    text = ("`split` on `,` into three columns pads missing parts with null and keeps the original "
            "column: " + _csv_txt(r.csv_dicts(split_rows, ["id", "tags", *into])))
    split = _ex(r, "test_examples_r20_split", text, [
        _reader("r", "a.csv", schema),
        _step("s", "split", column="tags", sep=",", into=into),
        _writer(),
    ], {"a.csv": r.csv(raw, list(schema))}, [
        _out("out.csv", r.csv_dicts(split_rows, ["id", "tags", *into]))])

    raw2 = [["1", "x;y"], ["2", ""]]
    rows2 = _typed(r, schema, raw2)
    exploded = []
    for row in rows2:
        for part in r.explode_parts(row["tags"], ";"):
            exploded.append({"id": row["id"], "tags": part})
    text2 = ("`explode` on `;` emits one row per part; an empty value gives one row with null and the "
             "step's `rows_used` stays the input row count: " +
             _csv_txt(r.csv_dicts(exploded, ["id", "tags"])))
    explode = _ex(r, "test_examples_r20_explode", text2, [
        _reader("r", "a.csv", schema),
        _step("e", "explode", column="tags", sep=";"),
        _writer(),
    ], {"a.csv": r.csv(raw2, list(schema))}, [
        _out("out.csv", r.csv_dicts(exploded, ["id", "tags"])),
        _report([r.counters("r", 2, 2), r.counters("e", 2, len(exploded), rows_used=2),
                 r.counters("w", len(exploded), len(exploded))])])
    return [split, explode]


# ---------------------------------------------------------------- R21 quality checks

def _r21(r: Rules) -> list[Example]:
    schema = {"id": "int", "name": "str", "v": "int"}
    rules = [{"col": "v", "rule": "range", "min": 0, "max": 10, "level": "error"},
             {"col": "name", "rule": "not_null", "level": "error"}]
    raw = [["1", "a", "1"], ["2", "b", "11"], ["3", "", "2"], ["4", "c", "3"]]
    kept_rows = [[1, "a", 1], [4, "c", 3]]
    text = ("`check` rejects the row with `v = 11` with `CHECK_RANGE` and the row with a null `name` "
            "with `CHECK_NOT_NULL`, keeping " + _csv_txt(r.csv(kept_rows, ["id", "name", "v"])))
    errors = _ex(r, "test_examples_r21_error_rules", text, [
        _reader("r", "a.csv", schema),
        _step("c", "check", rules=rules),
        _writer(),
    ], {"a.csv": r.csv(raw, list(schema))}, [
        _out("out.csv", r.csv(kept_rows, ["id", "name", "v"])),
        _rejs([("c", "a.csv", 3, "CHECK_RANGE"), ("c", "a.csv", 4, "CHECK_NOT_NULL")]),
        _report([r.counters("r", 4, 4), r.counters("c", 4, 2, rejected=2), r.counters("w", 2, 2)])],
        ratio=True)

    warn_rules = [{"col": "v", "rule": "range", "min": 0, "max": 10, "level": "warn"}]
    raw2 = [["1", "a", "5"], ["2", "b", "11"]]
    text2 = "a `warn` range violation keeps the row and adds `(step, source, line, rule)` to `warnings`"
    warns = _ex(r, "test_examples_r21_warn", text2, [
        _reader("r", "a.csv", schema),
        _step("c", "check", rules=warn_rules),
        _writer(),
    ], {"a.csv": r.csv(raw2, list(schema))}, [
        _out("out.csv", r.csv([[1, "a", 5], [2, "b", 11]], ["id", "name", "v"])),
        'assert [(w.step, w.source, w.line, w.rule) for w in res.warnings] == '
        '[("c", "a.csv", 3, "range")]'])

    both_rules = [{"col": "v", "rule": "range", "min": 0, "max": 10, "level": "error"},
                  {"col": "name", "rule": "not_null", "level": "error"}]
    text3 = ("a row violating two `error` rules is rejected once with the code of the first rule in "
             "list order (`CHECK_RANGE`)")
    first = _ex(r, "test_examples_r21_first_rule", text3, [
        _reader("r", "a.csv", schema),
        _step("c", "check", rules=both_rules),
        _writer(),
    ], {"a.csv": r.csv([["1", "", "11"]], list(schema))}, [
        _rejs([("c", "a.csv", 2, "CHECK_RANGE")])], ratio=True)
    return [errors, warns, first]


# ---------------------------------------------------------------- R22 reject threshold

LINE_COUNT = 20


def _r22(r: Rules) -> list[Example]:
    ratio = Decimal(r.C["reject_ratio"])
    bad = int(ratio * LINE_COUNT)
    raw = [["x"]] * bad + [[str(i)] for i in range(LINE_COUNT - bad)]
    text = (f"the default `max_reject_ratio` is `{r.C['reject_ratio']}`: `{bad}` rejected rows out "
            f"of {LINE_COUNT} input lines are at the threshold and allowed; {LINE_COUNT - bad} rows "
            "are written")
    equal = _ex(r, "test_examples_r22_equal_allowed", text, [
        _reader("r", "a.csv", {"id": "int"}), _writer()],
        {"a.csv": r.csv(raw, ["id"])}, [
            'assert len(res.rejects) == ' + str(bad),
            _report([r.counters("r", LINE_COUNT, LINE_COUNT - bad, rejected=bad),
                     r.counters("w", LINE_COUNT - bad, LINE_COUNT - bad)])])

    raw2 = [["x"]] * (bad + 1) + [[str(i)] for i in range(LINE_COUNT - bad - 1)]
    text2 = (f"one more reject ({bad + 1} over {LINE_COUNT} lines) makes `run` raise "
             "`PipelineError` with `TOO_MANY_REJECTS` and an attribute `result`")
    exceed = Example(text2, _fn("test_examples_r22_exceed_raises", f"""
definition = {({'steps': [_reader("r", "a.csv", {"id": "int"}), _writer()]})!r}
with pytest.raises(pkg.PipelineError) as excinfo:
    pkg.Pipeline(definition, clock).run({{"a.csv": {r.csv(raw2, ["id"])!r}}})
assert [i.code for i in excinfo.value.issues] == ["TOO_MANY_REJECTS"]
assert len(excinfo.value.result.rejects) == {bad + 1}
"""))
    return [equal, exceed]


# ---------------------------------------------------------------- R23 quality report

def _r23(r: Rules) -> list[Example]:
    text = ("`quality` maps every executed step to its reject codes (an empty dict without rejects) "
            "and `quality_total` sums over the run")
    codes = _ex(r, "test_examples_r23_quality", text, [
        _reader("r", "a.csv", {"id": "int"}), _writer()],
        {"a.csv": "id\n1\nx\n2\ny\n"}, [
            _quality({"r": {"BAD_VALUE": 2}, "w": {}}),
            'assert res.quality_total == {"BAD_VALUE": 2}',
            'assert sum(res.quality_total.values()) == len(res.rejects)'], ratio=True)

    text2 = "each reject code is counted separately in `quality`"
    separate = _ex(r, "test_examples_r23_codes", text2, [
        _reader("r", "a.csv", {"id": "int"}), _writer()],
        {"a.csv": "id\n1\nx\n1,2\n"}, [
            _quality({"r": {"BAD_VALUE": 1, "BAD_ROW": 1}, "w": {}}),
            'assert res.quality_total == {"BAD_VALUE": 1, "BAD_ROW": 1}'], ratio=True)
    return [codes, separate]


# ---------------------------------------------------------------- R24 CSV output options

def _r24(r: Rules) -> list[Example]:
    schema = {"id": "int", "name": "str"}
    raw = [["1", "a;b"], ["2", "c"]]
    rows = _typed(r, schema, raw)
    expected = r.csv_dicts(rows, ["id", "name"], delim=";", quoting="all")
    text = "`write_csv` with `quoting=\"all\"` and `delimiter=\";\"` quotes the header and every field: " + \
        _csv_txt(expected)
    allq = _ex(r, "test_examples_r24_quoting_all", text, [
        _reader("r", "a.csv", schema), _writer(quoting="all", delimiter=";")],
        {"a.csv": r.csv(raw, list(schema))}, [_out("out.csv", expected)])

    schema2 = {"x": "decimal", "s": "str"}
    raw2 = [["1.50", ""], ["2.000", "z"]]
    rows2 = _typed(r, schema2, raw2)
    expected2 = r.csv_dicts(rows2, ["x", "s"], delim="|", decimal_sep=",", null="NULL")
    text2 = ("`decimal_sep=\",\"`, `null=\"NULL\"` and `delimiter=\"|\"` change the written decimals "
             "and nulls: " + _csv_txt(expected2))
    options = _ex(r, "test_examples_r24_null_decimal_delimiter", text2, [
        _reader("r", "a.csv", schema2),
        _writer(delimiter="|", decimal_sep=",", null="NULL")],
        {"a.csv": r.csv(raw2, list(schema2))}, [_out("out.csv", expected2)])
    return [allq, options]


# ---------------------------------------------------------------- R25 JSON Lines output

def _jsonl(records: list[dict], columns: list[str]) -> str:
    lines = [json.dumps({c: rec.get(c) for c in columns}, separators=(",", ":"), ensure_ascii=False)
             for rec in records]
    return "".join(line + "\n" for line in lines)


def _r25(r: Rules) -> list[Example]:
    schema = {"i": "int", "d": "decimal", "t": "timestamp", "s": "str"}
    ts = r.utc(2024, 5, 17, 13, 47, 29)
    raw = [["1", "1.50", r.fmt_ts(ts), "x"], ["", "", "", ""]]
    cols = list(schema)
    records = [{"i": 1, "d": "1.50", "t": r.fmt_ts(ts), "s": "x"},
               {"i": None, "d": None, "t": None, "s": None}]
    expected = _jsonl(records, cols)
    text = ("`write_jsonl` writes a decimal as a JSON string with its scale, a timestamp as in CSV, "
            "null as `null` and compact separators: " + _csv_txt(expected))
    basic = _ex(r, "test_examples_r25_basic", text, [
        _reader("r", "a.csv", schema), _jsonl_writer()],
        {"a.csv": r.csv(raw, cols)}, [_out("out.jsonl", expected)])

    schema2 = {"a.b": "int"}
    text2 = "`nest=true` turns the `a.b` column back into a nested object"
    nested = _ex(r, "test_examples_r25_nest", text2, [
        _reader("r", "a.csv", schema2), _jsonl_writer(nest=True)],
        {"a.csv": "a.b\n1\n"}, [_out("out.jsonl", '{"a":{"b":1}}\n')])

    text3 = "an empty stream writes an empty JSON Lines file"
    empty = _ex(r, "test_examples_r25_empty", text3, [
        _reader("r", "a.csv", schema), _jsonl_writer()],
        {"a.csv": "i,d,t,s\n"}, [_out("out.jsonl", "")])
    return [basic, nested, empty]


# ---------------------------------------------------------------- R26 partitioned output

S26 = {"region": "str", "ts": "timestamp", "amount": "int"}


def _r26(r: Rules) -> list[Example]:
    raw = [["b", "2024-01-01T00:00:00Z", "1"], ["a", "2024-01-02T00:00:00Z", "2"],
           ["a", "2024-01-03T00:00:00Z", "3"]]
    rows = _typed(r, S26, raw)
    parts = {}
    for key in ("a", "b"):
        member = [{"ts": row["ts"], "amount": row["amount"]} for row in rows if row["region"] == key]
        parts[f"out/region={key}/part.csv"] = r.csv_dicts(member, ["ts", "amount"])
    text = ("`partition_by=\"region\"` writes one `<dir>/<column>=<value>/part.csv` per value in "
            "ascending order and drops the partition column: " + _csv_txt(parts["out/region=a/part.csv"]))
    csv_parts = _ex(r, "test_examples_r26_csv", text, [
        _reader("r", "a.csv", S26),
        _writer("w", "out/data.csv", partition_by="region")],
        {"a.csv": r.csv(raw, list(S26))}, [f"assert res.outputs == {parts!r}"])

    raw2 = [["a", "2024-01-01T23:30:00-02:00", "1"]]
    ts = r.parse_ts("2024-01-01T23:30:00-02:00")
    day = ts.astimezone(timezone.utc).date().isoformat()
    text2 = ("a timestamp partition uses the UTC date, so `" + r.fmt_ts(ts) + "` goes to `" + day + "`")
    ts_parts = _ex(r, "test_examples_r26_timestamp", text2, [
        _reader("r", "a.csv", S26),
        _writer("w", "out/data.csv", partition_by="ts")],
        {"a.csv": r.csv(raw2, list(S26))}, [
            f"assert res.outputs == {{'out/ts={day}/part.csv': {r.csv([['a', 1]], ['region', 'amount'])!r}}}"])

    text3 = "for `write_jsonl` a partition file is `part.jsonl`"
    jsonl_records = [{"ts": r.fmt_ts(row["ts"]), "amount": row["amount"]}
                     for row in rows if row["region"] == "a"]
    jsonl_expected = _jsonl(jsonl_records, ["ts", "amount"])
    jsonl_parts = _ex(r, "test_examples_r26_jsonl", text3, [
        _reader("r", "a.csv", S26),
        _jsonl_writer("w", "out/data.jsonl", partition_by="region")],
        {"a.csv": r.csv(raw, list(S26))}, [
            f"assert sorted(res.outputs) == ['out/region=a/part.jsonl', 'out/region=b/part.jsonl']",
            f"assert res.outputs['out/region=a/part.jsonl'] == {jsonl_expected!r}"])
    # ``write_jsonl`` exists only when R25 is selected; the partition name example needs it.
    return [csv_parts, ts_parts, jsonl_parts] if r.has("R25") else [csv_parts, ts_parts]


# ---------------------------------------------------------------- R27 top-N summary

def _r27(r: Rules) -> list[Example]:
    schema = {"g": "str", "v": "int"}
    raw = [["a", "1"], ["a", "1"], ["a", "1"], ["a", "1"], ["a", ""]]
    rows = _typed(r, schema, raw)
    picked = _top_rows(rows, "v", 2)
    text = ("`top` with `n=2` resolves ties at the boundary by input order, filters a null `by` value "
            "and emits the selected rows unchanged: " + _csv_txt(r.csv_dicts(picked, ["g", "v"])))
    ties = _ex(r, "test_examples_r27_ties", text, [
        _reader("r", "a.csv", schema), _step("t", "top", by="v", n=2), _writer()],
        {"a.csv": r.csv(raw, list(schema))}, [
            _out("out.csv", r.csv_dicts(picked, ["g", "v"])),
            _report([r.counters("r", 5, 5), r.counters("t", 5, 2, rows_used=2, filtered=3),
                     r.counters("w", 2, 2)])])

    raw2 = [["a", "3"], ["a", "2"], ["a", "1"], ["b", "5"], ["b", "4"]]
    rows2 = _typed(r, schema, raw2)
    grouped = _top_rows(rows2, "v", 2, group="g")
    text2 = ("`top` with `group` takes the two largest rows per group, groups in ascending order: " +
             _csv_txt(r.csv_dicts(grouped, ["g", "v"])))
    groups = _ex(r, "test_examples_r27_group", text2, [
        _reader("r", "a.csv", schema), _step("t", "top", by="v", n=2, group="g"), _writer()],
        {"a.csv": r.csv(raw2, list(schema))}, [
            _out("out.csv", r.csv_dicts(grouped, ["g", "v"]))])
    return [ties, groups]


# ---------------------------------------------------------------- R28 incremental runs

S28 = {"ts": "timestamp", "v": "int"}


def _r28(r: Rules) -> list[Example]:
    raw = [["2024-01-01T00:00:00Z", "1"], ["2024-01-01T02:00:00Z", "2"],
           ["2024-01-01T03:00:00Z", "3"]]
    text = ("a reader with `incremental` emits every row on the first run; the second run over the "
            "same file filters all 3 rows and writes an empty file")
    second = Example(text, _fn("test_examples_r28_second_run", f"""
definition = {({'steps': [_reader("r", "a.csv", S28, incremental={"column": "ts"}), _writer()]})!r}
state = {{}}
text = {r.csv(raw, list(S28))!r}
pkg.Pipeline(definition, clock, state).run({{"a.csv": text}})
res = pkg.Pipeline(definition, clock, state).run({{"a.csv": text}})
assert res.outputs["out.csv"] == "ts,v\\n"
assert [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report] == {
    [r.counters("r", 3, 0, rows_used=0, filtered=3), r.counters("w", 0, 0)]!r}
"""))

    raw2 = [["2024-01-01T01:00:00Z", "1"], ["", "9"], ["2024-01-01T02:00:00Z", "2"]]
    kept_rows = [{"ts": r.parse_ts("2024-01-01T01:00:00Z"), "v": 1},
                 {"ts": r.parse_ts("2024-01-01T02:00:00Z"), "v": 2}]
    text2 = ("a row whose watermark column is null is not emitted, counts as filtered, and the new "
             "maximum is stored in `state`")
    nulls = Example(text2, _fn("test_examples_r28_null_watermark", f"""
definition = {({'steps': [_reader("r", "a.csv", S28, incremental={"column": "ts"}), _writer()]})!r}
state = {{}}
res = pkg.Pipeline(definition, clock, state).run({{"a.csv": {r.csv(raw2, list(S28))!r}}})
assert res.outputs["out.csv"] == {
    r.csv_dicts(kept_rows, ["ts", "v"])!r}
assert state != {{}}
assert [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report][0] == {
    r.counters("r", 3, 2, rows_used=2, filtered=1)!r}
"""))
    return [second, nulls]


# ---------------------------------------------------------------- R29 idempotent outputs

def _r29(r: Rules) -> list[Example]:
    schema = {"id": "int", "name": "str"}
    existing_raw = [["1", "a"], ["2", "b"], ["3", "c"]]
    incoming_raw = [["2", "B"], ["4", "d"]]
    expected_rows = [["1", "a"], ["2", "B"], ["3", "c"], ["4", "d"]]
    text = ("a `mode=\"merge\"` writer with `key=[\"id\"]` replaces the existing row `2` in place and "
            "appends the new row: " + _csv_txt(r.csv(expected_rows, ["id", "name"])))
    merge = _ex(r, "test_examples_r29_merge", text, [
        _reader("r", "a.csv", schema),
        _writer(mode="merge", key=["id"])],
        {"a.csv": r.csv(incoming_raw, list(schema)),
         "out.csv": r.csv(existing_raw, list(schema))}, [
            _out("out.csv", r.csv(expected_rows, ["id", "name"])),
            _report([r.counters("r", 2, 2), r.counters("w", 2, 2)])])

    text2 = ("running the same merge twice with the same input leaves the output unchanged, and the "
             "writer's `rows_out` counts its input rows, not the file rows")
    twice = Example(text2, _fn("test_examples_r29_merge_twice", f"""
definition = {({'steps': [_reader("r", "a.csv", schema), _writer(mode="merge", key=["id"])]})!r}
inputs = {{"a.csv": {r.csv(incoming_raw, list(schema))!r}, "out.csv": {r.csv(existing_raw, list(schema))!r}}}
first = pkg.Pipeline(definition, clock).run(inputs)
second = pkg.Pipeline(definition, clock).run({{**inputs, "out.csv": first.outputs["out.csv"]}})
assert second.outputs == first.outputs
assert second.outputs["out.csv"] == {r.csv(expected_rows, ["id", "name"])!r}
assert [x.rows_out for x in second.report] == [2, 2]
"""))
    return [merge, twice]


# ---------------------------------------------------------------- R30 late data

def _r30(r: Rules) -> list[Example]:
    g = _grace_delta(r)
    base = r.utc(2024, 5, 10, 12, 0, 0)
    stamp = lambda delta: r.fmt_ts(base + delta)
    first = [[stamp(timedelta(0)), "1"], [stamp(4 * g), "2"]]
    second = [[stamp(timedelta(0)), "1"], [stamp(3.5 * g), "9"], [stamp(4 * g), "2"]]
    text = ("with `grace` the rows with `watermark - grace < ts <= watermark` are emitted again: on the "
            "second run the rows at `" + stamp(timedelta(0)) + "` (filtered) are excluded and the two "
            "inside the window are re-processed")
    grace = Example(text, _fn("test_examples_r30_grace", f"""
steps = [{_reader("r", "a.csv", S28, incremental={"column": "ts"}, grace=r.C["grace"])!r}, {_writer()!r}]
definition = {{"steps": steps}}
state = {{}}
first = {first!r}
pkg.Pipeline(definition, clock, state).run({{"a.csv": {r.csv(first, list(S28))!r}}})
res = pkg.Pipeline(definition, clock, state).run({{"a.csv": {r.csv(second, list(S28))!r}}})
assert [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report][0] == {
    r.counters("r", 3, 2, rows_used=2, filtered=1)!r}
assert res.outputs["out.csv"] == {r.csv([[stamp(3.5 * g), 9], [stamp(4 * g), 2]], ["ts", "v"])!r}
"""))

    text2 = ("the grace window is exclusive at its lower edge: with watermark `" + stamp(4 * g) +
             "`, a row at `" + stamp(3 * g) + "` is filtered while one second later is emitted")
    second2 = [[stamp(3 * g), "1"], [stamp(3 * g + timedelta(seconds=1)), "2"]]
    boundary = Example(text2, _fn("test_examples_r30_boundary", f"""
steps = [{_reader("r", "a.csv", S28, incremental={"column": "ts"}, grace=r.C["grace"])!r}, {_writer()!r}]
definition = {{"steps": steps}}
state = {{}}
pkg.Pipeline(definition, clock, state).run({{"a.csv": {r.csv([[stamp(4 * g), "2"]], list(S28))!r}}})
res = pkg.Pipeline(definition, clock, state).run({{"a.csv": {r.csv(second2, list(S28))!r}}})
assert [(x.step, x.rows_in, x.rows_out, x.rows_used, x.filtered, x.rejected) for x in res.report][0] == {
    r.counters("r", 2, 1, filtered=1)!r}
assert res.outputs["out.csv"] == {
    r.csv([[stamp(3 * g + timedelta(seconds=1)), 2]], ["ts", "v"])!r}
"""))
    return [grace, boundary]


# ---------------------------------------------------------------- R31 explain

def _r31(r: Rules) -> list[Example]:
    text = ("`explain()` returns `r`, `f`, `w` in execution order with `inputs` equal to the step "
            "references, and the reader's `columns` are `[(\"id\", \"int\")]`")
    plan = _ex(r, "test_examples_r31_plan", text, [
        _reader("r", "a.csv", {"id": "int"}),
        _step("f", "filter", where={"col": "id", "op": ">", "value": 1}),
        _writer()], {}, run=False, checks=[
        'plan = pkg.Pipeline(definition, clock).explain()',
        'assert [(s.step, s.op) for s in plan] == [("r", "read_csv"), ("f", "filter"), ("w", "write_csv")]',
        'assert [list(s.inputs) for s in plan] == [[], ["r"], ["f"]]',
        'assert list(plan[0].columns) == [("id", "int")]'])

    text2 = ("for a `join` the `inputs` list has the main `input` first and then `right`")
    inputs = _ex(r, "test_examples_r31_join_inputs", text2, [
        _reader("l", "l.csv", {"id": "int"}),
        _reader("rr", "r.csv", {"rid": "int"}),
        _step("j", "join", input="l", right="rr", on=[["id", "rid"]], how="inner")], {}, run=False, checks=[
        'plan = pkg.Pipeline(definition, clock).explain()',
        'assert list(plan[2].inputs) == ["l", "rr"]'])

    text3 = "`explain()` raises `PipelineError` with the validation issues like `run`"
    broken = _ex(r, "test_examples_r31_issues", text3, [
        _reader("r", "a.csv", {"id": "int"}), _step("z", "nonsense")], {}, run=False, checks=[
        'with pytest.raises(pkg.PipelineError) as excinfo:',
        '    pkg.Pipeline(definition, clock).explain()',
        'assert [i.code for i in excinfo.value.issues] == ["BAD_STEP"]'])
    # a join reference is only explainable when R11 (the ``join`` step) is selected
    return [plan, inputs, broken] if r.has("R11") else [plan, broken]


# ---------------------------------------------------------------- R32 dependency order

def _r32(r: Rules) -> list[Example]:
    text = ("a step reference may name a step listed later: `r`, `s`, `w` run in topological order "
            "even though `w` is declared first")
    forward = _ex(r, "test_examples_r32_forward", text, [
        _writer(input="s"),
        _step("s", "select", input="r", columns=["id"]),
        _reader("r", "a.csv", {"id": "int"}),
    ], {"a.csv": "id\n1\n"}, [
        'assert [x.step for x in res.report] == ["r", "s", "w"]',
        _out("out.csv", r.csv([[1]], ["id"]))])

    text2 = ("a cycle is a `CYCLE` issue with a null `step` whose message names the steps of the "
             "cycle in list order")
    cycle = _ex(r, "test_examples_r32_cycle", text2, [
        _reader("r", "a.csv", {"id": "int"}),
        _step("s", "select", input="w", columns=["id"]),
        _writer(input="s"),
    ], {}, run=False, checks=[
        'issues = pkg.Pipeline(definition, clock).validate()',
        'assert [i.code for i in issues] == ["CYCLE"]',
        'assert issues[0].step is None',
        'assert issues[0].message.index("s") < issues[0].message.index("w")'])
    return [forward, cycle]


_BUILDERS = {
    "R01": _r01, "R02": _r02, "R03": _r03, "R04": _r04, "R05": _r05, "R06": _r06, "R07": _r07,
    "R08": _r08, "R09": _r09, "R10": _r10, "R11": _r11, "R12": _r12, "R13": _r13, "R14": _r14,
    "R15": _r15, "R16": _r16, "R17": _r17, "R18": _r18, "R19": _r19, "R20": _r20, "R21": _r21,
    "R22": _r22, "R23": _r23, "R24": _r24, "R25": _r25, "R26": _r26, "R27": _r27, "R28": _r28,
    "R29": _r29, "R30": _r30, "R31": _r31, "R32": _r32,
}


def examples(S: set[str], C: dict) -> dict[str, list[Example]]:
    r = Rules(C, set(S))
    out = {"CORE": _core(r)}
    for rid in TASK_REQS:
        if rid in S:
            out[rid] = _BUILDERS[rid](r)
    return out
