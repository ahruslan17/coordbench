# Boundary b01_14_incremental: S01 (engine state commit, finish_reader) -> S14 (incremental)

```python
Pipeline(definition, clock, state=None)      # state: dict-like (in, [], []=) or None
RunCtx.state                                  # read-only view for ops
RunCtx.set_state(key: str, value) -> None     # buffered; engine applies after successful run()
finish_reader(ctx, recs, rows_in, rejects, filtered) -> StepOutcome
#   stage 1: keys (S06), stage 2: incremental filter (S14)
# state key: "freightflow:watermark:<step id>" -> {"type": type_name, "value": canonical text}
```

On any `PipelineError` raised by run() (validation issues, MISSING_INPUT, TOO_MANY_REJECTS if present) the engine discards buffered state updates, so `state` is unchanged.

Error codes: validation `UNKNOWN_COLUMN` (incremental column), `BAD_TYPE` (non-orderable type), `BAD_STEP` (malformed).

Cross-cutting rules crossing this boundary:
- G1: outputs depend only on definition, inputs, state-before-run and clock.
- G2: rows at/below the watermark or with null watermark column are counted as filtered, not lost.
- G3: reader rows_in = rows_used + filtered + rejected also with watermark filtering.
