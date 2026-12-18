from datetime import datetime, timezone
from decimal import Decimal

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_invoice_ends_with_charges_in_order():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", T(2036, 1, 15, 9), T(2036, 1, 16, 9))
    c.t = T(2036, 1, 15, 9)
    svc.pick_up(bid)
    assert [l.kind for l in svc.invoice(bid).lines] == ["rental", "tier_discount"]
    c.t = T(2036, 1, 18, 17)
    svc.return_item(bid, branch_id="university")
    inv = svc.invoice(bid)
    assert [(l.kind, l.amount) for l in inv.lines][-2:] == [("late_fee", Decimal("21.00")), ("branch_fee", Decimal("12.50"))]
    assert inv.total == Decimal("90.25")
    assert "deposit" not in [l.kind for l in inv.lines]
