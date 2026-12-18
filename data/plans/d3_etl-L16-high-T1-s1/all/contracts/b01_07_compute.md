# Boundary b01_07_compute: S01 (registry, conditions, values) -> S07 (compute)

S07 registers a transform op and uses S01 services:

```python
register(OpSpec(name="compute", params_required={"columns"}, params_optional=set(),
                is_reader=False, refs=(), infer=infer_compute, run=run_compute))
# infer: StepCtx.input_columns -> output columns; issues via StepCtx.issue
conditions.check_condition(cond, columns: dict[str, str]) -> list[str]   # for `if`
conditions.eval_condition(cond, row: dict, columns) -> bool | None        # `if` takes a only when True
values.parse_literal(v, type_name) ; values.format_value(v, type_name)    # lit, concat
RunCtx.guard(rec, fn)   # per-row; exception -> BAD_VALUE reject of that row
```

S07 also provides shared helpers in values.py (see b07_08, b07_10):
`scale_of(d) -> int`, `round_half_even(d: Decimal, scale: int) -> Decimal`.

Error codes: validation `UNKNOWN_COLUMN`, `BAD_TYPE`, `BAD_STEP`; run: none expected (division by zero -> null), unexpected exceptions -> `BAD_VALUE` via guard.

Cross-cutting rules crossing this boundary:
- G2: evaluation errors become rejects of the row, never exceptions out of run().
- G3: one output row per input row: rows_used = rows_out, rows_in = rows_out + rejected.
