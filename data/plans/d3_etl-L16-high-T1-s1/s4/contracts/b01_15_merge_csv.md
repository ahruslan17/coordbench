# Boundary b01_15_merge_csv: S01 (write_csv, csvio, RunCtx.inputs) -> S15 (merge mode)

```python
# write_csv params registered by S01: path, columns, mode ('overwrite' | 'merge'), key (list[str])
csvio.parse_csv(text: str, delimiter: str = ",") -> list[tuple[int, list[str] | None]]
csvio.write_csv_text(header: list[str], rows: list[list[str]]) -> str
values.format_value(value, type_name) -> str     # key comparison on written text form
RunCtx.inputs.get(path)                          # existing output; absent -> write from scratch
StepOutcome(stream=input_stream_unchanged, rows_in=n, rows_used=n, filtered=0, rejects=[], outputs={path: text})
```

Merge: existing rows keep their order; a new row whose key equals an existing key replaces it in place; new keys are appended in input order.

Error codes: validation `BAD_STEP` (bad mode, merge without key), `UNKNOWN_COLUMN` (key column not written).

Cross-cutting rules crossing this boundary:
- G1: idempotent and deterministic: merging the same input twice yields identical text.
- G3: rows_out of the writer = rows of its input stream, not the file size.
