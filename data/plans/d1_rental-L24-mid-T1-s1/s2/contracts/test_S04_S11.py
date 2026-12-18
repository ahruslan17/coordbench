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


def test_price_uses_tier_before_charge_and_next_quote_uses_new_tier():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_item("I2", "camera", "1000.00")
    svc.add_member("M1", "One")
    assert svc.quote("M1", "I2", T(2036, 1, 29, 9), T(2036, 1, 30, 9)) == Decimal("61.68")
    bid = svc.book("M1", "I1", T(2036, 1, 14, 9), T(2036, 1, 27, 9))
    assert svc.booking(bid).price == Decimal("720.93")
    assert svc.member_status("M1").tier == "GOLD"
    assert svc.quote("M1", "I2", T(2036, 1, 29, 9), T(2036, 1, 30, 9)) == Decimal("56.75")


def test_window_is_half_open_on_the_left():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    svc.book("M1", "I1", T(2036, 1, 14, 9), T(2036, 1, 27, 9))
    c.t = T(2036, 4, 12, 8, 59)
    assert svc.member_status("M1").tier == "GOLD"
    c.t = T(2036, 4, 12, 9, 0)
    assert svc.member_status("M1").tier == "BRONZE"
