"""Boundary tests s04_s05: late fees (S04) -> grace period (S05)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import fees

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
    return Clock(dt(2031, 2, 4, 9, 0))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def test_grace_periods():
    assert fees.grace_period("BRONZE") == timedelta(0)
    assert fees.grace_period("SILVER") == timedelta(hours=2)
    assert fees.grace_period("GOLD") == timedelta(hours=12)


def test_late_days_with_grace():
    end = dt(2031, 3, 27, 9)
    g = fees.grace_period("SILVER")
    assert fees.late_days(end, end + timedelta(hours=2), g) == 0
    assert fees.late_days(end, end + timedelta(hours=2, minutes=1), g) == 1


def _rent(svc, clock, tier):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", tier)
    bid = svc.book("M1", "I1", dt(2031, 3, 26, 9), dt(2031, 3, 27, 9))
    clock.set(dt(2031, 3, 26, 9))
    svc.pick_up(bid)
    return bid


@pytest.mark.parametrize("tier,ret,charges", [
    ("SILVER", (2031, 3, 27, 11, 0), {}),
    ("SILVER", (2031, 3, 27, 11, 1), {"late_fee": Decimal("5.00")}),
    ("SILVER", (2031, 3, 28, 11, 1), {"late_fee": Decimal("10.00")}),
    ("GOLD", (2031, 3, 27, 21, 0), {}),
    ("GOLD", (2031, 3, 27, 21, 1), {"late_fee": Decimal("5.00")}),
    ("BRONZE", (2031, 3, 27, 9, 0), {}),
    ("BRONZE", (2031, 3, 27, 9, 1), {"late_fee": Decimal("5.00")}),
])
def test_grace_applied_at_return(svc, clock, tier, ret, charges):
    bid = _rent(svc, clock, tier)
    clock.set(dt(*ret))
    assert svc.return_item(bid).charges == charges
