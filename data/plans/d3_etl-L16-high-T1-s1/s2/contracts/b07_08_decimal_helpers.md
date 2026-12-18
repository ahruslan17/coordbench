# Boundary b07_08_decimal_helpers: S07 (decimal helpers) -> S08 (group)

S08 reuses the helpers that S07 adds to `freightflow/values.py`:

```python
values.scale_of(d: Decimal | int) -> int                  # Decimal('1.50') -> 2, int -> 0
values.round_half_even(d: Decimal, scale: int) -> Decimal  # quantize(ROUND_HALF_EVEN), exact scale
```

Usage in group: `avg = round_half_even(Decimal(sum) / Decimal(count), 4)` computed in a high-precision local context; `sum` of decimals is quantized to `max(scale_of(v))` over the summed values (exact, no rounding needed).

Error codes: none.

Cross-cutting rules crossing this boundary:
- G1: results are deterministic (same rounding mode and precision everywhere).
