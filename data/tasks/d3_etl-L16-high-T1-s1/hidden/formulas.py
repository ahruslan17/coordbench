"""Pure formulas of domain D3 (declarative ETL pipeline engine), written from the spec text.

Every method implements one sentence of ``spec_templates.md``.  The class is parameterised by the task
constants ``C`` and the selected requirement/invariant ids ``S`` so that the same code serves the hidden
oracle and, where they are ever added, worked examples.  No imports from the acceptance tests and no
module-level mutable state.

Values are passed around as the Python values the spec describes: ``int`` for ``int``,
``decimal.Decimal`` (with its written scale) for ``decimal``, ``str`` for ``str``,
``datetime.datetime`` (timezone-aware, in UTC) for ``timestamp``, ``datetime.date`` for ``date`` and
``None`` for null.  CSV files are plain ``str`` (or ``bytes`` for R01).
"""
from __future__ import annotations

import datetime as _dt
import re
import unicodedata
from decimal import ROUND_HALF_EVEN, Decimal
from zoneinfo import ZoneInfo

UTC = _dt.timezone.utc

INT_RE = re.compile(r"-?\d+\Z")
TS_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(Z|[+-]\d{2}:\d{2})\Z")
TS_NAIVE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})\Z")


class BadValue(ValueError):
    """The text does not parse as the column type (``BAD_VALUE``)."""


class NotAllowed(ValueError):
    """The value is not in the ``allowed`` list (``NOT_ALLOWED``)."""


def strftime_code(fmt: str) -> str:
    """Map the spec's format names (``DD``, ``MM``, ``YYYY``, ``HH``, ``SS``) to ``strftime`` codes.

    ``MM`` after ``HH:`` means minutes, elsewhere months (R05).
    """
    out = []
    i = 0
    while i < len(fmt):
        if fmt.startswith("YYYY", i):
            out.append("%Y"); i += 4
        elif fmt.startswith("DD", i):
            out.append("%d"); i += 2
        elif fmt.startswith("SS", i):
            out.append("%S"); i += 2
        elif fmt.startswith("HH", i):
            out.append("%H"); i += 2
        elif fmt.startswith("MM", i):
            prev = "".join(out)
            out.append("%M" if prev.endswith("%H:") else "%m")
            i += 2
        else:
            out.append(fmt[i]); i += 1
    return "".join(out)


