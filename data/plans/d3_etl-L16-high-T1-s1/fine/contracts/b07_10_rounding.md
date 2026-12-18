# Boundary b07_10_rounding: S07 (decimal helpers) -> S10 (convert)

```python
values.round_half_even(d: Decimal, scale: int) -> Decimal
amount_czk = values.round_half_even(amount * rate, 2)   # amount int counts as scale 0
```

The multiplication runs in a high-precision local decimal context (no precision loss before rounding).

Error codes: none (rounding never fails; unexpected errors -> BAD_VALUE via RunCtx.guard).

Cross-cutting rules crossing this boundary:
- G1: same rounding (ROUND_HALF_EVEN) for every row, deterministic.
- G2: arithmetic failures never escape run().
