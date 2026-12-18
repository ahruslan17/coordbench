"""Boundary tests s05_s09: grace period (S05) -> recalculated tier at return (S09)."""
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


def test_earned_gold_gets_gold_grace(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "BRONZE")
    bid = svc.book("M1", "I1", dt(2031, 2, 5, 9), dt(2031, 3, 1, 9))  # 868.50 -> GOLD
    clock.set(dt(2031, 2, 5, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 3, 1, 20, 0))  # 11 h after end
    assert svc.member_status("M1").tier == "GOLD"
    assert svc.return_item(bid).charges == {}


def test_bronze_without_payments_has_no_grace(svc, clock):
    svc.add_item("I2", "camera", "100000.00")
    svc.add_member("M2", "Two", "BRONZE")
    bid = svc.book("M2", "I2", dt(2031, 2, 5, 9), dt(2031, 2, 6, 9))
    clock.set(dt(2031, 2, 5, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 6, 20, 0))
    assert svc.return_item(bid).charges == {"late_fee": D("5.00")}
