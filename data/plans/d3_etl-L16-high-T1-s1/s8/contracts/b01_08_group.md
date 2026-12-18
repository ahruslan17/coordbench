# Boundary b01_08_group: S01 (registry, report) -> S08 (group)

```python
register(OpSpec(name="group", params_required={"by", "aggs"}, params_optional=set(),
                is_reader=False, refs=(), infer=infer_group, run=run_group))
# aggs: {out_col: {"fn": "sum"|"avg"|"min"|"max"|"count"|"count_distinct", "col": str (optional only for count)}}
# output columns: [(b, type_of_b) for b in by] + [(out, agg_type) ...] in aggs order
StepOutcome(stream=groups, rows_in=len(input), rows_used=len(input), filtered=0, rejects=[])
Rec provenance of a group row = its first input row (source, line)
```

Error codes: validation `UNKNOWN_COLUMN`, `BAD_STEP` (bad fn / missing col), `BAD_TYPE` (sum/avg on non-numeric).

Cross-cutting rules crossing this boundary:
- G1: groups in ascending key order, nulls last per key position, independent of hash order.
- G3: rows_used counts combined input rows (rows_in = rows_used + filtered + rejected), rows_out = number of groups.
