# Boundary b03_08_group_types: S03 (date type) -> S08 (group)

S08 groups and aggregates on every S03 type:

```python
# by columns may be of type date/timestamp/decimal; keys compare by Python value (date < date)
# min/max on date/timestamp/str/int/decimal return the original value with its column type
# output column types: by -> same type; min/max -> same type as col
```

Written through `values.format_value(value, 'date')` -> `YYYY-MM-DD`.

Error codes: `BAD_TYPE` for sum/avg on date/timestamp/str.

Cross-cutting rules crossing this boundary:
- G1: ascending key order uses the typed values (dates chronologically, not as formatted text).
