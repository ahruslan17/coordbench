"""Boundary tests s02_s09: tier discount (S02) -> recalculated tier (S09)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental

UTC = timezone.utc
D = Decimal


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
    return Clock(dt(2031, 2, 4, 9, 0))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def test_earned_tier_discounts_next_booking_not_itself(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_item("I2", "camera", "100000.00")
    svc.add_member("M1", "One", "BRONZE")
    b1 = svc.book("M1", "I1", dt(2031, 2, 5, 9), dt(2031, 3, 1, 9))
    assert svc.booking(b1).price == D("868.50")  # BRONZE at creation, no tier discount
    assert svc.quote("M1", "I2", dt(2031, 2, 16, 9), dt(2031, 2, 18, 9)) == D("88.78")
    b2 = svc.book("M1", "I2", dt(2031, 2, 16, 9), dt(2031, 2, 18, 9))
    assert svc.booking(b2).price == D("88.78")


def test_discount_disappears_after_window(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_item("I2", "camera", "100000.00")
    svc.add_member("M1", "One", "BRONZE")
    svc.book("M1", "I1", dt(2031, 2, 5, 9), dt(2031, 3, 1, 9))
    clock.set(dt(2031, 4, 5, 8, 59))
    assert svc.quote("M1", "I2", dt(2031, 4, 10, 9), dt(2031, 4, 12, 9)) == D("88.78")
    clock.set(dt(2031, 4, 5, 9, 0))
    assert svc.quote("M1", "I2", dt(2031, 4, 10, 9), dt(2031, 4, 12, 9)) == D("96.50")
