# Boundary waitlist__maintenance (s12-waitlist -> s13-maintenance)

Provider: s12-waitlist (`_process_waitlist`, run once as return step 7) and the return pipeline / availability core it relies on.
Consumer: s13-maintenance.

## Interface

```python
MAINTENANCE_EVERY = 5
MAINTENANCE_DURATION = timedelta(hours=48)

# Item fields (rental/models.py): returns_since_maintenance: int, maintenance_start, maintenance_until

def _after_return_maintenance(self, item: Item, now: datetime) -> None
    # return step 5: counter += 1; at 5 -> window [now, now + 48h), counter = 0,
    # emit MAINTENANCE_STARTED {item_id, until}; then, in booking creation order, every BOOKED
    # booking of the item overlapping the window: status CANCELLED, refund = full price,
    # _record_payment(member, now, -price), emit CANCELLED {booking_id, refund, reason: 'maintenance'}
    # (no waitlist processing per cancellation)

def _is_blocked(self, item_id, start, end, now) -> bool
    # [start, end) overlaps [maintenance_start, maintenance_until); no buffer on the window

item_status(item_id) -> 'MAINTENANCE' while maintenance_start <= now < maintenance_until
pick_up(booking_id) -> ITEM_UNAVAILABLE during the window
```

Waitlist step 7 runs after the maintenance step and sees both the maintenance block (entries
inside the window stay queued) and the freed periods of the maintenance-cancelled bookings
(entries after the window can be served).

## Cross-cutting rules at this boundary
- G1_audit_log: RETURNED, MAINTENANCE_STARTED, CANCELLED(reason maintenance)..., then BOOKED(auto)/NOTIFICATION pairs.
- G2_money: maintenance refund equals the booking price (2 dp).
- G3_atomicity: counter, window, cancellations and waitlist bookings belong to the single return transaction.
