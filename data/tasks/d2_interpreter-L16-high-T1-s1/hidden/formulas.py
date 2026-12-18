"""Pure formulas of domain D2 (mini-language interpreter), written from the spec text.

Every method implements one sentence of ``spec_templates.md``.  The class is parameterised by the task
constants ``C`` and the selected requirement ids ``S`` so that the same code serves the hidden oracle and,
where they are ever added, worked examples.  No imports from the acceptance tests and no module-level
mutable state.

Values are passed around as Python values, mirroring the spec's "Python value" rows: ``Int`` is ``int``,
``Bool`` is ``bool``, ``Str`` is ``str``, ``Dec`` is ``decimal.Decimal``, ``List`` is ``list``, ``Rec`` is
``dict`` (field order = insertion order), ``Nil`` is ``None``.
"""
from __future__ import annotations

import datetime
import re
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal

MIN_INT = -(2 ** 63)
MAX_INT = 2 ** 63 - 1

# Same canonical keyword table as ``domain.KW_CHOICES`` (sorted order of the keys).  ``domain.py`` is not
# copied next to the hidden tests by ``build_task.py``, so the mapping has to live here as well;
# ``tests_tools/test_d2_hidden.py`` checks that both implementations agree.
CANON_KEYWORDS = (
    "let", "var", "fn", "if", "else", "while", "for", "in", "break", "continue", "match", "return",
    "raise", "try", "catch", "import", "pub", "assert",
)

_KW_RE = re.compile(r"\b(" + "|".join(CANON_KEYWORDS) + r")\b")


def kw(C: dict, src: str) -> str:
    """Map canonical keywords in a program snippet to the task's keywords.

    A verbatim copy of ``domain.kw``: ``build_task.py`` does not copy ``domain.py`` into the hidden
    directory of a built task, so the tests need their own copy.  Text of string literals is kept, but
    code inside ``${...}`` interpolations is mapped too (R04 interpolation is code).
    """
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


