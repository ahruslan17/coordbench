# Boundary b01_06_keys: S01 (readers.finish_reader) -> S06 (primary keys)

S06 fills the key-handling stage of S01's reader post-processing hook, used by every reader:

```python
finish_reader(ctx: RunCtx, recs: list[Rec], rows_in: int, rejects: list[Reject], filtered: int) -> StepOutcome
# stage 1 (S06): NULL_KEY rejects, then duplicates by key tuple (policy first | last | reject)
# stage 2 (S14): incremental watermark filter
# params: key: list[str] (schema columns), on_duplicate: 'first' | 'last' | 'reject' (default 'first')
```

`recs` covers the reader's whole output (all files of a glob, file order then line order). Rejected rows are reported with their own source and line.

Error codes: validation `UNKNOWN_COLUMN` (key column), `BAD_STEP` (bad on_duplicate); rejects `NULL_KEY`, `DUPLICATE_KEY`.

Cross-cutting rules crossing this boundary:
- G1: kept rows stay in input order (under `last`, at the position of the last occurrence); dict only for lookup.
- G2: every dropped row is filtered (first/last duplicates) or rejected (NULL_KEY, DUPLICATE_KEY) with source and line.
- G3: rows_in = rows_used + filtered + rejected for the reader.
