# Boundary b03_05_schema_options: S03 (dict schema entries) -> S05 (allowed, ignore_case)

S03's `type_spec(entry)` keeps option keys it does not interpret; S05 validates and uses two of them:

```python
spec = values.type_spec({"type": "str", "allowed": ["Gold", "Silver"], "ignore_case": True})
spec.name == "str"
spec.options["allowed"] == ["Gold", "Silver"]
spec.options["ignore_case"] is True
```

Rules: `allowed` must be a non-empty list of strings and `ignore_case` a bool, only for type `str`; otherwise validation issue `BAD_STEP`. Matching with ignore_case uses `str.casefold()`, replacement = first match in list order.

Error codes: `BAD_STEP` (validation), `NOT_ALLOWED` (reject).

Cross-cutting rules crossing this boundary:
- G2: bad option combinations are caught at validation, so run() never raises on them.
