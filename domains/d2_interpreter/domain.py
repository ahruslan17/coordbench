"""Domain D2: interpreter of a small scripting language. Requirement metadata, coupling graph, constant sampler,
spec rendering. Program snippets in tests/examples use canonical keywords and are mapped with `kw(C, src)`."""
from __future__ import annotations

import importlib.util
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coordbench_core import Domain, parse_sections, render_section  # noqa: E402

HERE = Path(__file__).resolve().parent

_spec = importlib.util.spec_from_file_location("d2_domain_examples", HERE / "examples.py")
_examples_module = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _examples_module
_spec.loader.exec_module(_examples_module)
build_examples = _examples_module.examples

REQS = {
    "R01": "Strings", "R02": "Decimal numbers", "R03": "Block comments", "R04": "String interpolation",
    "R05": "Logical operators", "R06": "Lists", "R07": "Records", "R08": "Nil and optional access",
    "R09": "Static types", "R10": "Generic collection types", "R11": "Loops", "R12": "Pattern matching",
    "R13": "Functions", "R14": "Closures", "R15": "Lambdas and higher-order functions", "R16": "Exceptions",
    "R17": "Immutability", "R18": "String functions", "R19": "Math functions", "R20": "Dates",
    "R21": "Number formatting", "R22": "Sorting", "R23": "Imports", "R24": "Visibility", "R25": "Formatter",
    "R26": "Error recovery", "R27": "Warnings", "R28": "Tracing", "R29": "Constant folding checks",
    "R30": "Host functions", "R31": "Inputs", "R32": "Assertions",
}

REQUIRES = {
    "R04": [["R01"]], "R07": [["R01"]], "R10": [["R09"], ["R06", "R07"]], "R14": [["R13", "R15"]],
    "R15": [["R06"]], "R16": [["R01"]], "R18": [["R01"]], "R21": [["R01"]], "R22": [["R06"]],
    "R23": [["R01"]], "R24": [["R23"]], "R28": [["R13", "R15"]], "R32": [["R01"]], "R19": [["R02"]],
}

_EDGE_LIST = [
    ("R01", "R04"), ("R04", "R25"), ("R03", "R25"), ("R01", "R25"), ("R01", "R06"), ("R01", "R07"), ("R01", "R18"),
    ("R09", "R06"), ("R09", "R07"), ("R09", "R08"), ("R09", "R10"), ("R09", "R13"), ("R09", "R15"), ("R09", "R30"),
    ("R09", "R31"), ("R09", "R29"), ("R09", "R02"), ("R09", "R20"), ("R09", "R12"),
    ("R12", "R06"), ("R12", "R07"), ("R12", "R08"),
    ("R14", "R11"), ("R14", "R17"), ("R13", "R14"), ("R15", "R14"),
    ("R16", "R23"), ("R16", "R28"), ("R16", "R13"), ("R16", "R11"),
    ("R02", "R19"), ("R02", "R21"), ("R19", "R21"), ("R22", "R15"), ("R22", "R20"), ("R06", "R15"), ("R06", "R11"),
    ("R23", "R24"), ("R23", "R27"), ("R24", "R27"), ("R26", "R27"), ("R11", "R27"), ("R13", "R27"),
    ("R05", "R08"), ("R13", "R28"), ("R15", "R28"), ("R17", "R31"), ("R17", "R11"), ("R26", "R25"),
    ("R32", "R27"), ("R29", "R27"), ("R30", "R31"),
]

DOMAIN = Domain(reqs=REQS, requires=REQUIRES, edges={frozenset(e) for e in _EDGE_LIST})
INVARIANTS = ["G1", "G2", "G3", "G4", "G5"]

WRAPPERS = [
    dict(lang_name="Tally", purpose="writing pricing and discount rules"),
    dict(lang_name="Cellar", purpose="spreadsheet-style formulas over tables of values"),
    dict(lang_name="Knob", purpose="configuration scripts of a deployment tool"),
    dict(lang_name="Quill", purpose="small data-checking scripts in a reporting system"),
]

KW_CHOICES = {
    "let": ["let", "val", "const"], "var": ["var", "mut"], "fn": ["fn", "fun", "func"],
    "if": ["if"], "else": ["else"], "while": ["while"], "for": ["for"], "in": ["in"],
    "break": ["break"], "continue": ["continue"], "match": ["match", "case", "switch"],
    "return": ["return", "ret"], "raise": ["raise", "throw"], "try": ["try", "attempt"],
    "catch": ["catch", "rescue"], "import": ["import", "use"], "pub": ["pub", "export"],
    "assert": ["assert", "ensure"],
}
CANON = list(KW_CHOICES)


