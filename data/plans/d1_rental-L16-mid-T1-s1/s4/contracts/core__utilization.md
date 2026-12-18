# Boundary core__utilization (s01-core-seasonal -> s15-utilization)

Provider: s01-core-seasonal (items in insertion order; `Booking.picked_up_at`, `Booking.returned_at`, status).
Consumer: s15-utilization (and the `report()` dispatcher later extended by s16).

## Interface

```python
# provider data
Booking.picked_up_at: datetime | None   # set by pick_up
Booking.returned_at: datetime | None    # set in return step 1

# consumer API
def report(self, kind: str, period: tuple[datetime, datetime])
    # 'utilization' -> dict[item_id, Decimal]; 'top_members' (s16)
    # unknown kind -> DomainError('INVALID_ARGUMENT'); to <= from_ -> DomainError('INVALID_PERIOD')
    # read-only: no events, no state change
def _report_utilization(self, from_, to, now) -> dict[str, Decimal]
    # every item; sum of |[picked_up_at, returned_at or now) ∩ [from_, to)| / (to - from_)
    # quantize Decimal('0.0001'), ROUND_HALF_EVEN
```

## Cross-cutting rules at this boundary
- G1_audit_log: report records no events.
- (G2_money does not apply: utilization is a 4-dp fraction, not money.)
