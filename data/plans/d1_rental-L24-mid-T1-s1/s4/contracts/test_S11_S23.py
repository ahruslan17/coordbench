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


def test_top_members_uses_payments_with_half_open_window():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    for i in ("I1", "I2", "I3"):
        svc.add_item(i, "camera", "1000.00")
    for m in ("M1", "M2", "M3"):
        svc.add_member(m, m, "GOLD")
    svc.book("M1", "I1", T(2036, 1, 15, 9), T(2036, 1, 16, 9))
    b3 = svc.book("M3", "I3", T(2036, 1, 18, 9), T(2036, 1, 19, 9))
    assert svc.cancel(b3) == svc.booking(b3).price
    c.t = T(2036, 1, 14, 9)
    svc.book("M2", "I2", T(2036, 1, 15, 9), T(2036, 1, 16, 9))
    rep = svc.report("top_members", (T(2036, 1, 13, 9), T(2036, 1, 14, 9)))
    assert rep == [("M1", Decimal("56.75"))]
    rep2 = svc.report("top_members", (T(2036, 1, 13, 9), T(2036, 1, 14, 9, 1)))
    assert rep2 == [("M1", Decimal("56.75")), ("M2", Decimal("56.75"))]
