# Boundary b01_04_schema_evolution: S01 (readers) -> S04 (defaults, on_extra)

S04 changes behaviour behind these S01 interfaces (signatures unchanged):

```python
# freightflow/ops/readers.py
parse_row(ctx: RunCtx, fields_by_column: dict[str, str | None], source: str, line: int) -> Rec | None
#   fields_by_column[col] is None  <=> column absent from the file header
#   S01: absent -> MISSING_COLUMN reject;  S04: absent -> parsed default or None (row kept)
# read_csv params (registered by S01 as optional): defaults: dict[str, str], on_extra: 'ignore' | 'error'
```

Per file: with `on_extra='error'` and header columns outside the schema, every data row of that file is rejected with `EXTRA_COLUMN` at its own line (header = line 1). `read_fixed` accepts but ignores both options.

Error codes: validation `UNKNOWN_COLUMN` (default for a non-schema column), `BAD_TYPE` (default does not parse), `BAD_STEP` (bad on_extra); rejects `EXTRA_COLUMN`.

Cross-cutting rules crossing this boundary:
- G2: EXTRA_COLUMN rejects carry source path and original line numbers; no row disappears silently.
- G3: rejected rows count in rows_in and rejected of the reader.
