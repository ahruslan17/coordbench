# Boundary b03_07_compute_types: S03 (date type, formats) -> S07 (compute)

S07 must treat every S03 type as a first-class expression type:

```python
# expression types: 'int' | 'str' | 'decimal' | 'timestamp' | 'date'
{"col": "d"}                          # type of column d, e.g. 'date'
{"lit": "2024-03-07", "type": "date"}  # parsed with values.parse_literal(v, 'date')
{"op": "concat", "args": [...]}       # each arg -> values.format_value(v, its type): date -> 'YYYY-MM-DD'
```

Arithmetic accepts only int/decimal (date/timestamp/str operands -> `BAD_TYPE`). `if` branches must have identical types (date vs date ok). A computed column replacing an existing one takes the new type at the same position.

Error codes: `BAD_TYPE` (validation).

Cross-cutting rules crossing this boundary:
- G2: type errors are found at validation; formatting a value never raises at run time.
