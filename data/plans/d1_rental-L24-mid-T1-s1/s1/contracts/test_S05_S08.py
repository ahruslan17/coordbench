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


def test_charges_covered_by_deposit_first():
    c = Clock(T(2036, 4, 1, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2036, 4, 12, 9), T(2036, 4, 13, 9))
    c.t = T(2036, 4, 12, 9)
    svc.pick_up(bid)
    c.t = T(2036, 4, 13, 10, 1)
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": Decimal("10.50")}
    assert st.deposit_refund == Decimal("69.50")
    assert st.debt_added == Decimal("0.00")
    ev = [e for e in svc.events() if e.type == "RETURNED"][-1]
    assert ev.data["booking_id"] == bid
    assert ev.data["deposit_refund"] == Decimal("69.50")
    assert ev.data["debt_added"] == Decimal("0.00")
