# Boundary limits__tiers (s05-limits -> s06-tiers)

Provider: s05-limits (`_check_limit`, `_can_book_more`, `TIER_LIMITS`), which obtain the tier only via `_current_tier`.
Consumer: s06-tiers (replaces `_current_tier` with the payment-based tier).

## Interface

```python
def _current_tier(self, member_id: str, now: datetime) -> str
    # 'BRONZE' | 'SILVER' | 'GOLD'
    # = max(base_tier, earned_tier(sum of payments with now - 120 days < at <= now))
    # recomputed on each call, never cached
def _check_limit(self, member: Member, now: datetime) -> None
    # LIMIT_EXCEEDED if _active_count(member_id) >= TIER_LIMITS[_current_tier(member_id, now)]
def _can_book_more(self, member_id: str, now: datetime) -> bool
```

Consequences: an earned tier raises the concurrent limit immediately; when payments leave the
window the limit drops again (active bookings are not cancelled, new bookings are rejected).
`member_status(member_id).tier` shows the same value the limit check uses.

## Cross-cutting rules at this boundary
- G3_atomicity: a LIMIT_EXCEEDED rejection records no payment and does not change the tier.
