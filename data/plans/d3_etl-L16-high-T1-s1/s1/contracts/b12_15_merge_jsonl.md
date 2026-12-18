# Boundary b12_15_merge_jsonl: S12 (write_jsonl) -> S15 (merge mode)

```python
# write_jsonl params registered by S12: path, columns, nest, mode ('overwrite' | 'merge'), key (list[str])
# existing file: one json.loads(line) object per non-empty line of inputs[path]
# key comparison: text form of each key value (values.format_value for new rows; str(int) / the string for old rows)
# serialization of every resulting object: json.dumps(obj, separators=(",", ":")) + "\n"
StepOutcome(stream=input_stream_unchanged, rows_in=n, rows_used=n, filtered=0, rejects=[], outputs={path: text})
```

Existing objects keep their order and their parsed JSON values; a new row with an existing key replaces that object in place; new keys are appended in input order.

Error codes: validation `BAD_STEP` (bad mode, merge without key), `UNKNOWN_COLUMN` (key column).

Cross-cutting rules crossing this boundary:
- G1: merging the same input twice yields byte-identical output.
- G3: writer rows_out = rows of its input stream.
