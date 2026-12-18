# Boundary core__cancel_refunds (s01-core-seasonal -> s04-cancel-refunds)

Provider: s01-core-seasonal (cancel(), CANCELLED event, `_record_payment` hook, waitlist hook).
Consumer: s04-cancel-refunds (member refund rule).

## Interface

```python
# RentalService hook (declared by s01, implemented by s04)
def _refund_for(self, booking: Booking, now: datetime) -> Decimal
    # notice = booking.start - now
    # notice >= 72h -> 100% ; notice >= 24h -> 50% ; else 0%   (of booking.price, current)
    # round2(price * pct), exponent -2

# public (s01)
def cancel(self, booking_id: str) -> Decimal
    # NOT_FOUND ; status != 'BOOKED' -> INVALID_STATE
    # status CANCELLED, booking.refund = refund, _record_payment(member, now, -refund)
    # emits CANCELLED {booking_id, refund, reason: 'member'}, then waitlist events
```

`_refund_for` is used only for member cancellations; maintenance cancellations (s13) refund 100%.

## Cross-cutting rules at this boundary
- G1_audit_log: exactly one CANCELLED event with `refund` equal to the returned value, reason 'member'.
- G2_money: percentage applied to the unrounded price, rounded once half-even (12.625 -> 12.62).
- G3_atomicity: cancel of a non-BOOKED or unknown booking raises and records nothing.
