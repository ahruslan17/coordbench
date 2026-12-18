# Boundary b01_10_convert: S01 (registry refs, guard) -> S10 (convert)

```python
register(OpSpec(name="convert", params_required={"amount", "currency", "at", "rates", "target"},
                params_optional=set(), is_reader=False, refs=("rates",), infer=infer_convert, run=run_convert))
StepCtx.ref_columns["rates"] must contain currency:str, valid_from:timestamp, rate:decimal
RunCtx.refs["rates"] -> Stream (rows in the rates step's order)
RunCtx.reject(rec, "NO_RATE", detail)   # rec keeps the source/line of the original input line
# output columns: input columns + [("amount_czk", "decimal")]
```

Error codes: validation `UNKNOWN_STEP` (rates), `UNKNOWN_COLUMN`, `BAD_TYPE`, `BAD_STEP` (target != 'CZK'); reject `NO_RATE`.

Cross-cutting rules crossing this boundary:
- G1: ties on valid_from resolved by rates-step order (last wins); emitted rows keep input order.
- G2: NO_RATE rejects carry the source path and the original line of the row (e.g. a.csv line 2), never an exception.
- G3: rates rows are not in rows_in; rows_in = rows_out + rejected, rows_used = rows_out.
