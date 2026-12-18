# Core interface provided by S1 (used by every S1__Sx boundary)

Everything here is created by S1 and must stay backward compatible; later subtasks only add.

## Public API (sensorium/__init__.py)

```python
Pipeline(definition: dict, clock, state=None)
Pipeline.validate() -> list[Issue]          # never raises
Pipeline.run(inputs: dict[str, str | bytes]) -> RunResult
Issue(code: str, step: str | None, message: str)
Reject(step: str, source: str | None, line: int | None, code: str, detail: str)
StepReport(step, rows_in, rows_out, rows_used, filtered, rejected)      # all ints except step
RunResult(outputs: dict[str, str], rejects: list[Reject], report: list[StepReport],
          warnings: list, quality: dict, quality_total: dict)
PipelineError(Exception): .issues: list[Issue], .result: RunResult | None
PlanStep(id, op, params)                    # compatibility only
```

Issue codes: `DUPLICATE_ID`, `BAD_STEP`, `UNKNOWN_STEP`, `UNKNOWN_COLUMN`, `BAD_TYPE`,
`MISSING_INPUT` (run only), later `TOO_MANY_REJECTS` (S16) and `CYCLE` (S24).
Reject codes (closed list, G2): `BAD_VALUE`, `BAD_ROW`, `MISSING_COLUMN`, `EXTRA_COLUMN`,
`NOT_ALLOWED`, `DUPLICATE_KEY`, `NULL_KEY`, `NO_RATE`, `CHECK_NOT_NULL`, `CHECK_RANGE`,
`CHECK_REGEX`, `CHECK_UNIQUE`.

## Values (sensorium/values.py)

Python representation: `int`, `decimal.Decimal` (keeps the written scale), `str`,
`datetime` (tz-aware UTC), `None` = null. Types: `"int" | "str" | "decimal" | "timestamp"`.

```python
parse_value(text: str, type: str) -> object        # ValueError on bad text; '' handled by caller as None
parse_literal(lit, type: str) -> object             # condition/default literals; ValueError on mismatch
format_value(value, type: str, decimal_sep: str = ".") -> str   # caller maps None
sort_key(value, nulls_last: bool = True) -> tuple   # null-aware, total order within one type
```

## Streams and steps (sensorium/stream.py, sensorium/steps/registry.py)

```python
@dataclass
class Row:
    values: dict[str, object]      # column -> value, in stream column order
    source: str | None             # input path the row came from
    line: int | None               # 1-based original line (header = line 1)

@dataclass
class Stream:
    columns: dict[str, str]        # ordered column -> type
    rows: list[Row]

Schema = dict[str, str] | None     # None = unknown at validation (e.g. pivot output); skip column checks

class StepSpec:
    op: str
    reader: bool = False
    required: frozenset[str]       # besides id/op
    optional: frozenset[str]       # besides input; later subtasks add their params here
    refs: tuple[str, ...] = ()     # extra step-reference params, e.g. ("rates",), ("current",)
    def check(self, step: dict, schemas: dict[str, Schema]) -> tuple[list[Issue], Schema]: ...
    def run(self, ctx: "StepContext", streams: dict[str, Stream]) -> Stream: ...
    # schemas/streams keys: "input" (non-readers) and every name in refs

def register(spec: StepSpec) -> StepSpec
def get(op: str) -> StepSpec | None
```

Readers: `run` receives `streams == {}` and reads `ctx.inputs[path]`. Reader processing order:
per-row parse (decode, field count, schema/defaults/extra columns S3, value parse, allowed S4)
-> stage list over the whole reader output: incremental (S21/S23) -> primary key (S5).
Reader stages are registered in `sensorium/steps/readers_common.py` as an ordered list so
later subtasks insert theirs at a fixed position; every reader op calls it.

## StepContext (sensorium/engine.py)

```python
ctx.step_id: str; ctx.step: dict; ctx.clock; ctx.inputs: Mapping[str, str | bytes]
ctx.state_before: Mapping           # read-only copy of state at run start
ctx.pending_state: dict             # committed to state only after a successful run (S21)
ctx.reject(row: Row | None, code: str, detail: str, *, source=None, line=None) -> None
ctx.count_filtered(n: int = 1) -> None
ctx.set_rows_in(n: int) -> None     # readers: data records incl. rejected
ctx.set_rows_used(n: int) -> None   # combining/expanding steps
ctx.write_output(path: str, text: str) -> None
ctx.guard(row: Row, fn: Callable[[], T], code: str = "BAD_VALUE") -> tuple[bool, T | None]
ctx.warn(row: Row, rule: str) -> None   # added by S15
```

Report: `rows_in` = set value or len(input rows); `rows_out` = len(output rows);
`rows_used` = set value or rows_out; `filtered`/`rejected` = counters. G3 must hold.

## Cross-cutting rules

- G1 deterministic order (stable sorts, groups ascending nulls last, input order kept).
- G2 no crash / no silent loss (every exception per row -> reject with source + original line).
- G3 reconciliation (`rows_in = rows_used + filtered + rejected`).
