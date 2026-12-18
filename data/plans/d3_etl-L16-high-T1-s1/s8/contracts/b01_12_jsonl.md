# Boundary b01_12_jsonl: S01 (registry, writers, values) -> S12 (write_jsonl)

```python
register(OpSpec(name="write_jsonl", params_required={"path"}, params_optional={"columns", "nest", "mode", "key"},
                is_reader=False, refs=(), infer=infer_writer, run=run_write_jsonl))
StepOutcome(stream=input_stream_unchanged, rows_in=n, rows_used=n, filtered=0, rejects=[],
            outputs={path: text})
# text = "".join(json.dumps(obj, separators=(",", ":")) + "\n" for each row); "" when empty
# value mapping: int -> int, decimal/timestamp/date -> values.format_value(...) string, str -> str, None -> null
```

Error codes: validation `UNKNOWN_COLUMN` (columns), `BAD_STEP` (bad nest, conflicting nested names).

Cross-cutting rules crossing this boundary:
- G1: keys in column order, rows in stream order; byte-identical output for identical inputs.
- G3: writer rows_in = rows_out = rows_used = input stream size.
