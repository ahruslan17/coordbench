"""Checks for the D2 hidden tests and their formulas.

These checks do not need an implementation of the interpreter: collection must work on an empty repository,
and the formulas are pure.  A throwaway implementation in /tmp is used when developing the tests, never here.
"""
from __future__ import annotations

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

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOMAIN_DIR = ROOT / "domains" / "d2_interpreter"
sys.path.insert(0, str(ROOT))

from build_task import load_domain  # noqa: E402

DOM = load_domain("d2_interpreter")
TASK_REQS = [r for r in sorted(DOM.REQS)]


def _load_formulas():
    spec = importlib.util.spec_from_file_location("d2_formulas_check", DOMAIN_DIR / "formulas.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


F = _load_formulas()
Rules = F.Rules


def _config(i: int):
    rng = random.Random(3000 + i)
    L = rng.randint(4, 32)
    level = ["low", "mid", "high"][i % 3]
    C = DOM.sample_constants(rng)
    S, _ = DOM.DOMAIN.pick(L, level, rng)
    G = sorted(rng.sample(DOM.INVARIANTS, 3))
    return S, G, C


# ------------------------------------------------------------------ formulas

@pytest.mark.parametrize("i", range(8))
def test_canonical_keyword_mapping_matches_domain(i):
    S, G, C = _config(i)
    snippets = [
        " ".join(DOM.CANON),
        "let x = 1\nvar y = 2\nfn f(a) { if a { return a } else { return b } }",
        'print("let if fn else while for in break continue match return raise try catch import pub assert")',
        "let fn = 1 # fn if let\nfn",
        "if true { let x = 1 } else { let y = 2 }",
        # R04: code inside `${...}` is code and is mapped, the literal text around it is not
        'print("let ${if true { let x = 1 } else { x }} fn")',
        'print("a${match 1 { _ => try { raise "E" } catch e { e } }}b")',
        'let s = "x${"inner ${while false { break }}"}"',
        'print("${fn(1)} ${var} ${import}")',
    ]

    for src in snippets:
        assert F.kw(C, src) == DOM.kw(C, src), (C["pkg"], src)


@pytest.mark.parametrize("i", range(20))
def test_error_codes_match_the_rendered_spec(i):
    S, G, C = _config(i)
    spec = DOM.render_spec(S, G, C)
    line = next(ln for ln in spec.splitlines() if ln.startswith("Every diagnostic"))
    announced = set(re.findall(r"`([A-Z][A-Z0-9_]*)`", line))
    assert announced == Rules(C, S).codes(), (sorted(announced), sorted(Rules(C, S).codes()))


@pytest.mark.parametrize("i", range(20))
def test_integer_formulas(i):
    S, G, C = _config(i)
    R = Rules(C, S)
    rng = random.Random(i)
    pairs = [(-7, 2), (7, -2), (-7, -2), (0, 3), (5, 5), (-5, 5)]
    pairs += [(rng.randint(-10**6, 10**6), rng.choice([-3, -2, -1, 1, 2, 3])) for _ in range(50)]
    for a, b in pairs:
        q, r = R.div(a, b), R.rem(a, b)
        assert a == q * b + r, (R.div_floor, a, b, q, r)
        assert R.in_range(q) and R.in_range(r)
        if R.div_floor:
            assert r == 0 or (r > 0) == (b > 0), (a, b, q, r)
        else:
            assert r == 0 or (r > 0) == (a > 0), (a, b, q, r)
        assert abs(r) < abs(b)
    assert R.rem(*pairs[0]) == (-7 % 2 if R.div_floor else -1)


def test_printed_forms_and_scales():
    C = DOM.sample_constants(random.Random(99))
    R = Rules(C, {"R01", "R02", "R06", "R07", "R08"})
    assert R.show(12) == "12"
    assert R.show(True) == "true" and R.show(False) == "false"
    assert R.show("a\nb") == "a\nb"                       # top level: raw text
    assert R.show_nested('a\nb"c\\d\t') == '"a\\nb\\"c\\\\d\\t"'
    assert R.show([1, "a", True, None]) == '[1, "a", true, nil]'
    assert R.show({"b": 1, "a": [None]}) == "{b: 1, a: [nil]}"
    assert R.show(Decimal("3.10")) == "3.10"
    assert R.show(Decimal("10.000")) == "10.000"
    assert R.scale(Decimal("1.5")) == 1
    assert R.dec_add(Decimal("1.5"), Decimal("2.250")) == Decimal("3.750")
    assert R.scale(R.dec_add(Decimal("1.5"), Decimal("2.250"))) == 3
    assert R.scale(R.dec_mul(Decimal("2.0"), Decimal("3.00"))) == 3
    assert R.int_to_dec(3) == Decimal(3) and R.scale(R.int_to_dec(3)) == 0
    assert R.line(1, True, "x") == "1 true x"
    assert R.line() == ""


def test_list_and_record_formulas():
    C = DOM.sample_constants(random.Random(7))
    R = Rules(C, {"R01", "R06", "R07"})
    xs = [0, 1, 2, 3, 4]
    assert R.slice(xs, 1, 3) == [1, 2]
    assert R.slice(xs, None, 2) == [0, 1]
    assert R.slice(xs, 3, None) == [3, 4]
    assert R.slice(xs, 2, 99) == [2, 3, 4]
    assert R.slice(xs, 99, None) == []
    assert R.slice(xs, 3, 1) == []
    assert R.push(xs, 9) == [0, 1, 2, 3, 4, 9] and xs == [0, 1, 2, 3, 4]
    assert R.cat([1], [2]) == [1, 2]
    assert R.eq({"a": 1, "b": [2]}, {"b": [2], "a": 1})
    assert not R.eq({"a": 1}, {"a": 2})
    assert R.eq([1, [2, "x"]], [1, [2, "x"]])
    assert R.with_field({"a": 1}, "a", 9) == {"a": 9}
    assert list(R.with_field({"a": 1}, "b", 2)) == ["a", "b"]
    assert R.index_ok(3, 2) and not R.index_ok(3, 3)
    assert R.index_ok(3, -3) == R.neg_index
    assert R.pos("let x = 1\nx + y", "x", 1) == (2, 1)
    assert R.pos('let s = "abc"\ns[5]', "[5]") == (2, 2)
    assert R.pos("  if true {", "true") == (1, 6)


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
        task = {"task_id": f"d2-{i}", "domain": "d2_interpreter", "requirements": sorted(S),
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
    task = {"task_id": "d2-markers", "domain": "d2_interpreter", "requirements": sorted(S),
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
            by_inv[g] += 1
        for r in TASK_REQS:
            if re.search(rf"::test_r{r[1:]}_", row["id"]):
                targeted[r] += 1
    for r, n in by_req.items():
        assert n >= 4, f"{r} appears in only {n} tests"
    for r, n in targeted.items():
        assert 4 <= n <= 8, f"{r}: {n} dedicated tests"
    for g, n in by_inv.items():
        assert 3 <= n <= 6, f"{g}: {n} tests"
    assert core >= 30, f"only {core} core tests"

    # Every coupling edge of the domain graph has its own edge test (E3-E5).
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
    """tests/COVERAGE.md maps every requirement, edge and invariant to tests (E5 acceptance)."""
    text = (DOMAIN_DIR / "tests" / "COVERAGE.md").read_text()
    for r in DOM.REQS:
        assert r in text, f"{r} missing from COVERAGE.md"
    for a, b in DOM._EDGE_LIST:
        assert f"{a}-{b}" in text, f"edge {a}-{b} missing from COVERAGE.md"
    for g in DOM.INVARIANTS:
        assert g in text, f"{g} missing from COVERAGE.md"
