"""Boundary tests S01 -> S04 (tier discount)."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental

UTC = timezone.utc


def dt(*a):
    return datetime(*a, tzinfo=UTC)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return Clock(dt(2031, 2, 13, 9))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


@pytest.mark.parametrize("tier, price", [
    ("BRONZE", "68.90"),
    ("SILVER", "65.46"),
    ("GOLD", "63.39"),
])
def test_tier_discount_weekdays(svc, tier, price):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", tier)
    assert svc.quote("M1", "I1", dt(2031, 2, 25, 9), dt(2031, 2, 27, 9)) == Decimal(price)


def test_tier_discount_on_weekend_gross(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_item("I2", "lens", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    assert svc.quote("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 16, 9)) == Decimal("34.86")
    assert svc.quote("M1", "I2", dt(2031, 2, 15, 9), dt(2031, 2, 17, 9)) == Decimal("113.85")


def test_booked_price_equals_quote(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    q = svc.quote("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 17, 9))
    bid = svc.book("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 17, 9))
    assert svc.booking(bid).price == q == Decimal("69.73")
