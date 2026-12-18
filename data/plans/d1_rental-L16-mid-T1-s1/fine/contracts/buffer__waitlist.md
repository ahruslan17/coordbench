# Boundary buffer__waitlist (s09-buffer -> s12-waitlist)

Provider: s09-buffer (`_is_available` with the 1 h buffer after occupied ends and after the candidate end).
Consumer: s12-waitlist (join_waitlist availability test and processing availability test).

## Interface

```python
BUFFER = timedelta(hours=1)
def _is_available(self, item_id, start, end, now, ignore_booking_id=None) -> bool

def join_waitlist(self, member_id, item_id, start, end) -> int
    # INVALID_STATE iff _is_available(item_id, start, end, now) is True
def _process_waitlist(self, item_id, now) -> None
    # each entry is tested with _is_available against the CURRENT bookings,
    # including automatic bookings created earlier in the same pass
```

A period that only collides with a booking's 1 h buffer counts as unavailable, so joining the
waitlist for it is allowed, and processing does not serve it while the collision remains.

## Cross-cutting rules at this boundary
- G1_audit_log: INVALID_STATE on join records no event; positions count only successful joins.
- G3_atomicity: a rejected join leaves the queue unchanged.
