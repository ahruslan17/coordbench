"""Domain D3: declarative ETL pipeline engine. Requirement metadata, coupling graph, constant sampler, spec rendering."""
from __future__ import annotations

import importlib.util
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coordbench_core import Domain, parse_sections, render_section  # noqa: E402

HERE = Path(__file__).resolve().parent

_spec = importlib.util.spec_from_file_location("d3_domain_examples", HERE / "examples.py")
_examples_module = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _examples_module
_spec.loader.exec_module(_examples_module)
build_examples = _examples_module.examples

REQS = {
    "R01": "CSV dialects", "R02": "JSON Lines input", "R03": "Fixed-width input", "R04": "Multiple input files",
    "R05": "Type formats", "R06": "Schema evolution", "R07": "Allowed values", "R08": "Primary keys",
    "R09": "Computed columns", "R10": "Grouping", "R11": "Joins", "R12": "Window functions", "R13": "Deduplication",
    "R14": "Pivot and unpivot", "R15": "Time windows", "R16": "Currency conversion",
    "R17": "Slowly changing dimension", "R18": "String normalization", "R19": "Lookup tables",
    "R20": "Explode and split", "R21": "Quality checks", "R22": "Reject threshold", "R23": "Quality report",
    "R24": "CSV output options", "R25": "JSON Lines output", "R26": "Partitioned output", "R27": "Top-N summary",
    "R28": "Incremental runs", "R29": "Idempotent outputs", "R30": "Late data", "R31": "Explain",
    "R32": "Dependency order",
}

REQUIRES = {"R30": [["R28"]]}

_EDGE_LIST = [
    ("R02", "R06"), ("R04", "R06"), ("R01", "R04"), ("R03", "R04"), ("R02", "R04"),
    ("R11", "R08"), ("R11", "R18"), ("R11", "R19"), ("R13", "R08"), ("R16", "R05"), ("R16", "R11"),
    ("R17", "R28"), ("R17", "R08"), ("R28", "R29"), ("R28", "R30"), ("R29", "R30"), ("R29", "R08"),
    ("R21", "R22"), ("R21", "R23"), ("R22", "R23"), ("R07", "R23"), ("R08", "R23"),
    ("R14", "R06"), ("R14", "R31"), ("R31", "R06"), ("R31", "R32"), ("R31", "R09"), ("R31", "R10"), ("R31", "R11"),
    ("R24", "R05"), ("R25", "R02"), ("R10", "R09"), ("R10", "R15"), ("R26", "R15"), ("R26", "R24"),
    ("R27", "R10"), ("R07", "R18"), ("R12", "R15"), ("R12", "R13"), ("R20", "R21"), ("R05", "R15"),
    ("R09", "R05"), ("R26", "R25"), ("R32", "R11"), ("R32", "R16"), ("R32", "R19"),
]

DOMAIN = Domain(reqs=REQS, requires=REQUIRES, edges={frozenset(e) for e in _EDGE_LIST})
INVARIANTS = ["G1", "G2", "G3", "G4", "G5"]

WRAPPERS = [
    dict(engine_name="Ledgerline", pkg="ledgerline", desc="daily sales exports of a chain of stores"),
    dict(engine_name="Sensorium", pkg="sensorium", desc="readings from environmental sensors"),
    dict(engine_name="Freightflow", pkg="freightflow", desc="shipment records of a logistics company"),
]
ZONES = ["Europe/Prague", "America/New_York", "Asia/Kolkata", "Australia/Sydney"]
DATE_FORMATS = {"DD.MM.YYYY": "%d.%m.%Y", "MM/DD/YYYY": "%m/%d/%Y", "YYYYMMDD": "%Y%m%d"}
TS_FORMATS = {"DD.MM.YYYY HH:MM": "%d.%m.%Y %H:%M", "YYYY/MM/DD HH:MM:SS": "%Y/%m/%d %H:%M:%S"}