class Rules:
    """Formulas of one task configuration: constants ``C`` and selected ids ``S`` (requirements and invariants)."""

    def __init__(self, C: dict, S):
        self.C = C
        self.S = set(S)

    # ------------------------------------------------------------------ selection helpers

    def has(self, *ids: str) -> bool:
        """True when every id is selected."""
        return all(i in self.S for i in ids)

    @property
    def g2(self) -> bool:
        """G2 selected: timestamps without offset are interpreted in ``C["zone"]``."""
        return "G2" in self.S

    @property
    def null_literal(self):
        """The configured null literal (``None`` or e.g. ``"NULL"``)."""
        return self.C["null_literal"]

    @property
    def dup_policy(self) -> str:
        """The reader duplicate policy of R08 (its sampled default)."""
        return self.C["dup_policy"]

    @property
    def default_on_extra(self) -> str:
        """R06 ``on_extra`` default, or ``"ignore"`` when R06 is not selected."""
        return self.C["extra_default"] if self.has("R06") else "ignore"

    # ------------------------------------------------------------------ nulls

    def is_null(self, text: str) -> bool:
        """An empty field, or the unquoted null literal, is null for every type."""
        return text == "" or (self.null_literal is not None and text == self.null_literal)

    def null_text(self) -> str:
        """The field text that means null in inputs (the literal when configured, else empty)."""
        return self.null_literal if self.null_literal is not None else ""

    # ------------------------------------------------------------------ CSV writing

    def quote_field(self, text: str, delim: str = ",") -> str:
        """RFC 4180 minimal quoting: quote when the field contains the separator, a quote or a newline."""
        if any(ch in text for ch in (delim, '"', "\n", "\r")):
            return '"' + text.replace('"', '""') + '"'
        return text

    def csv_line(self, fields, delim: str = ",", quoting: str = "minimal") -> str:
        texts = [str(f) for f in fields]
        if quoting == "all":
            return delim.join('"' + t.replace('"', '""') + '"' for t in texts)
        return delim.join(self.quote_field(t, delim) for t in texts)

    def field_text(self, v, null: str = "", decimal_sep: str | None = None,
                   date_format: str | None = None) -> str:
        """Printed form of one value in a CSV file (core writing rules, R24 options honoured)."""
        if v is None:
            return null
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, int):
            return str(v)
        if isinstance(v, Decimal):
            text = format(v, "f")
            return text if decimal_sep in (None, ".") else text.replace(".", decimal_sep)
        if isinstance(v, _dt.datetime):
            return self.fmt_ts(v)
        if isinstance(v, _dt.date):
            return v.strftime(strftime_code(date_format)) if date_format else v.isoformat()
        return str(v)

    def csv(self, rows, header=None, delim: str = ",", quoting: str = "minimal",
            null: str = "", decimal_sep: str | None = None, date_format: str | None = None) -> str:
        """A CSV file: optional header plus one line per row, ``\\n`` after every line."""
        lines = []
        if header is not None:
            lines.append(self.csv_line(header, delim, quoting))
        for row in rows:
            lines.append(self.csv_line([self.field_text(v, null, decimal_sep, date_format)
                                        for v in row], delim, quoting))
        return "".join(line + "\n" for line in lines)

    # ------------------------------------------------------------------ parsing

    def parse_int(self, text: str) -> int:
        if not INT_RE.match(text):
            raise BadValue(text)
        return int(text)

    def parse_decimal(self, text: str, sep: str = ".") -> Decimal:
        pattern = r"-?\d+" + re.escape(sep) + r"\d+\Z"
        if not re.match(pattern, text):
            raise BadValue(text)
        return Decimal(text if sep == "." else text.replace(sep, "."))

    def parse_str(self, text: str) -> str:
        return text

    def parse_date(self, text: str, fmt: str | None = None) -> _dt.date:
        if fmt is None:
            raise BadValue(text)
        try:
            return _dt.datetime.strptime(text, strftime_code(fmt)).date()
        except ValueError as exc:
            raise BadValue(text) from exc

    def parse_ts(self, text: str) -> _dt.datetime:
        """ISO timestamp or naive local time; always returned in UTC (G2 decides the naive case)."""
        m = TS_RE.match(text)
        if m:
            y, mo, d, h, mi, s = (int(x) for x in m.groups()[:6])
            off = m.group(7)
            try:
                if off == "Z":
                    return _dt.datetime(y, mo, d, h, mi, s, tzinfo=UTC)
                sign = 1 if off[0] == "+" else -1
                hh, mm = int(off[1:3]), int(off[4:6])
                if hh >= 24 or mm >= 60:
                    raise BadValue(text)
                delta = _dt.timedelta(hours=hh, minutes=mm)
                tz = _dt.timezone(sign * delta)
                return _dt.datetime(y, mo, d, h, mi, s, tzinfo=tz).astimezone(UTC)
            except ValueError as exc:
                raise BadValue(text) from exc
        m = TS_NAIVE_RE.match(text)
        if m:
            if not self.g2:
                raise BadValue(text)
            try:
                local = _dt.datetime(*(int(x) for x in m.groups()))
            except ValueError as exc:
                raise BadValue(text) from exc
            return self.local_to_utc(local)
        raise BadValue(text)

    def parse_ts_fmt(self, text: str, fmt: str) -> _dt.datetime:
        """R05 ``timestamp`` with an explicit format; the format has no offset code.

        The spec resolves the zone: in UTC without G2, in ``C["zone"]`` with G2.  (A formatted timestamp
        is never rejected for the mere absence of an offset, unlike a plain ``timestamp`` without G2.)
        """
        try:
            local = _dt.datetime.strptime(text, strftime_code(fmt))
        except ValueError as exc:
            raise BadValue(text) from exc
        if not self.g2:
            return local.replace(tzinfo=UTC)
        return self.local_to_utc(local)

    def local_to_utc(self, local: _dt.datetime) -> _dt.datetime:
        """Interpret a naive local time in ``C["zone"]``: ambiguous -> first occurrence, gap -> BAD_VALUE."""
        zone = ZoneInfo(self.C["zone"])
        aware = local.replace(tzinfo=zone, fold=0)
        utc = aware.astimezone(UTC)
        back = utc.astimezone(zone).replace(tzinfo=None)
        if back != local:
            raise BadValue(local.isoformat(sep="T"))
        return utc

    def parse_cell(self, spec, text: str):
        """Parse one CSV/JSONL cell of the column ``spec`` (``"int"`` or a dict)."""
        if self.is_null(text):
            return None
        d = spec if isinstance(spec, dict) else {"type": spec}
        t = d["type"]
        if t == "int":
            v = self.parse_int(text)
        elif t == "decimal":
            v = self.parse_decimal(text, d.get("decimal_sep", "."))
        elif t == "str":
            v = self.parse_str(text)
        elif t == "timestamp":
            v = self.parse_ts(text) if "format" not in d else self.parse_ts_fmt(text, d["format"])
        elif t == "date":
            v = self.parse_date(text, d.get("format"))
        else:
            raise BadValue(text)
        if "allowed" in d:
            allowed = d["allowed"]
            if d.get("ignore_case"):
                match = [a for a in allowed if a.lower() == v.lower()]
                if not match:
                    raise NotAllowed(text)
                v = match[0]
            elif v not in allowed:
                raise NotAllowed(text)
        return v

    # ------------------------------------------------------------------ printed forms

    def fmt_ts(self, dt: _dt.datetime) -> str:
        """Every timestamp is written as ``YYYY-MM-DDTHH:MM:SSZ`` in UTC."""
        return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    def utc(self, y: int, mo: int, d: int, h: int = 0, mi: int = 0, s: int = 0) -> _dt.datetime:
        return _dt.datetime(y, mo, d, h, mi, s, tzinfo=UTC)

    def date_text(self, d: _dt.date) -> str:
        """R05 ``date`` input text in the task's ``C["date_format"]``."""
        return d.strftime(strftime_code(self.C["date_format"]))

    def ts_fmt_text(self, dt: _dt.datetime) -> str:
        """R05 ``timestamp`` input text in the task's ``C["ts_format"]`` (no offset)."""
        return dt.strftime(strftime_code(self.C["ts_format"]))

    # ------------------------------------------------------------------ conditions

    def eval_cond(self, cond: dict, row: dict) -> bool:
        """Evaluate a condition tree; any comparison involving null is false, ``not`` inverts."""
        if "and" in cond:
            return all(self.eval_cond(c, row) for c in cond["and"])
        if "or" in cond:
            return any(self.eval_cond(c, row) for c in cond["or"])
        if "not" in cond:
            return not self.eval_cond(cond["not"], row)
        col, op, value = cond["col"], cond["op"], cond["value"]
        a = row.get(col)
        if a is None or value is None:
            return False
        value = self._literal(value, a)
        if op == "==":
            return a == value
        if op == "!=":
            return a != value
        if op == "<":
            return a < value
        if op == "<=":
            return a <= value
        if op == ">":
            return a > value
        return a >= value

    def _literal(self, value, sample):
        """Convert a spec-form literal (written as in input files) to the column's Python type."""
        if isinstance(sample, _dt.datetime) and isinstance(value, str):
            return self.parse_ts(value)
        if isinstance(sample, Decimal) and isinstance(value, str):
            return Decimal(value)
        if isinstance(sample, _dt.date) and not isinstance(sample, _dt.datetime) and isinstance(value, str):
            return _dt.date.fromisoformat(value)
        return value

    # ------------------------------------------------------------------ closed reject list

    def reject_codes(self) -> set[str]:
        """The closed list of reject codes the rendered spec announces for this configuration."""
        codes = {"BAD_VALUE", "BAD_ROW", "MISSING_COLUMN"}
        if self.has("R06"):
            codes.add("EXTRA_COLUMN")
        if self.has("R07"):
            codes.add("NOT_ALLOWED")
        if self.has("R08"):
            codes |= {"DUPLICATE_KEY", "NULL_KEY"}
        if self.has("R16"):
            codes.add("NO_RATE")
        if self.has("R21"):
            codes |= {"CHECK_NOT_NULL", "CHECK_RANGE", "CHECK_REGEX", "CHECK_UNIQUE"}
        return codes

    # ------------------------------------------------------------------ R08 primary keys

    def key_duplicates(self, rows, key, policy: str):
        """Apply one reader's duplicate policy to parsed rows.

        Returns ``(kept, dropped, null_key, duplicate)``: kept rows in input order, dropped duplicates
        (``first``/``last``), rows rejected with ``NULL_KEY`` and rows rejected with ``DUPLICATE_KEY``.
        """
        key = list(key)
        seen_first: dict[tuple, int] = {}
        last_index: dict[tuple, int] = {}
        null_key, duplicate = [], []
        keyed = []
        for i, row in enumerate(rows):
            vals = tuple(row[c] for c in key)
            if any(v is None for v in vals):
                null_key.append(row)
                continue
            keyed.append((i, vals, row))
            seen_first.setdefault(vals, i)
            last_index[vals] = i
        kept, dropped = [], []
        if policy == "reject":
            emitted = set()
            for i, vals, row in keyed:
                if vals in emitted:
                    duplicate.append(row)
                else:
                    emitted.add(vals)
                    kept.append(row)
        elif policy == "last":
            for i, vals, row in keyed:
                (kept if last_index[vals] == i else dropped).append(row)
        else:  # "first"
            for i, vals, row in keyed:
                (kept if seen_first[vals] == i else dropped).append(row)
        return kept, dropped, null_key, duplicate

    # ------------------------------------------------------------------ report counters

    def counters(self, step: str, rows_in: int, rows_out: int, filtered: int = 0,
                 rejected: int = 0, rows_used: int | None = None) -> tuple:
        """One expected ``StepReport`` tuple ``(step, rows_in, rows_out, rows_used, filtered, rejected)``.

        ``rows_used`` defaults to ``rows_out`` (steps that emit one row per input row).
        """
        return (step, rows_in, rows_out, rows_out if rows_used is None else rows_used, filtered, rejected)

    # ------------------------------------------------------------------ DST probes (G2)

    def dst_probes(self) -> dict | None:
        """First ambiguous and first non-existent local times of ``C["zone"]`` in 2024, plus the UTC
        instant of the first occurrence.  ``None`` for a zone without daylight saving."""
        zone = ZoneInfo(self.C["zone"])
        ambiguous = nonexistent = None
        for day in range(366):
            date = _dt.date(2024, 1, 1) + _dt.timedelta(days=day)
            for hour in range(0, 4):
                for minute in (0, 15, 30, 45):
                    local = _dt.datetime(date.year, date.month, date.day, hour, minute)
                    a = local.replace(tzinfo=zone, fold=0).astimezone(UTC)
                    b = local.replace(tzinfo=zone, fold=1).astimezone(UTC)
                    if a != b:
                        back = a.astimezone(zone).replace(tzinfo=None)
                        if back == local:
                            if ambiguous is None:
                                ambiguous = local
                        elif nonexistent is None:
                            nonexistent = local
            if ambiguous is not None and nonexistent is not None:
                break
        if ambiguous is None and nonexistent is None:
            return None
        first = None
        if ambiguous is not None:
            first = ambiguous.replace(tzinfo=zone, fold=0).astimezone(UTC)
        return {"ambiguous": ambiguous, "nonexistent": nonexistent, "ambiguous_utc": first}

    # ------------------------------------------------------------------ R01 dialects

    def decode(self, content, encoding: str = "utf-8") -> str:
        """Inputs may be ``bytes``; R01 decodes with the reader's encoding (BOM handling included)."""
        if isinstance(content, bytes):
            return content.decode(encoding, errors="strict")
        return content

    # ------------------------------------------------------------------ R09 computed columns

    def quantize(self, value, scale: int) -> Decimal:
        """Round half-even to ``scale`` decimal places, keeping exactly that scale."""
        return Decimal(value).quantize(Decimal(1).scaleb(-scale), rounding=ROUND_HALF_EVEN)

    def div(self, a, b):
        """R09: ``a / b`` over ints is exact division to ``C["div_scale"]``; by zero or over null -> null."""
        if a is None or b is None or b == 0:
            return None
        return self.quantize(Decimal(a) / Decimal(b), self.C["div_scale"])

    def compute(self, row: dict, expr: dict):
        """Evaluate one R09 expression tree over a row (types and scales per the clarified spec)."""
        if "col" in expr:
            return row.get(expr["col"])
        if "lit" in expr:
            if expr["lit"] is None:
                return None
            if isinstance(expr["lit"], bool):
                return expr["lit"]
            return self.parse_cell(expr["type"], str(expr["lit"]))
        op = expr["op"]
        if op == "if":
            cond, a, b = expr["args"]
            return self.compute(row, a) if self.eval_cond(cond, row) else self.compute(row, b)
        if op == "concat":
            # concat turns every argument into text the way write_csv writes it; null -> empty
            return "".join(self.field_text(self.compute(row, a)) for a in expr["args"])
        a, b = (self.compute(row, x) for x in expr["args"])
        if a is None or b is None:
            return None
        if op == "/":
            return self.div(a, b)
        if isinstance(a, Decimal) or isinstance(b, Decimal):
            return self._decimal_arith(op, a, b)
        return {"+": a + b, "-": a - b, "*": a * b}[op]

    def _decimal_arith(self, op: str, a, b) -> Decimal:
        """R09: `+ -` -> max scale, `*` -> sum of scales, `/` -> ``C["div_scale"]`` (int counts as scale 0)."""
        x, y = Decimal(a), Decimal(b)
        s1 = max(-x.as_tuple().exponent, 0)
        s2 = max(-y.as_tuple().exponent, 0)
        if op == "+":
            return self.quantize(x + y, max(s1, s2))
        if op == "-":
            return self.quantize(x - y, max(s1, s2))
        if op == "*":
            return self.quantize(x * y, s1 + s2)
        return self.div(x, y)

    # ------------------------------------------------------------------ R10 grouping

    @staticmethod
    def _sorted_key(values):
        """Ascending key order with nulls last (G3)."""
        return tuple((v is None, v) for v in values)

    def group(self, rows, by, aggs) -> list[dict]:
        """R10: one row per group, ``by`` then ``aggs`` in the given order, ascending keys, nulls last."""
        buckets: dict[tuple, list] = {}
        for row in rows:
            key = tuple(row.get(c) for c in by)
            buckets.setdefault(key, []).append(row)
        out = []
        for key in sorted(buckets, key=self._sorted_key):
            members = buckets[key]
            result = {c: v for c, v in zip(by, key)}
            for name, spec in aggs.items():
                fn, col = spec["fn"], spec.get("col")
                values = [r.get(col) for r in members] if col is not None else []
                present = [v for v in values if v is not None]
                if fn == "count":
                    result[name] = len(members) if col is None else len(present)
                elif fn == "count_distinct":
                    result[name] = len({v for v in present})
                elif fn == "sum":
                    result[name] = sum(present) if present else None
                elif fn == "avg":
                    result[name] = None if not present else \
                        self.quantize(Decimal(sum(present)) / Decimal(len(present)), self.C["avg_scale"])
                elif fn == "min":
                    result[name] = min(present) if present else None
                elif fn == "max":
                    result[name] = max(present) if present else None
                else:
                    raise ValueError(fn)
            out.append(result)
        return out

    # ------------------------------------------------------------------ R11 joins

    def join_columns(self, left_cols, right_cols, on, suffix: str = "_r") -> list[str]:
        """R11 output columns: left, then right minus the join columns, clashing names suffixed."""
        joined = {b for _, b in on}
        return list(left_cols) + [c + suffix if c in left_cols else c for c in right_cols if c not in joined]

    def join(self, left, right, on, how: str, left_cols, right_cols, suffix: str = "_r") -> list[dict]:
        """R11: left-input order, matches in right-input order, null keys never match (G1)."""
        joined = {b for _, b in on}
        kept = [c for c in right_cols if c not in joined]
        names = {c: (c + suffix if c in left_cols else c) for c in kept}
        index: dict[tuple, list] = {}
        for row in right:
            key = tuple(row.get(b) for _, b in on)
            if any(v is None for v in key):
                continue
            index.setdefault(key, []).append(row)
        out = []
        for lrow in left:
            key = tuple(lrow.get(a) for a, _ in on)
            matches = [] if any(v is None for v in key) else index.get(key, [])
            if matches:
                for rrow in matches:
                    row = {c: lrow.get(c) for c in left_cols}
                    row.update({names[c]: rrow.get(c) for c in kept})
                    out.append(row)
            elif how == "left":
                row = {c: lrow.get(c) for c in left_cols}
                row.update({names[c]: None for c in kept})
                out.append(row)
        return out

    def join_counts(self, left, right, on, how: str) -> tuple[int, int]:
        """R11/G5: ``(rows_used, filtered)`` of a join; right-side rows are not part of ``rows_in``."""
        index: dict[tuple, set] = {}
        for row in right:
            key = tuple(row.get(b) for _, b in on)
            if any(v is None for v in key):
                continue
            index.setdefault(key, set()).add("x")
        matched = 0
        for lrow in left:
            key = tuple(lrow.get(a) for a, _ in on)
            if not any(v is None for v in key) and key in index:
                matched += 1
        if how == "left":
            return len(left), 0
        return matched, len(left) - matched

    # ------------------------------------------------------------------ R12 window functions

    def window(self, rows, partition, order, fns) -> list[dict]:
        """R12: rows stay in input order; nulls last for asc and first for desc; running_sum skips nulls."""
        out = [dict(r) for r in rows]
        buckets: dict[tuple, list[int]] = {}
        for i, row in enumerate(rows):
            buckets.setdefault(tuple(row.get(c) for c in partition), []).append(i)
        for indexes in buckets.values():
            arr = list(indexes)
            for col, direction in reversed(list(order)):
                nulls = [i for i in arr if rows[i].get(col) is None]
                values = [i for i in arr if rows[i].get(col) is not None]
                values.sort(key=lambda i: rows[i].get(col), reverse=(direction == "desc"))
                arr = nulls + values if direction == "desc" else values + nulls
            order_keys = [tuple(rows[i].get(c) for c, _ in order) for i in arr]
            rank = dense = 0
            running = {name: None for name in fns}
            for pos, idx in enumerate(arr):
                if pos == 0 or order_keys[pos] != order_keys[pos - 1]:
                    rank, dense = pos + 1, dense + 1
                for name, spec in fns.items():
                    fn, col = spec["fn"], spec.get("col")
                    offset = spec.get("offset", 1)
                    if fn == "row_number":
                        out[idx][name] = pos + 1
                    elif fn == "rank":
                        out[idx][name] = rank
                    elif fn == "dense_rank":
                        out[idx][name] = dense
                    elif fn == "lag":
                        out[idx][name] = rows[arr[pos - offset]].get(col) if pos - offset >= 0 else None
                    elif fn == "running_sum":
                        value = rows[idx].get(col)
                        if value is not None:
                            running[name] = value if running[name] is None else running[name] + value
                        out[idx][name] = running[name]
                    else:
                        raise ValueError(fn)
        return out

    # ------------------------------------------------------------------ R13 deduplication

    def dedupe(self, rows, key, keep):
        """R13: kept rows ordered by the first row of their key group; null-key rows are never duplicates."""
        groups: dict[tuple, list[dict]] = {}
        order: list[tuple[str, object]] = []
        for row in rows:
            k = tuple(row.get(c) for c in key)
            if any(v is None for v in k):
                order.append(("null", row))
                continue
            if k not in groups:
                groups[k] = []
                order.append(("key", k))
            groups[k].append(row)
        kept, removed = [], 0
        for kind, value in order:
            if kind == "null":
                kept.append(value)
                continue
            members = groups[value]
            if keep == "first":
                chosen = members[0]
            elif keep == "last":
                chosen = members[-1]
            else:
                fn, col = next(iter(keep.items()))
                present = [r for r in members if r.get(col) is not None]
                if not present:
                    chosen = members[0]
                elif fn == "max":
                    chosen = max(present, key=lambda r: r.get(col))
                elif fn == "min":
                    chosen = min(present, key=lambda r: r.get(col))
                else:
                    raise ValueError(fn)
            kept.append(chosen)
            removed += len(members) - 1
        return kept, removed

    # ------------------------------------------------------------------ R14 pivot / unpivot

    def pivot(self, rows, index, column, value, agg: str) -> list[dict]:
        """R14: index first, then non-null ``column`` values ascending, named as written.

        Rows with a null ``column`` value are filtered; a missing cell is null (``count``: 0).
        """
        used = [row for row in rows if row.get(column) is not None]
        seen = set()
        col_values = []
        for row in used:
            v = row[column]
            if v not in seen:
                seen.add(v)
                col_values.append(v)
        col_values.sort()
        index_values, seen = [], set()
        for row in used:
            v = row.get(index)
            if v not in seen:
                seen.add(v)
                index_values.append(v)
        index_values.sort(key=lambda v: (v is None, v))
        cells: dict[tuple, list] = {}
        for row in used:
            cells.setdefault((row.get(index), row[column]), []).append(row.get(value))
        out = []
        for iv in index_values:
            result = {index: iv}
            for cv in col_values:
                values = [v for v in cells.get((iv, cv), []) if v is not None]
                name = self.field_text(cv)
                if agg == "sum":
                    result[name] = sum(values) if values else None
                elif agg == "count":
                    result[name] = len(values)
                elif agg == "first":
                    result[name] = values[0] if values else None
                else:
                    raise ValueError(agg)
            out.append(result)
        return out

    def pivot_counts(self, rows, column) -> tuple[int, int]:
        """R14/G5: ``(rows_used, filtered)``; rows with a null pivot column value are filtered."""
        filtered = sum(1 for row in rows if row.get(column) is None)
        return len(rows) - filtered, filtered

    def unpivot(self, rows, keep, columns, name_col, value_col) -> list[dict]:
        """R14: one row per input row and listed column, in listed column order."""
        return [{**{k: row.get(k) for k in keep}, name_col: c, value_col: row.get(c)}
                for row in rows for c in columns]

    # ------------------------------------------------------------------ R15 time buckets

    def bucket(self, dt, size: str):
        """R15: bucket start aligned to 1970-01-01T00:00:00Z (weeks therefore start on Thursday)."""
        if dt is None:
            return None
        seconds = {"15m": 900, "1h": 3600, "1d": 86400, "7d": 604800}[size]
        epoch = self.utc(1970, 1, 1)
        offset = int((dt - epoch).total_seconds()) // seconds * seconds
        return epoch + _dt.timedelta(seconds=offset)

    # ------------------------------------------------------------------ R16 currency conversion

    def as_of_rate(self, rates, currency, at):
        """R16: greatest ``valid_from <= at`` for the currency; ties keep the last row in rates order."""
        if currency is None or at is None:
            return None
        best = None
        for row in rates:
            if row.get("currency") != currency:
                continue
            if row.get("valid_from") is not None and row["valid_from"] <= at:
                if best is None or row["valid_from"] >= best["valid_from"]:
                    best = row
        return None if best is None else best.get("rate")

    def convert(self, amount, rate):
        """R16: amount x rate rounded to 2 decimals half-even; a null amount gives null."""
        if amount is None or rate is None:
            return None
        return self.quantize(Decimal(amount) * Decimal(rate), 2)

    # ------------------------------------------------------------------ R17 SCD2

    def scd2(self, rows, current, key, tracked, now, columns) -> list[dict]:
        """R17: new/changed/unchanged keys over the existing dimension; sorted by key and ``valid_from``."""
        versions = [dict(r) for r in current]
        for row in rows:
            keyvals = {c: row.get(c) for c in key}
            open_rows = [v for v in versions
                         if all(v.get(c) == keyvals[c] for c in key) and v.get("valid_to") is None]
            if not open_rows:
                versions.append({**keyvals, **{c: row.get(c) for c in tracked},
                                 "valid_from": now, "valid_to": None})
            else:
                open_row = open_rows[-1]
                if any(open_row.get(c) != row.get(c) for c in tracked):
                    open_row["valid_to"] = now
                    versions.append({**keyvals, **{c: row.get(c) for c in tracked},
                                     "valid_from": now, "valid_to": None})
        result = [{c: v.get(c) for c in columns} for v in versions]
        result.sort(key=lambda r: (tuple((r.get(c) is None, r.get(c)) for c in key),
                                   (r.get("valid_from") is None, r.get("valid_from"))))
        return result

    # ------------------------------------------------------------------ R18 normalization

    def normalize(self, text, ops):
        """R18: operations applied in list order to non-null ``str`` values.

        ``trim``/``collapse_spaces`` work on spaces, tabs, ``\\r`` and ``\\n`` (the spec's class).
        """
        if text is None or not isinstance(text, str):
            return text
        for op in ops:
            if op == "trim":
                text = text.strip(" \t\r\n")
            elif op == "lower":
                text = text.lower()
            elif op == "upper":
                text = text.upper()
            elif op == "nfc":
                text = unicodedata.normalize("NFC", text)
            elif op == "collapse_spaces":
                text = re.sub(r"[ \t\r\n]+", " ", text)
            else:
                raise ValueError(op)
        return text

    # ------------------------------------------------------------------ R19 lookup

    def lookup(self, value, table, default=None):
        """R19: the first matching ``to`` in the table's order; no match or a null value -> default."""
        if value is None:
            return default
        for row in table:
            if row.get("from") == value:
                return row.get("to")
        return default

    # ------------------------------------------------------------------ R20 split / explode

    def split_parts(self, text, sep: str, count: int) -> list:
        """R20 ``split``: missing parts null, extra parts dropped (null input -> all null)."""
        if text is None:
            return [None] * count
        parts = text.split(sep)
        return (parts + [None] * count)[:count]

    def explode_parts(self, text, sep: str) -> list:
        """R20 ``explode``: one part per row; empty or null -> one null part."""
        if text is None or text == "":
            return [None]
        return text.split(sep)

    # ------------------------------------------------------------------ CSV of row dicts

    def csv_dicts(self, rows, columns, **kwargs) -> str:
        """A CSV file from row dicts: header ``columns`` and the values in that order."""
        return self.csv([[row.get(c) for c in columns] for row in rows], list(columns), **kwargs)
