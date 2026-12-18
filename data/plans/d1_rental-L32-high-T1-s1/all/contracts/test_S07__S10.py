"""Boundary tests S07 -> S10 (late fee capped at item value)."""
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


def test_late_fee_capped_at_value(svc, clock):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 4, 24, 9), dt(2031, 4, 25, 9))
    clock.set(dt(2031, 4, 24, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 5, 29, 10, 1))   # 35 late days
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": Decimal("1000.00")}


def test_small_value_late_fee_cap(svc, clock):
    svc.add_item("I1", "camera", "50.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 3, 25, 9), dt(2031, 3, 26, 9))
    clock.set(dt(2031, 3, 25, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 3, 30, 10, 1))   # 5 late days, uncapped 76.50
    assert svc.return_item(bid).charges == {"late_fee": Decimal("50.00")}


def test_uncapped_late_fee_below_value(svc, clock):
    svc.add_item("I1", "camera", "50.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 3, 25, 9), dt(2031, 3, 26, 9))
    clock.set(dt(2031, 3, 25, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 3, 28, 10, 1))   # 3 late days = 34.50
    assert svc.return_item(bid).charges == {"late_fee": Decimal("34.50")}