def sample_constants(rng: random.Random) -> dict:
    w = rng.choice(WRAPPERS)
    df = rng.choice(sorted(DATE_FORMATS)); tf = rng.choice(sorted(TS_FORMATS))
    tgt = rng.choice(["EUR", "USD", "CZK"])
    return dict(
        engine_name=w["engine_name"], pkg=w["pkg"], wrapper_desc=w["desc"],
        zone=rng.choice(ZONES), delims=[",", ";", "\t", "|"],
        decimal_sep=",", date_format=df, ts_format=tf,
        extra_default=rng.choice(["ignore", "error"]), dup_policy=rng.choice(["first", "last", "reject"]),
        div_scale=rng.choice([2, 4, 6]), avg_scale=rng.choice([2, 4]),
        bucket_size=rng.choice(["15m", "1h", "1d", "7d"]), target_currency=tgt,
        reject_ratio=rng.choice(["0.05", "0.1", "0.2"]), top_n=rng.choice([3, 5]),
        grace=rng.choice(["1h", "6h", "1d"]), null_literal=rng.choice([None, "NULL"]),
    )


# ---------------------------------------------------------------- build hooks (see docs/tasks/E10.md)

def PKG(C: dict) -> str:
    """Name of the Python package the agent has to build."""
    return C["pkg"]


def stub(C: dict) -> dict[str, str]:
    """Type G starting repository: the package facade, raising ``NotImplementedError``."""
    return {f'{C["pkg"]}/__init__.py':
            '"""Declarative data pipeline engine. See spec.md."""\n\n\n'
            "class Issue:\n"
            "    def __init__(self, *args, **kwargs):\n"
            "        raise NotImplementedError\n\n\n"
            "class Reject:\n"
            "    def __init__(self, *args, **kwargs):\n"
            "        raise NotImplementedError\n\n\n"
            "class StepReport:\n"
            "    def __init__(self, *args, **kwargs):\n"
            "        raise NotImplementedError\n\n\n"
            "class PlanStep:\n"
            "    def __init__(self, *args, **kwargs):\n"
            "        raise NotImplementedError\n\n\n"
            "class RunResult:\n"
            "    def __init__(self, *args, **kwargs):\n"
            "        raise NotImplementedError\n\n\n"
            "class PipelineError(Exception):\n"
            "    def __init__(self, *args, **kwargs):\n"
            "        raise NotImplementedError\n\n\n"
            "class Pipeline:\n"
            "    def __init__(self, definition, clock, state=None):\n"
            "        raise NotImplementedError\n"}


def visible_conftest(C: dict) -> str:
    """``conftest.py`` of the starting repository, next to the generated example tests."""
    pkg = C["pkg"]
    return ('"""Fixtures for the visible example tests."""\n'
            "import datetime\n\n"
            "import pytest\n\n\n"
            "def _default_now():\n"
            "    return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)\n\n\n"
            "class FakeClock:\n"
            "    def __init__(self, now=None):\n"
            "        self._now = now or _default_now()\n\n"
            "    def now(self):\n"
            "        return self._now\n\n"
            "    def set(self, value):\n"
            "        if value.tzinfo is None:\n"
            "            raise ValueError(\"the clock must be timezone-aware\")\n"
            "        self._now = value.astimezone(datetime.timezone.utc)\n\n"
            "    def advance(self, **delta):\n"
            "        self._now = self._now + datetime.timedelta(**delta)\n\n\n"
            "@pytest.fixture\n"
            "def clock():\n"
            "    return FakeClock()\n\n\n"
            "@pytest.fixture\n"
            f"def pkg():\n"
            f"    import {pkg}\n"
            f"    return {pkg}\n")


def _examples_block(exs) -> str:
    if not exs:
        return ""
    return "\n\n**Examples.**\n" + "\n".join(f"- {e.text}" for e in exs) + "\n"