class Rules:
    """Formulas of one task configuration: constants ``C`` and selected requirements ``S``."""

    def __init__(self, C: dict, S):
        self.C = C
        self.S = set(S)

    # ------------------------------------------------------------------ keywords and positions

    @property
    def mut(self) -> str:
        """Canonical keyword of a mutable declaration: ``var`` when R17 is selected, ``let`` otherwise."""
        return "var" if "R17" in self.S else "let"

    def mapped(self, src: str) -> str:
        return kw(self.C, src)

    def pos(self, src: str, needle: str, nth: int = 0) -> tuple[int, int]:
        """1-based ``(line, col)`` of the ``nth`` occurrence of ``needle`` in the mapped source.

        A needle that starts/ends with an identifier character is matched on word boundaries, so that a
        one-letter needle is not found inside a sampled keyword (``a`` in ``val``).
        """
        text = kw(self.C, src)
        target = kw(self.C, needle)
        pattern = re.escape(target)
        if target and (target[0].isalnum() or target[0] == "_"):
            pattern = r"\b" + pattern
        if target and (target[-1].isalnum() or target[-1] == "_"):
            pattern += r"\b"
        matches = list(re.finditer(pattern, text))
        if len(matches) <= nth:
            raise AssertionError(f"{needle!r} not found {nth + 1} times in\n{text}")
        idx = matches[nth].start()
        line = text.count("\n", 0, idx) + 1
        col = idx - (text.rfind("\n", 0, idx) + 1) + 1
        return line, col

    # ------------------------------------------------------------------ integers

    @property
    def div_floor(self) -> bool:
        return self.C["div_rule"] == "floor"

    def div(self, a: int, b: int) -> int:
        """``a / b``: rounding toward negative infinity or toward zero, by ``C["div_rule"]``."""
        if self.div_floor:
            return a // b
        q = abs(a) // abs(b)
        return -q if (a < 0) != (b < 0) else q

    def rem(self, a: int, b: int) -> int:
        """``a % b``: the remainder that goes with :meth:`div` (sign of the divisor or of the dividend)."""
        return a - self.div(a, b) * b

    def in_range(self, v: int) -> bool:
        return MIN_INT <= v <= MAX_INT

    def overflows(self, v: int) -> bool:
        return not self.in_range(v)

    # ------------------------------------------------------------------ printed forms

    def escape(self, s: str) -> str:
        """Escapes used inside lists and records: ``\\n \\t \\" \\\\``."""
        return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")

    def show(self, v) -> str:
        """Top-level printed form of a language value."""
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, int):
            return str(v)
        if isinstance(v, Decimal):
            return format(v, "f")
        if isinstance(v, str):
            return v
        if v is None:
            return "nil"
        if isinstance(v, list):
            return "[" + ", ".join(self.show_nested(e) for e in v) + "]"
        if isinstance(v, dict):
            return "{" + ", ".join(f"{k}: {self.show_nested(x)}" for k, x in v.items()) + "}"
        raise TypeError(f"not a language value: {v!r}")

    def show_nested(self, v) -> str:
        """Printed form inside a list or a record: strings are quoted with their escapes."""
        if isinstance(v, str):
            return '"' + self.escape(v) + '"'
        return self.show(v)

    def line(self, *values) -> str:
        """The single line ``print`` appends for these arguments (``""`` for ``print()``)."""
        return " ".join(self.show(v) for v in values)

    # ------------------------------------------------------------------ decimals

    def dec(self, text: str) -> Decimal:
        return Decimal(text)

    def scale(self, d: Decimal) -> int:
        e = d.as_tuple().exponent
        return -e if e < 0 else 0

    def dec_add(self, a: Decimal, b: Decimal) -> Decimal:
        """``+``/``-``: scale is the maximum of the scales."""
        return a + b

    def dec_sub(self, a: Decimal, b: Decimal) -> Decimal:
        return a - b

    def dec_mul(self, a: Decimal, b: Decimal) -> Decimal:
        """``*``: scale is the sum of the scales."""
        return a * b

    def int_to_dec(self, i: int) -> Decimal:
        """The ``Int`` converted to a ``Dec`` with scale 0 (``C["mix_rule"] == "promote"``)."""
        return Decimal(i)

    @property
    def mix_promotes(self) -> bool:
        return self.C["mix_rule"] == "promote"

    # ------------------------------------------------------------------ strings

    def len_of(self, s: str) -> int:
        """``len`` counts code points; Python ``len`` on ``str`` counts exactly that."""
        return len(s)

    def char_at(self, s: str, i: int) -> str:
        return s[i]

    def str_index_ok(self, s: str, i: int) -> bool:
        return 0 <= i < len(s)

    def concat(self, a: str, b: str) -> str:
        return a + b

    # ------------------------------------------------------------------ lists

    @property
    def neg_index(self) -> bool:
        return bool(self.C["neg_index"])

    def index_ok(self, n: int, i: int) -> bool:
        return (-n <= i < n) if self.neg_index else (0 <= i < n)

    def elem(self, xs: list, i: int) -> object:
        return xs[i]

    def slice(self, xs: list, a: int | None, b: int | None) -> list:
        """``xs[a:b]``: half-open clamped to the list; either bound may be omitted."""
        n = len(xs)
        lo = 0 if a is None else max(0, min(a, n))
        hi = n if b is None else max(0, min(b, n))
        return list(xs[lo:hi]) if hi >= lo else []

    def push(self, xs: list, v) -> list:
        return list(xs) + [v]

    def cat(self, a: list, b: list) -> list:
        return list(a) + list(b)

    def eq(self, a, b) -> bool:
        """``==`` of two values that the spec says have the same type."""
        if isinstance(a, dict) and isinstance(b, dict):
            return set(a) == set(b) and all(self.eq(a[k], b[k]) for k in a)
        if isinstance(a, list) and isinstance(b, list):
            return len(a) == len(b) and all(self.eq(x, y) for x, y in zip(a, b))
        return a == b

    # ------------------------------------------------------------------ records

    def rec(self, *pairs) -> dict:
        return dict(pairs)

    def with_field(self, r: dict, key: str, value) -> dict:
        out = dict(r)
        out[key] = value
        return out

    # ------------------------------------------------------------------ sampled rules

    @property
    def match_severity(self) -> str:
        """Severity of ``NON_EXHAUSTIVE`` for a non-exhaustive ``match`` (R12)."""
        return self.C["match_severity"]

    @property
    def shadowing_error(self) -> bool:
        """Whether a declaration that shadows an enclosing name is a static ``SHADOWED`` (R14)."""
        return self.C["shadowing"] == "error"

    @property
    def round_half_even(self) -> bool:
        return self.C["round_rule"] == "half-even"

    @property
    def thousands_sep(self) -> str:
        return self.C["thousands_sep"]

    def rounded(self, d: Decimal, places: int) -> Decimal:
        """``d`` rounded to ``places`` decimals by ``C["round_rule"]`` (halves to even or away from zero)."""
        mode = ROUND_HALF_EVEN if self.round_half_even else ROUND_HALF_UP
        return d.quantize(Decimal(1).scaleb(-places), rounding=mode)

    def fmt(self, x, places: int) -> str:
        """``fmt(x, places)``: exactly ``places`` decimals, thousands grouped with ``C["thousands_sep"]`` (R21)."""
        d = Decimal(x) if isinstance(x, int) else x
        d = self.rounded(d, places)
        text = format(abs(d), f".{places}f")
        whole, _, frac = text.partition(".")
        groups = []
        while len(whole) > 3:
            groups.insert(0, whole[-3:])
            whole = whole[:-3]
        groups.insert(0, whole)
        out = self.thousands_sep.join(groups)
        if places:
            out += "." + frac
        return ("-" if d < 0 else "") + out

    # ------------------------------------------------------------------ dates (R20)

    def add_days(self, d: datetime.date, n: int) -> datetime.date:
        return d + datetime.timedelta(days=n)

    def diff_days(self, a: datetime.date, b: datetime.date) -> int:
        return (a - b).days

    def weekday(self, d: datetime.date) -> int:
        """ISO weekday: 1 = Monday ... 7 = Sunday."""
        return d.isoweekday()

    # ------------------------------------------------------------------ limits and error codes

    @property
    def step_limit(self) -> int:
        return self.C["step_limit"]

    @property
    def depth_limit(self) -> int:
        return self.C["depth_limit"]

    @property
    def size_limit(self) -> int:
        return self.C["size_limit"]

    @property
    def nested_comments(self) -> bool:
        return bool(self.C["nested_comments"])

    def codes(self) -> set[str]:
        """The closed list of diagnostic codes the rendered spec announces for this configuration."""
        codes = ["SYNTAX", "UNDEFINED", "REDECLARED", "TYPE_MISMATCH", "DIV_ZERO", "NO_VALUE"]
        extra = {
            "R01": ["INDEX"], "R06": ["INDEX"], "R07": ["FIELD"], "R08": ["NIL_ACCESS"],
            "R12": ["NO_MATCH", "NON_EXHAUSTIVE"], "R13": ["ARITY"], "R17": ["IMMUTABLE"],
            "R18": ["ARG"], "R19": ["ARG"], "R23": ["IMPORT", "IMPORT_CYCLE"],
            "R27": ["UNUSED_VAR", "UNREACHABLE"], "R30": ["HOST_ERROR", "ARITY"],
            "R31": ["INPUT", "IMMUTABLE"], "R32": ["ASSERT"],
            "R14": ["SHADOWED"] if self.C["shadowing"] == "error" else [],
            "R16": [],
        }
        for r, cs in extra.items():
            if r in self.S:
                for c in cs:
                    if c not in codes:
                        codes.append(c)
        codes += ["OVERFLOW", "STEP_LIMIT", "DEPTH_LIMIT"]
        if self.S & {"R01", "R06"}:
            codes.append("SIZE_LIMIT")
        return set(codes)

    def static_codes(self) -> set[str]:
        """Codes the spec allows to be reported by ``check`` (statically) for this configuration."""
        out = {"SYNTAX", "UNDEFINED", "REDECLARED"}
        if "R09" in self.S:
            out.add("TYPE_MISMATCH")
        if "R17" in self.S:
            out.add("IMMUTABLE")
        if "R23" in self.S:
            out |= {"IMPORT", "IMPORT_CYCLE"}
        if "R12" in self.S:
            out.add("NON_EXHAUSTIVE")
        if "R27" in self.S:
            out |= {"UNUSED_VAR", "UNREACHABLE"}
        if "R29" in self.S:
            out |= {"DIV_ZERO", "OVERFLOW"}
        if "R10" in self.S:
            out.add("TYPE_MISMATCH")
        if "R14" in self.S and self.C["shadowing"] == "error":
            out.add("SHADOWED")
        return out
