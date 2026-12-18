# Boundary b01_09_join: S01 (registry refs, engine) -> S09 (join)

```python
register(OpSpec(name="join", params_required={"right", "on", "how"}, params_optional={"suffix"},
                is_reader=False, refs=("right",), infer=infer_join, run=run_join))
# engine (S01): every name in OpSpec.refs must reference an earlier step -> else UNKNOWN_STEP
StepCtx.ref_columns["right"] -> list[tuple[str, str]] | None
RunCtx.refs["right"] -> Stream     # the right step's output stream
# on: [[left_col, right_col], ...]; how: 'inner' | 'left'; suffix default '_r'
# output columns: left columns + right columns minus right join columns, clashes get suffix
StepOutcome(rows_in=len(left), rows_used=#left rows with >=1 output row, filtered=#unmatched (inner), rejects=[])
```

Error codes: validation `UNKNOWN_STEP` (right), `UNKNOWN_COLUMN`, `BAD_TYPE` (join columns of different types), `BAD_STEP` (bad how/on).

Cross-cutting rules crossing this boundary:
- G1: output in left-input order, matches of one left row in right-input order; null keys never match.
- G3: right rows are not in rows_in; rows_in = rows_used + filtered + rejected.
