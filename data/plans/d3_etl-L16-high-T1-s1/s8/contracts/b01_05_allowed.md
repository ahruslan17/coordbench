# Boundary b01_05_allowed: S01 (readers.parse_row) -> S05 (allowed values)

S05 adds a check inside S01's `parse_row` after a value parsed successfully:

```python
parse_row(ctx: RunCtx, fields_by_column: dict[str, str | None], source: str, line: int) -> Rec | None
# order of checks per column: absent -> default/null; parse_value -> BAD_VALUE; allowed -> NOT_ALLOWED
ctx.reject(None, "NOT_ALLOWED", detail_with_column_name, source=source, line=line)
```

Null values always pass. With `ignore_case` the stored value is the first matching spelling of `allowed`.

Error codes: rejects `NOT_ALLOWED` (detail contains the column name).

Cross-cutting rules crossing this boundary:
- G2: a NOT_ALLOWED row is a reject with the source and original line, never dropped silently.
- G3: counted in the reader's rows_in and rejected.
