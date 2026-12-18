# Boundary tiers__reschedule (s06-tiers -> s08-reschedule)

Provider: s06-tiers (payments ledger `_record_payment`, `_current_tier`); through it the core
availability `_is_available(..., ignore_booking_id)` and `pricing.price_lines`.
Consumer: s08-reschedule.

## Interface

```python
def reschedule(self, booking_id: str, new_start: datetime, new_end: datetime) -> Decimal
    # errors, in order: NOT_FOUND ; status != 'BOOKED' -> INVALID_STATE ;
    #   new_end <= new_start or new_start < now -> INVALID_PERIOD ;
    #   not _is_available(item, new_start, new_end, now, ignore_booking_id=booking_id) -> ITEM_UNAVAILABLE
    # NOT checked: WRONG_BRANCH, DEBT_LIMIT, LIMIT_EXCEEDED
    # delta = new_price - old_price (2 dp, may be negative)
    # booking.start/end/price/price_lines updated
    # self._record_payment(member_id, now, delta)   -> ledger (tiers, top_members)
    # emits RESCHEDULED {booking_id, delta}; returns delta

def _record_payment(self, member_id: str, at: datetime, amount: Decimal) -> None  # signed, skip 0
```

## Cross-cutting rules at this boundary
- G1_audit_log: exactly one RESCHEDULED event per success, none on failure, no waitlist processing.
- G2_money: delta is a 2-dp Decimal; the ledger sum after reschedule equals the new price.
- G3_atomicity: a failed reschedule leaves period, price, ledger and events unchanged.
