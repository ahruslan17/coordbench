# Boundary b03_12_jsonl_dates: S03 (date type, formats) -> S12 (write_jsonl)

```python
values.format_value(datetime.date(2024, 3, 7), "date") == "2024-03-07"   # JSON string
values.format_value(Decimal("1.50"), "decimal") == "1.50"                # JSON string, scale kept
# timestamps read with a format are written as "YYYY-MM-DDTHH:MM:SSZ"
```

write_jsonl emits date/decimal/timestamp values as JSON strings in the canonical form, regardless of the format they were read with.

Error codes: none.

Cross-cutting rules crossing this boundary:
- G1: the canonical text form is the same for CSV and JSONL writers.
