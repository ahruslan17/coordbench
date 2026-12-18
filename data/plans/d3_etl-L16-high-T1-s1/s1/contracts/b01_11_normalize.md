# Boundary b01_11_normalize: S01 (registry, guard) -> S11 (normalize)

```python
register(OpSpec(name="normalize", params_required={"columns"}, params_optional=set(),
                is_reader=False, refs=(), infer=infer_normalize, run=run_normalize))
# columns: {col: ["trim" | "lower" | "upper" | "nfc" | "collapse_spaces", ...]}
# infer: output columns == input columns (names, order, types unchanged)
# run: per row via RunCtx.guard; null values untouched
```

Error codes: validation `UNKNOWN_COLUMN`, `BAD_TYPE` (non-str column), `BAD_STEP` (unknown operation).

Cross-cutting rules crossing this boundary:
- G2: per-row failures become rejects of that row.
- G3: rows_in = rows_out + rejected; rows_used = rows_out.
