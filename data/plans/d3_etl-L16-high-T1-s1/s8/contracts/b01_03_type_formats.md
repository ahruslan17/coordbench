# Boundary b01_03_type_formats: S01 (value model) -> S03 (type formats)

S03 extends `freightflow/values.py` from S01 without changing signatures:

```python
@dataclass
class TypeSpec:
    name: str            # 'int' | 'str' | 'decimal' | 'timestamp' | 'date'
    options: dict        # S03: 'decimal_sep', 'format'; S05: 'allowed', 'ignore_case'

type_spec(entry: str | dict) -> TypeSpec        # ValueError on unknown type / bad option -> BAD_STEP
parse_value(text: str, spec: TypeSpec) -> object  # '' -> None; ValueError -> BAD_VALUE reject
format_value(value, type_name: str) -> str        # None -> ''; date -> 'YYYY-MM-DD'; timestamp -> '...Z'
parse_literal(value, type_name: str, spec: TypeSpec | None = None) -> object  # TypeError -> BAD_TYPE
```

Values: date -> `datetime.date`; timestamp read with `format` -> UTC-aware datetime; decimal read with `decimal_sep` keeps the written scale. Stream column types stay plain type names.

Format codes: `DD`, `MM`, `YYYY`, `HH`, `MM` after `HH:` = minutes, `SS`; other characters are literals.

Error codes: `BAD_STEP` (bad dict entry, validation), `BAD_VALUE` (reject, detail contains column name).

Cross-cutting rules crossing this boundary:
- G2: an unparsable formatted value becomes a BAD_VALUE reject of that row, never an exception out of run().
