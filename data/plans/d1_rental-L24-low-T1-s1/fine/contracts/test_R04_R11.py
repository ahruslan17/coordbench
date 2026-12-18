"""Boundary R04 -> R11: tier earned from payments changes the tier discount."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental


def U(*a):
    return datetime(*a, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


@pytest.fixture
def env():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "100000.00")
    s.add_item("I2", "city_bike", "100000.00")
    s.add_member("M1", "One", "BRONZE")
    return s, c


def test_own_price_uses_tier_before_payment_then_gold(env):
    s, c = env
    assert s.quote("M1", "I1", U(2033, 2, 12, 9), U(2033, 6, 2, 9)) == Decimal("853.13")
    bid = s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 6, 2, 9))
    assert s.booking(bid).price == Decimal("853.13")
    assert s.member_status("M1").tier == "GOLD"
    assert s.quote("M1", "I2", U(2033, 2, 23, 9), U(2033, 2, 25, 9)) == Decimal("18.67")


def test_window_is_half_open(env):
    s, c = env
    s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 6, 2, 9))
    c.t = U(2033, 4, 12, 8, 59)
    assert s.member_status("M1").tier == "GOLD"
    c.t = U(2033, 4, 12, 9)
    assert s.member_status("M1").tier == "BRONZE"


def test_refund_lowers_tier(env):
    s, c = env
    bid = s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 6, 2, 9))
    assert s.cancel(bid) == Decimal("426.56")  # notice 24h -> 50%
    assert s.member_status("M1").tier == "SILVER"  # 853.13 - 426.56 = 426.57
    assert s.quote("M1", "I2", U(2033, 2, 23, 9), U(2033, 2, 25, 9)) == Decimal("19.30")


def test_base_tier_is_floor():
    s = rental.RentalService(Clock(U(2033, 2, 11, 9)))
    s.add_member("S", "Silver", "SILVER")
    assert s.member_status("S").tier == "SILVER"
