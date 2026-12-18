# Boundary tiers__top_members (s06-tiers -> s16-top-members)

Provider: s06-tiers (payments ledger: `self._payments`, `_payments_sum`).
Consumer: s16-top-members (registers 'top_members' in the `report()` dispatcher of s15).

## Interface

```python
@dataclass
class Payment:
    member_id: str
    at: datetime
    amount: Decimal       # signed 2 dp: +price (book, auto-book), -refund (member / maintenance cancel),
                          # +pay_debt, +/- reschedule delta

def _payments_sum(self, member_id, lo, hi, *, lo_inclusive: bool, hi_inclusive: bool) -> Decimal

def report(self, kind='top_members', period=(from_, to)) -> list[tuple[str, Decimal]]
    # per member: _payments_sum(member_id, from_, to, lo_inclusive=True, hi_inclusive=False)
    # drop amount == 0.00; sort by (-amount, member_id); first 3
```

Tier window is (now-120d, now]; the report window is [from_, to). Both read the same ledger.

## Cross-cutting rules at this boundary
- G1_audit_log: report records no events.
- G2_money: amounts are sums of already rounded 2-dp ledger values, exponent -2.
