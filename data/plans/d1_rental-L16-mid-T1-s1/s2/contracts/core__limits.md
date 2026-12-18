# Boundary core__limits (s01-core-seasonal -> s05-limits)

Provider: s01-core-seasonal (`_validate_booking` pipeline, `_current_tier` hook, member_status).
Consumer: s05-limits.

## Interface

```python
TIER_LIMITS = {'BRONZE': 2, 'SILVER': 4, 'GOLD': 6}

def _limit_for(self, tier: str) -> int
def _active_count(self, member_id: str) -> int            # BOOKED + PICKED_UP
def _check_limit(self, member: Member, now: datetime) -> None   # step 5 -> DomainError('LIMIT_EXCEEDED')
def _can_book_more(self, member_id: str, now: datetime) -> bool # used by waitlist (s12)
def _current_tier(self, member_id: str, now: datetime) -> str   # s01: base tier; s06: payment-based
```

Check order inside `_validate_booking` (first failure wins):
NOT_FOUND -> INVALID_PERIOD -> WRONG_BRANCH -> DEBT_LIMIT -> LIMIT_EXCEEDED -> ITEM_UNAVAILABLE.
`quote` runs the same checks. `member_status(member_id).active_bookings == _active_count(member_id)`.

## Cross-cutting rules at this boundary
- G1_audit_log: a rejected book/quote records no event.
- G3_atomicity: a rejected book creates no booking and does not consume a booking id (next id stays contiguous).
