# Boundary cancel_refunds__tiers (s04-cancel-refunds -> s06-tiers)

Provider: s04-cancel-refunds (refund amount of a member cancellation, passed to `_record_payment`).
Consumer: s06-tiers (payments ledger and tier window).

## Interface

```python
# rental/models.py (s06)
@dataclass
class Payment:
    member_id: str
    at: datetime          # clock time of the charge / refund / debt payment
    amount: Decimal       # signed, 2 dp: +price, -refund, +pay_debt, +/-reschedule delta

# RentalService (s06)
self._payments: list[Payment]
def _record_payment(self, member_id: str, at: datetime, amount: Decimal) -> None   # skips 0
def _payments_sum(self, member_id, lo, hi, *, lo_inclusive: bool, hi_inclusive: bool) -> Decimal
def _earned_tier(self, total: Decimal) -> str      # GOLD >= 800.00, SILVER >= 350.00
def _current_tier(self, member_id: str, now: datetime) -> str
    # window (now - 120 days, now]; max(base tier, earned tier)

# cancel (s01 + s04): calls self._record_payment(member_id, now, -refund) with the
# refund returned by _refund_for (100% / 50% / 0%).
```

A refund is a negative payment at cancel time; it lowers the earned tier immediately.

## Cross-cutting rules at this boundary
- G2_money: ledger entries are the already rounded 2-dp price/refund values; sums are of rounded values.
- G3_atomicity: a failing cancel or book records no payment (the ledger is restored by `_transaction`).