def render_values(S: set[str], C: dict) -> dict:
    api = []
    if "R31" in S: api.append("    def explain(self) -> list[PlanStep]")
    rr = []
    if "R21" in S: rr.append("`warnings` (list, see \"Quality checks\")")
    if "R23" in S: rr.append("`quality`, `quality_total` (see \"Quality report\")")
    codes = ["BAD_VALUE", "BAD_ROW", "MISSING_COLUMN"]
    for r, cs in (("R06", ["EXTRA_COLUMN"]), ("R07", ["NOT_ALLOWED"]), ("R08", ["DUPLICATE_KEY", "NULL_KEY"]),
                  ("R16", ["NO_RATE"]), ("R21", ["CHECK_NOT_NULL", "CHECK_RANGE", "CHECK_REGEX", "CHECK_UNIQUE"])):
        if r in S: codes += cs
    null_lit = C["null_literal"]
    readers = ["read_csv"] + [op for r, op in (("R02", "read_jsonl"), ("R03", "read_fixed")) if r in S]
    fmt_codes = "`DD`, `MM`, `YYYY`, `HH` (24 h), `MM` after `HH:` means minutes, `SS`"
    return dict(
        engine_name=C["engine_name"], pkg=C["pkg"], wrapper_desc=C["wrapper_desc"],
        state_param=", state=None" if "R28" in S else "",
        api_extra="\n".join(api) + ("\n" if api else ""),
        runresult_extra=(", " + ", ".join(rr)) if rr else "",
        order_note="" if "R32" not in S else " — see \"Dependency order\", which lifts the 'earlier' restriction",
        order_note2="" if "R32" not in S else " (or dependency order, see \"Dependency order\")",
        r05_tz=(" interpreted in the time zone given in the global rules" if "G2" in S else " interpreted as UTC"),
        types_extra=", and `date` (see \"Type formats\")" if "R05" in S else "",
        schema_extra=" (see \"Schema evolution\")" if "R06" in S else "",
        naive_ts_note=(" A timestamp without offset is interpreted in the time zone given in the global rules." if "G2" in S
                       else " A timestamp without offset is rejected with `BAD_VALUE`."),
        null_literal_note=(f"; the unquoted literal `{null_lit}` is also null (a quoted `\"{null_lit}\"` is the text {null_lit})" if null_lit else ""),
        extra_cols_note=" (see \"Schema evolution\")" if "R06" in S else "",
        cond_extra="",
        g1_literal=(f" or the unquoted literal `{null_lit}`" if null_lit else ""),
        g1_group="; as a group key, null forms its own group" if "R10" in S else "",
        g1_agg="; aggregates ignore nulls" if "R10" in S else "",
        zone=C["zone"], reject_codes=", ".join(f"`{c}`" for c in codes),
        g5_extra=" (for a join, right-side rows are not part of `rows_in`)" if "R11" in S else "",
        delims=", ".join("`\\t`" if d == "\t" else f"`{d}`" for d in C["delims"]),
        decimal_sep=C["decimal_sep"], date_format_name=C["date_format"], ts_format_name=C["ts_format"],
        format_codes=fmt_codes, extra_default=C["extra_default"], dup_policy=f"default policy `{C['dup_policy']}`",
        div_scale=C["div_scale"], avg_scale=C["avg_scale"], bucket_size=C["bucket_size"],
        target_currency=C["target_currency"], target_lower=C["target_currency"].lower(),
        reject_ratio=C["reject_ratio"], top_n=C["top_n"], grace=C["grace"],
    )


def render_spec(S: set[str], G: list[str], C: dict) -> str:
    sections = parse_sections((HERE / "spec_templates.md").read_text())
    values = render_values(set(S) | set(G), C)
    example_map = build_examples(set(S), C)
    sel = set(S) | set(G)
    core = render_section(sections["CORE"], sel, values)
    core += _examples_block(example_map.get("CORE", []))
    parts = [core]
    parts.append("\n## Global rules\n\nThese rules apply to every part of the system, including all requirements below.\n")
    for i, g in enumerate(G, 1):
        parts.append(f"{i}. " + render_section(sections[g], sel, values))
    parts.append("\n## Requirements\n")
    for i, r in enumerate(sorted(S), 1):
        body = render_section(sections[r], sel, values)
        body += _examples_block(example_map.get(r, []))
        parts.append(body.replace("### ", f"### Requirement {i}: ", 1) + "\n")
    return "\n".join(parts).rstrip() + "\n"
