# Boundary tiers__waitlist (s06-tiers -> s12-waitlist)

Provider: s06-tiers (`_current_tier`, payments ledger), with s05 `_can_book_more` and core `_create_booking`.
Consumer: s12-waitlist.

## Interface

```python
@dataclass
class WaitlistEntry:      # rental/models.py
    member_id: str
    item_id: str
    start: datetime
    end: datetime

self._waitlists: dict[str, list[WaitlistEntry]]

def join_waitlist(self, member_id, item_id, start, end) -> int
    # NOT_FOUND -> INVALID_PERIOD -> INVALID_STATE (item available for the period)
    # emits WAITLIST_JOINED {member_id, item_id, position}; position is 1-based in the item's queue

def _process_waitlist(self, item_id: str, now: datetime) -> None
    # skip-if: not _is_available / not _can_book_more(member_id, now) / not _debt_ok / not _same_branch
    # serve:   _create_booking(member_id, item_id, start, end, now, auto=True)
    #          -> price at now, _record_payment(member_id, now, +price), BOOKED {..., auto: True}
    #          then NOTIFICATION {member_id, kind: 'waitlist', booking_id}

def _can_book_more(self, member_id, now) -> bool   # uses _current_tier(member_id, now) at processing time
```

An automatic booking is a normal charged booking: it enters the payments ledger at processing
time and therefore counts for the member's tier and the top_members report.

## Cross-cutting rules at this boundary
- G1_audit_log: CANCELLED (or RETURNED ...) then, per served entry, BOOKED(auto) immediately followed by NOTIFICATION.
- G2_money: auto-booking price is a 2-dp Decimal priced with the normal pricing.
- G3_atomicity: waitlist processing runs inside the triggering call's transaction.