def sample_constants(rng: random.Random) -> dict:
    w = rng.choice(WRAPPERS)
    kw = {k: rng.choice(v) for k, v in KW_CHOICES.items()}
    return dict(
        lang_name=w["lang_name"], wrapper_purpose=w["purpose"], pkg=w["lang_name"].lower(), kw=kw,
        div_rule=rng.choice(["floor", "trunc"]),
        step_limit=rng.choice([10000, 50000, 100000]), depth_limit=rng.choice([100, 200, 500]),
        size_limit=rng.choice([10000, 100000]),
        mix_rule=rng.choice(["forbid", "promote"]), nested_comments=rng.choice([True, False]),
        neg_index=rng.choice([True, False]), match_severity=rng.choice(["error", "warning"]),
        shadowing=rng.choice(["allowed", "error"]), round_rule=rng.choice(["half-even", "half-up"]),
        thousands_sep=rng.choice([",", "'", "_"]), max_errors=rng.choice([3, 5, 10]),
        assert_mode=rng.choice(["continue", "stop"]),
    )


_KW_RE = re.compile(r"\b(" + "|".join(CANON) + r")\b")


def kw(C: dict, src: str) -> str:
    """Map canonical keywords in a program snippet to the task's keywords. Text of string literals is kept,
    but code inside `${...}` interpolations is mapped too."""
    sub = lambda t: _KW_RE.sub(lambda k: C["kw"][k.group(1)], t)
    out, i, n = [], 0, len(src)
    code_start = 0
    while i < n:
        if src[i] == '"':
            out.append(sub(src[code_start:i]))
            j = i + 1
            buf = ['"']
            while j < n and src[j] != '"':
                if src[j] == "\\" and j + 1 < n:
                    buf.append(src[j:j + 2]); j += 2; continue
                if src.startswith("${", j):
                    depth, k = 1, j + 2
                    while k < n and depth:
                        if src[k] == "{": depth += 1
                        elif src[k] == "}": depth -= 1
                        k += 1
                    inner = src[j + 2:k - 1] if depth == 0 else src[j + 2:k]
                    buf.append("${" + kw(C, inner) + ("}" if depth == 0 else ""))
                    j = k; continue
                buf.append(src[j]); j += 1
            if j < n: buf.append('"'); j += 1
            out.append("".join(buf))
            i = code_start = j
        else:
            i += 1
    out.append(sub(src[code_start:]))
    return "".join(out)


# ---------------------------------------------------------------- build hooks (see docs/tasks/E6.md)

def PKG(C: dict) -> str:
    """Name of the Python package the agent has to build."""
    return C["pkg"]


def stub(C: dict) -> dict[str, str]:
    """Type G starting repository: the package facade, raising ``NotImplementedError``."""
    return {f'{C["pkg"]}/__init__.py':
            '"""Mini-language interpreter package. See spec.md."""\n\n\n'
            "class Diagnostic:\n"
            "    def __init__(self, *args, **kwargs):\n"
            "        raise NotImplementedError\n\n\n"
            "class RunResult:\n"
            "    def __init__(self, *args, **kwargs):\n"
            "        raise NotImplementedError\n\n\n"
            "class Interpreter:\n"
            "    def __init__(self, files=None):\n"
            "        raise NotImplementedError\n"}


def visible_conftest(C: dict) -> str:
    """``conftest.py`` of the starting repository, next to the generated example tests."""
    pkg = C["pkg"]
    return ('"""Fixtures for the visible example tests."""\n'
            "import pytest\n\n\n"
            "@pytest.fixture\n"
            "def pkg():\n"
            f"    import {pkg}\n"
            f"    return {pkg}\n")


# ---------------------------------------------------------------- rendering

def _examples_block(exs) -> str:
    if not exs:
        return ""
    return "\n\n**Examples.**\n" + "\n".join(f"- {e.text}" for e in exs) + "\n"


