# Boundary core__late_fees (s01-core-seasonal -> s03-late-fees)

Provider: s01-core-seasonal (return pipeline, debt, RETURNED event).
Consumer: s03-late-fees (late fee charge).

## Interface

```python
# rental/fees.py (new, s03)
def late_days(lateness: timedelta) -> int        # ceil(lateness / 24h); 0 if lateness <= 0
def late_fee(days: int) -> Decimal               # marginal: d1-2 3.50, d3-5 7.50, d6+ 21.50; round2 once

# RentalService hook (declared by s01, implemented by s03)
def _compute_charges(self, booking: Booking, now: datetime, target_branch: str) -> dict[str, Decimal]
    # ordered: 'late_fee' (s03) then 'branch_fee' (s11); only non-zero entries
def _late_fee_charge(self, booking: Booking, now: datetime) -> Decimal   # helper, '0.00' if not late
```

Core guarantees (s01) used by s03:
- Return step 2 stores the dict on `booking.charges`; step 4 adds `round2(sum(charges))` to
  `member.debt` and reports it as `Settlement.debt_added`; RETURNED event data `charges` is an
  equal copy.
- Deposit refund (s02) is independent of charges.

Examples: 2 late days -> 7.00; 3 -> 14.50; 5 -> 29.50; 6 -> 51.00; return exactly at end -> no charge.

## Cross-cutting rules at this boundary
- G1_audit_log: RETURNED.charges equals Settlement.charges.
- G2_money: fee computed from unrounded bracket amounts, rounded once; 2 dp.
- G3_atomicity: a failing return_item (NOT_FOUND / INVALID_STATE) adds no debt and no event.
