# Boundary b03_04_typed_defaults: S03 (type formats) -> S04 (defaults)

S04 parses every default with the column's full `TypeSpec` from S03, exactly like a field of the input file:

```python
spec = values.type_spec(schema[col])      # may carry 'format' / 'decimal_sep'
default_value = values.parse_value(defaults[col], spec)   # ValueError -> validation issue BAD_TYPE
```

So a default for `{"type": "date", "format": "MM/DD/YYYY"}` is written `"03/07/2024"`, and a decimal default with `decimal_sep=","` is written `"1,50"`.

Error codes: `BAD_TYPE` (default not parsable with the spec), at validation time.

Cross-cutting rules crossing this boundary:
- G2: defaults are validated up front, so filling a missing column never raises during run().
