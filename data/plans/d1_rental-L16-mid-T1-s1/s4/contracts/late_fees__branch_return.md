# Boundary late_fees__branch_return (s03-late-fees -> s11-branch-return)

Provider: s03-late-fees (`_compute_charges` building an ordered charges dict, debt from charges).
Consumer: s11-branch-return (appends 'branch_fee').

## Interface

```python
BRANCH_FEE = Decimal('10.00')

def return_item(self, booking_id: str, branch_id: str | None = None) -> Settlement
    # errors in order: NOT_FOUND (booking) ; INVALID_STATE (not PICKED_UP) ; NOT_FOUND (unknown branch)
def _compute_charges(self, booking, now, target_branch) -> dict[str, Decimal]
    # insertion order: 'late_fee' (if late) then 'branch_fee' (if target_branch != item.branch_id)
    # only non-zero entries; stored on booking.charges
```

`Settlement.debt_added == round2(sum(charges.values()))` and is added to member debt.
RETURNED event data `charges` equals Settlement.charges (same keys, same order, same values).

## Cross-cutting rules at this boundary
- G1_audit_log: no new events; RETURNED carries both charges.
- G2_money: each charge rounded on its own line; debt_added is the sum of rounded charges.
- G3_atomicity: return to an unknown branch leaves the booking PICKED_UP, debt and events unchanged.
