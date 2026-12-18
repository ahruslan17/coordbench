"""Boundary tests s07_s13: capped return charges (S07) -> revenue (S13)."""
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


def test_late_fee_is_revenue_in_return_month(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "BRONZE")
    bid = svc.book("M1", "I1", dt(2031, 3, 16, 9), dt(2031, 3, 17, 9))
    clock.set(dt(2031, 3, 16, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 3, 19, 9, 1))
    svc.return_item(bid)
    assert svc.report("revenue", (2031, 2)) == {"camera": D("48.25")}
    assert svc.report("revenue", (2031, 3)) == {"camera": D("15.00")}


def test_capped_charges_are_revenue(svc, clock):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "BRONZE")
    bid = svc.book("M1", "I1", dt(2031, 4, 15, 9), dt(2031, 4, 16, 9))
    clock.set(dt(2031, 4, 15, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 6, 23, 9, 1))
    svc.return_item(bid, damaged=True)
    assert svc.report("revenue", (2031, 6)) == {"camera": D("1000.00")}
    assert svc.report("revenue", (2031, 4)) == {"camera": D("0.00")}
