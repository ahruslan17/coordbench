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


def test_refund_is_negative_revenue_in_refund_month():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("A", "camera", "1000.00")
    svc.add_item("B", "drone", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "A", T(2036, 4, 2, 9), T(2036, 4, 3, 9))
    c.t = T(2036, 2, 10, 9)
    assert svc.cancel(bid) == Decimal("47.45")
    n = len(svc.events())
    jan = svc.report("revenue", (2036, 1))
    feb = svc.report("revenue", (2036, 2))
    assert jan == {"camera": Decimal("47.45"), "drone": Decimal("0.00")}
    assert feb["camera"] == Decimal("-47.45")
    assert feb["camera"].as_tuple().exponent == -2
    assert len(svc.events()) == n
