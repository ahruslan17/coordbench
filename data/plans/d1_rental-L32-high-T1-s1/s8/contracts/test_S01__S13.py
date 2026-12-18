"""Boundary tests S01 -> S13 (tier recalculation from the ledger)."""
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


def test_gold_earned_and_window(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_item("I2", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 4, 6, 9))
    assert svc.booking(bid).price == Decimal("1356.47")
    assert svc.member_status("M1").tier == "GOLD"
    # the earned tier is used for pricing
    assert svc.quote("M1", "I2", dt(2031, 2, 25, 9), dt(2031, 2, 27, 9)) == Decimal("63.39")
    clock.set(dt(2031, 5, 14, 8, 59))
    assert svc.member_status("M1").tier == "GOLD"
    clock.set(dt(2031, 5, 14, 9))
    assert svc.member_status("M1").tier == "BRONZE"


def test_silver_threshold(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 3, 5, 9), dt(2031, 3, 19, 9))
    assert svc.booking(bid).price == Decimal("372.06")
    assert svc.member_status("M1").tier == "SILVER"


def test_refund_reduces_payments(svc, clock):
    clock.set(dt(2031, 2, 1, 9))
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 4, 6, 9))
    assert svc.member_status("M1").tier == "GOLD"
    assert svc.cancel(bid) == Decimal("1356.47")
    assert svc.member_status("M1").tier == "BRONZE"


def test_base_tier_is_floor(svc):
    svc.add_member("M1", "One", "SILVER")
    svc.add_member("M2", "Two", "GOLD")
    assert svc.member_status("M1").tier == "SILVER"
    assert svc.member_status("M2").tier == "GOLD"
