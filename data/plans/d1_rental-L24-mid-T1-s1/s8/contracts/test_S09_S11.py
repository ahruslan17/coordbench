from datetime import datetime, timezone

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_full_refund_removes_earned_tier():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2036, 1, 17, 9), T(2036, 1, 30, 9))
    price = svc.booking(bid).price
    assert svc.member_status("M1").tier == "GOLD"
    assert svc.cancel(bid) == price
    assert svc.member_status("M1").tier == "BRONZE"


def test_base_tier_is_floor_after_refund():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "SILVER")
    bid = svc.book("M1", "I1", T(2036, 1, 17, 9), T(2036, 2, 1, 9))
    assert svc.member_status("M1").tier == "GOLD"
    svc.cancel(bid)
    assert svc.member_status("M1").tier == "SILVER"
