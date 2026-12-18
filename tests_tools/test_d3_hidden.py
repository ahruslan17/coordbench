"""Checks for the D3 hidden tests and their formulas.

These checks do not need an implementation of the engine: collection must work on an empty repository, and
the formulas are pure.  A throwaway implementation in ``/tmp`` was used while developing the tests, never here.
"""
from __future__ import annotations

import datetime
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOMAIN_DIR = ROOT / "domains" / "d3_etl"
sys.path.insert(0, str(ROOT))

from build_task import load_domain  # noqa: E402

DOM = load_domain("d3_etl")
TASK_REQS = sorted(DOM.REQS)


def _load_formulas():
    spec = importlib.util.spec_from_file_location("d3_formulas_check", DOMAIN_DIR / "formulas.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


F = _load_formulas()
Rules = F.Rules


def _config(i: int):
    rng = random.Random(5000 + i)
    L = rng.randint(4, 32)
    level = ["low", "mid", "high"][i % 3]
    C = DOM.sample_constants(rng)
    S, _ = DOM.DOMAIN.pick(L, level, rng)
    G = sorted(rng.sample(DOM.INVARIANTS, 3))
    return S, G, C


# ------------------------------------------------------------------ formulas

@pytest.mark.parametrize("i", range(20))
def test_reject_codes_match_the_rendered_spec(i):
    S, G, C = _config(i)
    values = DOM.render_values(set(S) | set(G), C)
    announced = set(re.findall(r"`([A-Z][A-Z0-9_]*)`", values["reject_codes"]))
    assert announced == Rules(C, S).reject_codes(), (sorted(announced), sorted(Rules(C, S).reject_codes()))


@pytest.mark.parametrize("i", range(10))
def test_format_names_match_the_domain_tables(i):
    S, G, C = _config(i)
    d = datetime.date(2024, 3, 7)
    for name in DOM.DATE_FORMATS:
        R = Rules(dict(C, date_format=name), S)
        assert R.date_text(d) == d.strftime(DOM.DATE_FORMATS[name]), name
        assert R.parse_date(R.date_text(d), name) == d
    dt = datetime.datetime(2024, 3, 7, 14, 5, 9)
    for name in DOM.TS_FORMATS:
        R = Rules(dict(C, ts_format=name), S)
        assert R.ts_fmt_text(dt) == dt.strftime(DOM.TS_FORMATS[name]), name


def test_csv_writing_and_reading_agree():
    C = DOM.sample_constants(random.Random(21))
    R = Rules(C, {"G1"})
    rows = [["a", None, 1, Decimal("12.50")], ['x,y', 'q"q', -3, Decimal("0.5")]]
    text = R.csv(rows, ["s", "n", "i", "d"])
    assert text.endswith("\n")
    assert 'x,y' in text and '"x,y"' in text and '"q""q"' in text
    assert text.splitlines()[0] == "s,n,i,d"
    assert text.splitlines()[1] == "a,,1,12.50"


def test_value_parsing_and_printed_forms():
    C = DOM.sample_constants(random.Random(7))
    R = Rules(C, {"G1"})
    assert R.parse_int("-12") == -12
    for bad in ("+1", "1.0", " 1", "1 ", ""):
        with pytest.raises(F.BadValue):
            R.parse_int(bad)
    assert R.parse_decimal("12.50") == Decimal("12.50")
    assert R.parse_decimal("12.50").as_tuple().exponent == -2
    assert R.parse_decimal("12,50", ",") == Decimal("12.50")
    assert R.fmt_ts(R.parse_ts("2024-01-15T10:00:00+02:00")) == "2024-01-15T08:00:00Z"
    assert R.parse_ts("2024-01-15T10:00:00Z").tzinfo is not None
    if R.null_literal is not None:
        assert R.is_null(R.null_literal)
    assert R.is_null("")
    assert R.field_text(None) == ""
    assert R.field_text(Decimal("3.00")) == "3.00"


@pytest.mark.parametrize("zone", DOM.ZONES)
def test_dst_probes_agree_with_zoneinfo(zone):
    C = DOM.sample_constants(random.Random(3))
    C["zone"] = zone
    R = Rules(C, {"G2"})
    probes = R.dst_probes()
    z = ZoneInfo(zone)
    if probes is None:
        # no transition in 2024: every local time round-trips and is unambiguous
        for month in (1, 7):
            local = datetime.datetime(2024, month, 15, 2, 30)
            assert local.replace(tzinfo=z, fold=0).astimezone(datetime.timezone.utc) == \
                local.replace(tzinfo=z, fold=1).astimezone(datetime.timezone.utc)
        return
    amb = probes["ambiguous"]
    assert amb.replace(tzinfo=z, fold=0).astimezone(datetime.timezone.utc) == probes["ambiguous_utc"]
    gap = probes["nonexistent"]
    with pytest.raises(F.BadValue):
        R.parse_ts(gap.isoformat(sep="T"))


def test_condition_null_semantics():
    R = Rules(DOM.sample_constants(random.Random(9)), {"G1"})
    row = {"i": 1}
    null_row = {"i": None}
    for op in ("==", "!=", "<", "<=", ">", ">="):
        assert R.eval_cond({"col": "i", "op": op, "value": 1}, null_row) is False
    assert R.eval_cond({"not": {"col": "i", "op": "==", "value": 1}}, null_row) is True
    assert R.eval_cond({"and": [{"col": "i", "op": "==", "value": 1}]}, row) is True


def test_duplicate_policies():
    R = Rules(DOM.sample_constants(random.Random(5)), {"R08"})
    rows = [{"id": 1, "v": "a"}, {"id": 1, "v": "b"}, {"id": 2, "v": "c"}, {"id": None, "v": "n"}]
    kept, dropped, nulls, dups = R.key_duplicates(rows, ["id"], "first")
    assert [r["v"] for r in kept] == ["a", "c"] and len(dropped) == 1 and len(nulls) == 1 and not dups
    kept, dropped, nulls, dups = R.key_duplicates(rows, ["id"], "last")
    assert [r["v"] for r in kept] == ["b", "c"] and len(dropped) == 1
    kept, dropped, nulls, dups = R.key_duplicates(rows, ["id"], "reject")
    assert [r["v"] for r in kept] == ["a", "c"] and len(dups) == 1 and not dropped


# ------------------------------------------------------------------ R09-R20 formulas

def test_r09_division_formula():
    C = DOM.sample_constants(random.Random(31))
    R = Rules(C, {"R09"})
    scale = C["div_scale"]
    assert len(str(R.div(1, 8)).split(".")[1]) == scale
    assert R.div(1, 0) is None and R.div(None, 2) is None
    assert str(R.div(10, 4)) == str(R.quantize(Decimal("2.5"), scale))
    assert R.quantize(Decimal("0.125"), 2) == Decimal("0.12")    # half-even
    assert R.quantize(Decimal("0.135"), 2) == Decimal("0.14")


def test_r10_group_formula():
    C = DOM.sample_constants(random.Random(32))
    R = Rules(C, {"R10", "G3"})
    rows = [{"g": "b", "v": 1}, {"g": None, "v": 2}, {"g": "a", "v": None}]
    out = R.group(rows, ["g"], {"n": {"fn": "count"}, "c": {"fn": "count", "col": "v"},
                                "s": {"fn": "sum", "col": "v"}})
    assert [r["g"] for r in out] == ["a", "b", None]
    assert out[0]["c"] == 0 and out[0]["s"] is None and out[0]["n"] == 1


def test_r11_join_formula():
    C = DOM.sample_constants(random.Random(33))
    R = Rules(C, {"R11", "G1", "G3"})
    left = [{"id": 1, "name": "a"}, {"id": 2, "name": "b"}, {"id": None, "name": "n"}]
    right = [{"rid": 1, "name": "r"}, {"rid": 1, "name": "s"}, {"rid": None, "name": "z"}]
    cols = R.join_columns(["id", "name"], ["rid", "name"], [["id", "rid"]])
    assert cols == ["id", "name", "name_r"]
    out = R.join(left, right, [["id", "rid"]], "inner", ["id", "name"], ["rid", "name"])
    assert [(r["id"], r["name_r"]) for r in out] == [(1, "r"), (1, "s")]


def test_r12_window_formula():
    C = DOM.sample_constants(random.Random(34))
    R = Rules(C, {"R12"})
    rows = [{"g": "x", "v": 10}, {"g": "x", "v": 10}, {"g": "x", "v": 20}]
    out = R.window(rows, ["g"], [["v", "asc"]], {"rk": {"fn": "rank"}, "dr": {"fn": "dense_rank"},
                                                 "rn": {"fn": "row_number"}})
    assert [r["rk"] for r in out] == [1, 1, 3]
    assert [r["dr"] for r in out] == [1, 1, 2]
    assert [r["rn"] for r in out] == [1, 2, 3]


def test_r13_dedupe_formula():
    C = DOM.sample_constants(random.Random(35))
    R = Rules(C, {"R13"})
    rows = [{"k": "a", "v": 1}, {"k": "b", "v": 9}, {"k": "a", "v": 3}]
    kept, removed = R.dedupe(rows, ["k"], {"max": "v"})
    assert [r["v"] for r in kept] == [3, 9] and removed == 1
    kept, removed = R.dedupe(rows, ["k"], "first")
    assert [r["v"] for r in kept] == [1, 9] and removed == 1


def test_r15_bucket_formula():
    C = DOM.sample_constants(random.Random(36))
    R = Rules(C, {"R15"})
    ts = R.parse_ts("2024-05-17T13:47:29Z")
    assert R.bucket(ts, "15m") == R.parse_ts("2024-05-17T13:45:00Z")
    assert R.bucket(ts, "1h") == R.parse_ts("2024-05-17T13:00:00Z")
    assert R.bucket(ts, "1d") == R.parse_ts("2024-05-17T00:00:00Z")
    assert R.bucket(R.parse_ts("2024-01-01T00:00:00Z"), "7d") == R.parse_ts("2023-12-28T00:00:00Z")
    assert R.bucket(None, "1h") is None


def test_r16_conversion_formula():
    C = DOM.sample_constants(random.Random(37))
    R = Rules(C, {"R16"})
    rates = [{"currency": "X", "valid_from": R.parse_ts("2024-01-01T00:00:00Z"), "rate": Decimal("2.0")},
             {"currency": "X", "valid_from": R.parse_ts("2024-06-01T00:00:00Z"), "rate": Decimal("3.0")}]
    assert R.as_of_rate(rates, "X", R.parse_ts("2024-03-01T00:00:00Z")) == Decimal("2.0")
    assert R.as_of_rate(rates, "X", R.parse_ts("2024-07-01T00:00:00Z")) == Decimal("3.0")
    assert R.as_of_rate(rates, "Y", R.parse_ts("2024-07-01T00:00:00Z")) is None
    assert R.convert(Decimal("3.01"), Decimal("0.5")) == Decimal("1.50")
    assert R.convert(Decimal("10.005"), Decimal("1")) == Decimal("10.00")


def test_r17_r20_formulas():
    C = DOM.sample_constants(random.Random(38))
    R = Rules(C, {"R17", "R18", "R19", "R20"})
    now = R.utc(2024, 3, 1)
    current = [{"id": 1, "plan": "a", "valid_from": R.utc(2024, 1, 1), "valid_to": None}]
    out = R.scd2([{"id": 1, "plan": "b"}], current, ["id"], ["plan"], now,
                 ["id", "plan", "valid_from", "valid_to"])
    assert [r["plan"] for r in out] == ["a", "b"]
    assert out[0]["valid_to"] == now and out[1]["valid_from"] == now
    assert R.normalize("  A   b ", ["trim", "lower", "collapse_spaces"]) == "a b"
    assert R.lookup("x", [{"from": "x", "to": "1"}, {"from": "x", "to": "2"}]) == "1"
    assert R.split_parts("x,y", ",", 3) == ["x", "y", None]
    assert R.explode_parts("", ";") == [None]


def test_e8b_formulas_after_the_clarified_spec():
    C = DOM.sample_constants(random.Random(39))
    R = Rules(C, {"R09", "R10", "R12", "R13", "R14", "R16", "R18", "G5"})
    # rows_used: the identity helper defaults to rows_out and accepts reshaping counts
    assert R.counters("s", 3, 2) == ("s", 3, 2, 2, 0, 0)
    assert R.counters("j", 3, 1, filtered=2, rows_used=1) == ("j", 3, 1, 1, 2, 0)
    # R09: int counts as scale 0; + - keep max, * sums, / is div_scale
    plus = {"op": "+", "args": [{"col": "d"}, {"lit": "0.5", "type": "decimal"}]}
    times = {"op": "*", "args": [{"col": "d"}, {"lit": "0.5", "type": "decimal"}]}
    assert str(R.compute({"d": Decimal("1.50")}, plus)) == "2.00"
    assert str(R.compute({"d": Decimal("1.50")}, times)) == "0.750"
    assert str(R.compute({"d": Decimal("1.50")},
                         {"op": "/", "args": [{"col": "d"}, {"lit": 4, "type": "int"}]})) \
        == str(R.quantize(Decimal("0.375"), C["div_scale"]))
    # concat turns values into text (null -> empty)
    assert R.compute({"d": Decimal("1.50"), "i": 7},
                     {"op": "concat", "args": [{"col": "i"}, {"col": "d"}]}) == "71.50"
    # R10: decimal sum keeps the largest scale; counts are ints
    grouped = R.group([{"g": "a", "d": Decimal("1.50")}, {"g": "a", "d": Decimal("2.000")}],
                      ["g"], {"s": {"fn": "sum", "col": "d"}, "n": {"fn": "count", "col": "d"}})
    assert str(grouped[0]["s"]) == "3.500" and grouped[0]["n"] == 2
    # R12: nulls last asc / first desc; running_sum skips nulls; lag default 1
    rows = [{"g": "a", "v": None}, {"g": "a", "v": 3}]
    win = R.window(rows, ["g"], [["v", "asc"]],
                   {"s": {"fn": "running_sum", "col": "v"}, "l": {"fn": "lag", "col": "v"}})
    assert [r["s"] for r in win] == [3, 3]
    assert [r["l"] for r in win] == [3, None]
    win = R.window(rows, ["g"], [["v", "desc"]], {"rn": {"fn": "row_number"}})
    assert [r["rn"] for r in win] == [1, 2]
    # R13: null keys are never duplicates
    kept, removed = R.dedupe([{"k": None, "v": 1}, {"k": "a", "v": 2}, {"k": None, "v": 3}],
                             ["k"], "first")
    assert [r["v"] for r in kept] == [1, 2, 3] and removed == 0
    # R14: null pivot-column rows are filtered, missing cells null/0, index first
    pv = R.pivot([{"r": "a", "k": "x", "v": 1}, {"r": "b", "k": None, "v": 2}],
                 "r", "k", "v", "sum")
    assert pv == [{"r": "a", "x": 1}]
    assert R.pivot_counts([{"r": "a", "k": "x"}, {"r": "b", "k": None}], "k") == (1, 1)
    # first takes the first non-null value; count counts non-null values; the null index row is last
    cells = [{"r": "a", "k": "x", "v": None}, {"r": "a", "k": "x", "v": 1},
             {"r": None, "k": "x", "v": 2}]
    assert R.pivot(cells, "r", "k", "v", "first") == [{"r": "a", "x": 1}, {"r": None, "x": 2}]
    assert R.pivot(cells, "r", "k", "v", "count") == [{"r": "a", "x": 1}, {"r": None, "x": 1}]
    only_null = [{"r": "a", "k": "x", "v": None}]
    assert R.pivot(only_null, "r", "k", "v", "first") == [{"r": "a", "x": None}]
    assert R.pivot(only_null, "r", "k", "v", "count") == [{"r": "a", "x": 0}]
    # R16: ties keep the later rate; a null amount is null, not a reject
    rates = [{"currency": "X", "valid_from": R.utc(2024, 1, 1), "rate": Decimal("2.0")},
             {"currency": "X", "valid_from": R.utc(2024, 1, 1), "rate": Decimal("3.0")}]
    assert R.as_of_rate(rates, "X", R.utc(2024, 2, 1)) == Decimal("3.0")
    assert R.as_of_rate(rates, None, R.utc(2024, 2, 1)) is None
    assert R.convert(None, Decimal("2.0")) is None
    # R18: trim/collapse work on spaces, tabs, \r, \n
    assert R.normalize("\t a\r\nb \n", ["trim"]) == "a\r\nb"
    assert R.normalize(" a\t\tb\n", ["collapse_spaces"]) == " a b "


# ------------------------------------------------------------------ hidden test collection

PLUGIN = '''
import json, os
def pytest_collection_modifyitems(config, items):
    rows = []
    for it in items:
        marks = {name: [a for m in it.iter_markers(name) for a in m.args]
                 for name in ("reqs", "absent", "inv")}
        rows.append({"id": it.nodeid, "marks": {k: v for k, v in marks.items() if v}})
    with open(os.environ["MARKERS_OUT"], "w") as f:
        json.dump(rows, f)
'''


def _stage(tmp_path: Path, task: dict) -> Path:
    hidden = tmp_path / "hidden"
    (hidden / "tests").mkdir(parents=True)
    for src in (DOMAIN_DIR / "tests").glob("*.py"):
        shutil.copy2(src, hidden / "tests" / src.name)
    shutil.copy2(DOMAIN_DIR / "formulas.py", hidden / "formulas.py")
    (hidden / "task.json").write_text(json.dumps(task))
    (tmp_path / "marker_dump.py").write_text(PLUGIN)
    return hidden


def _collect(tmp_path: Path, hidden: Path, markers: bool = False):
    env = {**os.environ, "COORDBENCH_TASK": str(hidden / "task.json"),
           "PYTHONDONTWRITEBYTECODE": "1"}
    args = [sys.executable, "-m", "pytest", "--collect-only", "-q", str(hidden / "tests"),
            "-p", "no:cacheprovider"]
    if markers:
        out = tmp_path / "markers.json"
        env["MARKERS_OUT"] = str(out)
        args += ["-p", "marker_dump"]
    proc = subprocess.run(args, cwd=str(tmp_path), env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout[-4000:] + proc.stderr[-4000:]
    ids = [ln.strip() for ln in proc.stdout.splitlines() if "::" in ln]
    if markers:
        return ids, json.loads((tmp_path / "markers.json").read_text())
    return ids


def test_collection_works_on_random_configurations(tmp_path):
    for i in range(20):
        S, G, C = _config(i)
        task = {"task_id": f"d3-{i}", "domain": "d3_etl", "requirements": sorted(S),
                "invariants": G, "constants": C}
        d = tmp_path / f"cfg{i}"
        d.mkdir()
        hidden = _stage(d, task)
        ids = _collect(d, hidden)
        assert ids, f"no tests collected for config {i}: {sorted(S)}"
        assert len(ids) == len(set(ids)), f"duplicate node ids in config {i}"


def test_marker_counts_and_deselection(tmp_path):
    S = set(DOM.REQS)
    G = list(DOM.INVARIANTS)
    C = DOM.sample_constants(random.Random(11))
    task = {"task_id": "d3-markers", "domain": "d3_etl", "requirements": sorted(S),
            "invariants": G, "constants": C}
    hidden = _stage(tmp_path, task)
    ids, rows = _collect(tmp_path, hidden, markers=True)
    assert len(ids) == len(rows)

    by_req: dict[str, int] = {r: 0 for r in TASK_REQS}
    by_inv: dict[str, int] = {g: 0 for g in G}
    targeted: dict[str, int] = {r: 0 for r in TASK_REQS}
    core = 0
    for row in rows:
        marks = row["marks"]
        if not marks:
            core += 1
        for r in marks.get("reqs", []):
            if r in by_req:
                by_req[r] += 1
        for g in marks.get("inv", []):
            if g in by_inv:
                by_inv[g] += 1
        for r in TASK_REQS:
            if re.search(rf"::test_r{r[1:]}_", row["id"]):
                targeted[r] += 1
    for r in TASK_REQS:
        assert 4 <= targeted[r] <= 8, f"{r}: {targeted[r]} dedicated tests"
        assert by_req[r] >= 4, f"{r} appears in only {by_req[r]} tests"
    for g, n in by_inv.items():
        assert 3 <= n <= 6, f"{g}: {n} tests"
    assert core >= 30, f"only {core} core tests"

    # Every coupling edge of the domain graph is covered by the tests written so far: R01-R08 (E7),
    # every edge that involves R09-R20 (E8) and every remaining edge involving R21-R32 (E9).
    edge_ids = {row["id"] for row in rows}
    for a, b in DOM._EDGE_LIST:
        prefix = f"test_edge_{a.lower()}_{b.lower()}_"
        assert any(prefix in nodeid for nodeid in edge_ids), f"no edge test {a}-{b} ({prefix})"

    # Deselect one requirement: the collected set must shrink and stay a subset.
    less = dict(task, requirements=sorted(S - {"R01"}))
    hidden_less = _stage(tmp_path / "less", less)
    ids_less = _collect(tmp_path / "less", hidden_less)
    assert set(ids_less) < set(ids)
    needed = {row["id"] for row in rows if "R01" in row["marks"].get("reqs", [])}
    assert needed, "no test is marked with R01"
    assert not (needed & set(ids_less)), "reqs(R01) tests were collected without R01"

    # Deselect an invariant likewise.
    no_g1 = dict(task, invariants=[g for g in G if g != "G1"])
    hidden_g1 = _stage(tmp_path / "nog1", no_g1)
    ids_g1 = _collect(tmp_path / "nog1", hidden_g1)
    needed_g1 = {row["id"] for row in rows if "G1" in row["marks"].get("inv", [])}
    assert needed_g1 and not (needed_g1 & set(ids_g1))


def test_coverage_table_covers_the_whole_domain():
    """tests/COVERAGE.md maps every requirement, edge and invariant to tests (E9 acceptance)."""
    text = (DOMAIN_DIR / "tests" / "COVERAGE.md").read_text()
    for r in DOM.REQS:
        assert r in text, f"{r} missing from COVERAGE.md"
    for a, b in DOM._EDGE_LIST:
        assert f"{a}-{b}" in text, f"edge {a}-{b} missing from COVERAGE.md"
    for g in DOM.INVARIANTS:
        assert g in text, f"{g} missing from COVERAGE.md"
