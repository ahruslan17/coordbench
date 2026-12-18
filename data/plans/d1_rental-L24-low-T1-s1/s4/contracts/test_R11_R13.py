"""Boundary R11 -> R13: reschedule prices with the current tier and records the delta."""
from datetime import datetime, timezone
from decimal import Decimal

import rental


def U(*a):
    return datetime(*a, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def make():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "100000.00")
    return s, c


def test_spec_deltas_gold():
    s, c = make()
    s.add_member("G", "Gold", "GOLD")
    bid = s.book("G", "I1", U(2033, 2, 13, 9), U(2033, 2, 14, 9))
    assert s.booking(bid).price == Decimal("11.22")
    d = s.reschedule(bid, U(2033, 2, 16, 9), U(2033, 2, 20, 9))
    assert d == Decimal("25.06") and d.as_tuple().exponent == -2
    assert s.booking(bid).price == Decimal("36.28")
    assert s.reschedule(bid, U(2033, 2, 13, 9), U(2033, 2, 14, 9)) == Decimal("-25.06")


def test_earned_tier_used_and_negative_delta_refunded():
    s, c = make()
    s.add_member("M1", "One", "BRONZE")
    bid = s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 6, 2, 9))  # 853.13 -> GOLD
    assert s.member_status("M1").tier == "GOLD"
    d = s.reschedule(bid, U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    assert s.booking(bid).price == Decimal("11.22")  # GOLD price at now
    assert d == Decimal("-841.91")
    assert s.member_status("M1").tier == "BRONZE"  # payments now 11.22
