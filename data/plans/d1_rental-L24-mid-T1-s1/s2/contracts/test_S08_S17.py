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


def test_late_and_branch_fee_exceed_deposit():
    c = Clock(T(2036, 4, 1, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2036, 4, 12, 9), T(2036, 4, 13, 9))
    c.t = T(2036, 4, 12, 9)
    svc.pick_up(bid)
    c.t = T(2036, 4, 18, 10, 1)
    st = svc.return_item(bid, branch_id="central")
    assert list(st.charges.items()) == [("late_fee", Decimal("95.00")), ("branch_fee", Decimal("12.50"))]
    assert st.deposit_refund == Decimal("0.00")
    assert st.debt_added == Decimal("27.50")
    assert svc.member_status("M1").debt == Decimal("27.50")