def render_values(S: set[str], C: dict) -> dict:
    K = C["kw"]
    kws = [K["let"], K["if"], K["else"], "true", "false"]
    req_kws = {"R05": ["and", "or", "not"], "R08": ["nil"], "R11": [K["while"], K["for"], K["in"], K["break"], K["continue"]],
               "R12": [K["match"]], "R13": [K["fn"], K["return"]], "R16": [K["raise"], K["try"], K["catch"]],
               "R17": [K["var"]], "R23": [K["import"]], "R24": [K["pub"]], "R32": [K["assert"]]}
    for r, ks in req_kws.items():
        if r in S:
            kws += ks
    ops = []
    if "R06" in S or "R01" in S: ops += ["[ ]"]
    if "R07" in S: ops += ["{| |}", ". :"]
    if "R08" in S: ops += ["??", "?."]
    if "R12" in S: ops += ["=>"]
    if "R15" in S: ops += ["|"]
    if "R06" in S: ops += [":"] if "R07" not in S else []
    if "R09" in S: ops += [": (type annotations)"]
    types = []
    for r, t in (("R01", "Str"), ("R02", "Dec"), ("R06", "List"), ("R07", "Rec"), ("R08", "Nil"), ("R20", "Date")):
        if r in S: types.append(f"`{t}`")
    if S & {"R13", "R15"}: types.append("`Fn`")
    pyv = {"R01": "`Str` → `str`", "R02": "`Dec` → `Decimal`", "R06": "`List` → `list`", "R07": "`Rec` → `dict`",
           "R08": "`Nil` → `None`", "R20": "`Date` → `datetime.date`"}
    api = []
    if "R25" in S: api.append("    def format_source(self, source: str) -> str")
    if "R30" in S: api.append("    def register_host(self, name: str, fn, signature: str) -> None")
    if "R28" in S: api.append("    # run(..., trace: bool = False) -> RunResult  (see \"Tracing\")")
    codes = ["SYNTAX", "UNDEFINED", "REDECLARED", "TYPE_MISMATCH", "DIV_ZERO", "NO_VALUE"]
    extra_codes = {"R01": ["INDEX"], "R06": ["INDEX"], "R07": ["FIELD"], "R08": ["NIL_ACCESS"], "R12": ["NO_MATCH", "NON_EXHAUSTIVE"],
                   "R13": ["ARITY"], "R17": ["IMMUTABLE"], "R18": ["ARG"], "R19": ["ARG"], "R23": ["IMPORT", "IMPORT_CYCLE"],
                   "R27": ["UNUSED_VAR", "UNREACHABLE"], "R30": ["HOST_ERROR", "ARITY"], "R31": ["INPUT", "IMMUTABLE"],
                   "R32": ["ASSERT"], "R14": ["SHADOWED"] if C["shadowing"] == "error" else [], "R16": ["user codes raised by programs"]}
    for r, cs in extra_codes.items():
        if r in S:
            for c in cs:
                if c not in codes: codes.append(c)
    codes += ["OVERFLOW", "STEP_LIMIT", "DEPTH_LIMIT"]
    if S & {"R01", "R06"}: codes.append("SIZE_LIMIT")
    static = []
    if "R09" in S: static.append("- `TYPE_MISMATCH` (static), see \"Static types\";")
    if "R17" in S: static.append("- `IMMUTABLE`, see \"Immutability\";")
    if "R23" in S: static.append("- `IMPORT`, `IMPORT_CYCLE`, see \"Imports\";")
    if "R12" in S: static.append("- `NON_EXHAUSTIVE`, see \"Pattern matching\";")
    if "R27" in S: static.append("- warnings, see \"Warnings\";")
    if "R29" in S: static.append("- `DIV_ZERO`, `OVERFLOW` in constant expressions, see \"Constant folding checks\";")
    if "R11" in S: static.append(f"- `SYNTAX` for `{K['break']}`/`{K['continue']}` outside a loop;")
    if "R13" in S: static.append(f"- `SYNTAX` for `{K['return']}` outside a function;")
    div = ("rounding toward negative infinity (`-7 / 2 == -4`, `-7 % 2 == 1`; the remainder has the sign of the divisor)"
           if C["div_rule"] == "floor" else
           "truncating toward zero (`-7 / 2 == -3`, `-7 % 2 == -1`; the remainder has the sign of the dividend)")
    mix = ("Mixing `Int` and `Dec` in an operation is a runtime `TYPE_MISMATCH`." if C["mix_rule"] == "forbid" else
           "In an operation with an `Int` and a `Dec`, the `Int` is converted to a `Dec` with scale 0 first.")
    rnd = "round-half-even" if C["round_rule"] == "half-even" else "round-half-up (away from zero on ties)"
    print_extra = []
    if "R01" in S: print_extra.append("`Str` see \"Strings\"")
    if "R02" in S: print_extra.append("`Dec` see \"Decimal numbers\"")
    if "R06" in S: print_extra.append("`List` see \"Lists\"")
    if "R07" in S: print_extra.append("`Rec` see \"Records\"")
    if "R08" in S: print_extra.append("`nil`")
    if S & {"R13", "R15"}: print_extra.append("functions see \"Functions\"/\"Lambdas\"")
    g5_extra = f", strings and lists of at most {C['size_limit']} elements/code points" if S & {"R01", "R06"} else ""
    g5_codes = (", `DEPTH_LIMIT`" + (", `SIZE_LIMIT`" if g5_extra else "")) if True else ""
    match_pat = []
    if "R06" in S: match_pat.append("list patterns `[p1, p2]` and `[p1, ...rest]`")
    if "R07" in S: match_pat.append("record patterns `{| a: p, b |}` (a bare field name binds the field)")
    if "R08" in S: match_pat.append("`nil`")
    return dict(
        lang_name=C["lang_name"], wrapper_purpose=C["wrapper_purpose"], pkg=C["pkg"],
        api_extra=("Additional methods (see the requirements):\n\n```python\n" + "\n".join(api) + "\n```") if api else "",
        runresult_extra=", `trace` (list of str, see \"Tracing\")" if "R28" in S else "",
        keyword_list=", ".join(f"`{k}`" for k in dict.fromkeys(kws)),
        operators_extra=(" and, with the requirements below, " + " ".join(f"`{o}`" for o in ops)) if ops else "",
        kw_let=K["let"], kw_if=K["if"], kw_else=K["else"], kw_while=K["while"], kw_for=K["for"], kw_in=K["in"],
        kw_break=K["break"], kw_continue=K["continue"], kw_match=K["match"], kw_fn=K["fn"], kw_return=K["return"],
        kw_raise=K["raise"], kw_try=K["try"], kw_catch=K["catch"], kw_var=K["var"], kw_import=K["import"],
        kw_pub=K["pub"], kw_assert=K["assert"],
        grammar_extra="\nThe requirements below extend this grammar; each describes its syntax." if S else "",
        types_extra=(", and with the requirements below " + ", ".join(types)) if types else "",
        print_extra=("; " + "; ".join(print_extra)) if print_extra else "",
        pyvalue_extra=("; " + "; ".join(pyv[r] for r in sorted(pyv) if r in S)) if S & set(pyv) else "",
        assign_extra=" (assigning to an undeclared name is a static `UNDEFINED`)",
        shadow_note=" (see \"Closures\")" if "R14" in S else "",
        div_rule_text=div,
        compare_extra=" and other ordered types defined below" if S & {"R01", "R02", "R20"} else "",
        truthiness_note=" — there is no truthiness: `nil`, `0` or `\"\"` are not conditions" if S & {"R01", "R08"} else "",
        arith_extra=" (or as extended below)" if S & {"R01", "R02", "R06"} else "",
        syntax_recovery_note=" — see \"Error recovery\"" if "R26" in S else "",
        static_extra="\n".join(static),
        error_codes=", ".join(f"`{c}`" if " " not in c else c for c in codes),
        g1_extra=", `format_source`" if "R25" in S else "",
        g2_extra=", `trace`" if "R28" in S else "",
        g3_extra=", `pow`, `abs`" if "R19" in S else "",
        g4_extra=", host calls" if "R30" in S else "",
        step_limit=C["step_limit"], depth_limit=C["depth_limit"], g5_extra=g5_extra, g5_codes=g5_codes,
        mix_rule_text=mix,
        nested_comments_text=("Block comments nest: `/* a /* b */ c */` is one comment." if C["nested_comments"] else
                              "Block comments do not nest: the first `*/` ends the comment."),
        type_names_extra=", " + ", ".join(t for t in types) if types else "",
        for_extra=(" or a string's characters" if "R01" in S else ""),
        match_patterns_extra=(", " + ", ".join(match_pat)) if match_pat else "",
        match_severity=C["match_severity"],
        shadowing_text=("A declaration that shadows a name of an enclosing scope (including function parameters) is allowed."
                        if C["shadowing"] == "allowed" else
                        "A declaration that shadows a name declared in an enclosing scope (including function parameters and top-level names) is a static `SHADOWED` error at the new name."),
        round_rule_text=rnd, thousands_sep=C["thousands_sep"], max_errors=C["max_errors"],
        inputs_types_extra=", ".join([""] + [t for r, t in (("R01", "`str`"), ("R02", "`Decimal`"), ("R06", "`list` of allowed values"), ("R07", "`dict` with `str` keys and allowed values"), ("R20", "`datetime.date`")) if r in S]),
        neg_index_text=(" (negative indices count from the end: `xs[-1]` is the last element)" if C["neg_index"] else
                        " (negative indices are out of range)"),
        assert_mode_text=("execution continues with the next statement." if C["assert_mode"] == "continue" else
                          "execution stops (like a runtime error with code `ASSERT`)."),
    )


def render_spec(S: set[str], G: list[str], C: dict) -> str:
    sections = parse_sections((HERE / "spec_templates.md").read_text())
    values = render_values(S, C)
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
