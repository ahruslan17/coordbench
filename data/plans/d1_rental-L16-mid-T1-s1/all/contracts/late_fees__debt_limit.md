# Boundary late_fees__debt_limit (s03-late-fees -> s07-debt-limit)

Provider: s03-late-fees (return charges that become member debt; core pay_debt from s01).
Consumer: s07-debt-limit.

## Interface

```python
DEBT_LIMIT = Decimal('50.00')

def _debt_ok(self, member_id: str) -> bool        # member.debt <= DEBT_LIMIT  (50.00 ok, 50.01 blocked)
def _check_debt(self, member: Member) -> None      # step 4 of _validate_booking -> DomainError('DEBT_LIMIT')

# used from the provider side
return_item(...) -> Settlement      # debt_added == sum(charges); member.debt += debt_added
pay_debt(member_id, amount) -> Decimal   # NOT_FOUND; amount <= 0 or > debt -> INVALID_ARGUMENT; returns remaining debt
member_status(member_id).debt -> Decimal (2 dp)
```

Check order in book/quote: NOT_FOUND -> INVALID_PERIOD -> WRONG_BRANCH -> DEBT_LIMIT -> LIMIT_EXCEEDED -> ITEM_UNAVAILABLE.
The debt check is not applied to pick_up, cancel, reschedule or pay_debt.

## Cross-cutting rules at this boundary
- G1_audit_log: DEBT_LIMIT rejections record no event; pay_debt records DEBT_PAID {member_id, amount}.
- G2_money: debt and pay_debt results are 2-dp Decimals.
- G3_atomicity: a rejected pay_debt or book leaves debt unchanged.
