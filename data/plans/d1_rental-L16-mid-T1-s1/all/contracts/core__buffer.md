# Boundary core__buffer (s01-core-seasonal -> s09-buffer)

Provider: s01-core-seasonal (availability core used by book, quote and later reschedule / waitlist).
Consumer: s09-buffer.

## Interface

```python
BUFFER = timedelta(hours=1)

def _occupied_interval(self, booking: Booking, now: datetime) -> tuple[datetime, datetime | None]
    # BOOKED, or PICKED_UP with now < end : (start, end + BUFFER)
    # PICKED_UP with now >= end (overdue)  : (start, None)   # None = +infinity
    # only active bookings (BOOKED, PICKED_UP) occupy

def _is_available(self, item_id, start, end, now, ignore_booking_id=None) -> bool
    # conflict with an occupied (os, oe) iff start < oe (oe None = inf) and os < end + BUFFER
    # also False if self._is_blocked(item_id, start, end, now)   (no buffer on blocks)
```

Observable: ITEM_UNAVAILABLE from book/quote (and reschedule, join_waitlist semantics later).

## Cross-cutting rules at this boundary
- G1_audit_log: ITEM_UNAVAILABLE records no event.
- G3_atomicity: a rejected booking creates nothing and consumes no booking id.
