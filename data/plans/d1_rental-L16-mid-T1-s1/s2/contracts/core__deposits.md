# Boundary core__deposits (s01-core-seasonal -> s02-deposits)

Provider: s01-core-seasonal (RentalService core, pick_up / return_item pipeline).
Consumer: s02-deposits (fills the deposit hooks).

## Interface

```python
# rental/pricing.py (provided by s01)
CATEGORIES: dict[str, tuple[Decimal, Decimal]]  # category -> (day_rate, deposit)
#   tent (25.25, 305.00), kayak (9.00, 285.00), sleeping_bag (18.60, 50.00)

# rental/models.py (provided by s01)
Booking.deposit_held: Decimal = Decimal('0.00')
Settlement(booking_id: str, charges: dict[str, Decimal], deposit_refund: Decimal, debt_added: Decimal)

# RentalService hooks (declared by s01, implemented by s02)
def _hold_deposit(self, booking: Booking, now: datetime) -> None
    # called by pick_up after NOT_FOUND / INVALID_STATE / ITEM_UNAVAILABLE checks passed
def _settle_deposit(self, booking: Booking) -> Decimal
    # called in return step 3; returns full held deposit, resets deposit_held to 0.00
```

Public behaviour visible across the boundary:
- `pick_up(booking_id)` -> None; errors NOT_FOUND, INVALID_STATE, ITEM_UNAVAILABLE.
- `return_item(booking_id, branch_id=None)` -> Settlement; `deposit_refund` is the full category
  deposit (charges are never deducted from it), `Decimal('0.00')` if none.
- RETURNED event data `deposit_refund` == Settlement.deposit_refund.
- `cancel` never involves a deposit.

## Cross-cutting rules at this boundary
- G1_audit_log: no new event types; RETURNED carries deposit_refund.
- G2_money: deposit_refund is a Decimal with exponent -2.
- G3_atomicity: a failing pick_up / return_item holds or refunds nothing.
