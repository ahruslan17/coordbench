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


def test_late_fee_is_revenue_of_return_month_and_deposit_is_not():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("A", "camera", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "A", T(2036, 1, 30, 9), T(2036, 1, 31, 9))
    assert svc.booking(bid).price == Decimal("56.75")
    c.t = T(2036, 1, 30, 9)
    svc.pick_up(bid)
    c.t = T(2036, 2, 2, 17)
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": Decimal("21.00")}
    assert svc.report("revenue", (2036, 1)) == {"camera": Decimal("56.75")}
    assert svc.report("revenue", (2036, 2)) == {"camera": Decimal("21.00")}
