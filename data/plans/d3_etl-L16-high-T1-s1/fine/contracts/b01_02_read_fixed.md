# Boundary b01_02_read_fixed: S01 (core engine) -> S02 (read_fixed)

S02 consumes from S01:

```python
# freightflow/registry.py
register(OpSpec(name="read_fixed", params_required={"path", "fields"},
                params_optional={"key", "on_duplicate", "incremental", "defaults", "on_extra"},
                is_reader=True, refs=(), infer=infer_fixed, run=run_fixed))
get(name: str) -> OpSpec | None
Rec(values: dict[str, object], source: str, line: int)
Stream(columns: list[tuple[str, str]], rows: list[Rec])
StepOutcome(stream, rows_in: int, rows_used: int, filtered: int, rejects: list[Reject], outputs: dict = {})
StepCtx.issue(code: str, message: str) -> None
RunCtx.inputs, RunCtx.reject(rec_or_None, code, detail, source=..., line=...)

# freightflow/ops/readers.py
parse_row(ctx: RunCtx, fields_by_column: dict[str, str | None], source: str, line: int) -> Rec | None
finish_reader(ctx: RunCtx, recs: list[Rec], rows_in: int, rejects: list[Reject], filtered: int) -> StepOutcome
# engine path resolution (shared with read_csv)
resolve_paths(ctx, path: str) -> list[str]   # raises PipelineError([Issue("MISSING_INPUT", step_id, ...)])
```

S02 provides: op `read_fixed`; output columns = `fields` in order with their type names.

Error codes: validation `BAD_STEP` (bad `fields`); run `MISSING_INPUT` (PipelineError); rejects `BAD_ROW` (short line, undecodable bytes), `BAD_VALUE` (via parse_row, detail contains the column name).

Cross-cutting rules crossing this boundary:
- G2: every line of the file is emitted or rejected with source path and 1-based line number (no header: first line is line 1).
- G3: rows_in = number of lines = rows_used + filtered + rejected (finish_reader builds the report numbers).
