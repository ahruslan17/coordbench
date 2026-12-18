# Boundary branch_return__invoices (s11-branch-return -> s14-invoices)

Provider: s11-branch-return (final shape of `booking.charges`: ordered late_fee, branch_fee), with
s01 `booking.price_lines` and s03 late_fee.
Consumer: s14-invoices.

## Interface

```python
# provider data
Booking.price_lines: list[tuple[str, Decimal]]   # pricing order; currently [('rental', amount)]
Booking.charges: dict[str, Decimal]              # set at return; order late_fee, branch_fee; non-zero only

# consumer API
@dataclass
class InvoiceLine:
    kind: str
    amount: Decimal
@dataclass
class Invoice:
    lines: list[InvoiceLine]
    total: Decimal

def invoice(self, booking_id: str) -> Invoice
    # NOT_FOUND for unknown id; read-only, no events
    # lines = price lines, then (if RETURNED) late_fee, branch_fee; deposit and refunds never appear
    # total = sum of line amounts (2 dp)
```

## Cross-cutting rules at this boundary
- G1_audit_log: invoice records no events.
- G2_money: every line amount and the total are 2-dp Decimals; total is the sum of rounded lines.
