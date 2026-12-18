# Boundary debt_limit__waitlist (s07-debt-limit -> s12-waitlist)

Provider: s07-debt-limit (`DEBT_LIMIT`, `_debt_ok`).
Consumer: s12-waitlist (skips members whose debt is above the limit).

## Interface

```python
DEBT_LIMIT = Decimal('50.00')
def _debt_ok(self, member_id: str) -> bool      # member.debt <= 50.00

def join_waitlist(self, member_id, item_id, start, end) -> int
    # debt is NOT checked at join time
def _process_waitlist(self, item_id, now) -> None
    # an entry whose member has debt > 50.00 is skipped and stays in the queue;
    # it can be served by a later processing of the same item once the debt is <= 50.00
```

Processing happens only on cancel of a booking of the item and on return of the item
(not on pay_debt).

## Cross-cutting rules at this boundary
- G1_audit_log: a skipped entry produces no event.
- G3_atomicity: skipping never raises; the triggering call still succeeds.
