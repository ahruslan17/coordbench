"""Boundary tests s06_s07: damage fee (S06) -> fee cap (S07)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import fees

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


def test_cap_reduces_late_first_then_damage():
    assert fees.cap_fines(D("756.00"), D("250.00"), D("1000.00")) == (D("750.00"), D("250.00"))
    assert fees.cap_fines(D("50.00"), D("250.00"), D("200.00")) == (D("0.00"), D("200.00"))
    assert fees.cap_fines(D("0.00"), D("250.00"), D("1000.00")) == (D("0.00"), D("250.00"))


def _rent(svc, clock, value):
    svc.add_item("I1", "camera", value)
    svc.add_member("M1", "One", "BRONZE")
    bid = svc.book("M1", "I1", dt(2031, 4, 15, 9), dt(2031, 4, 16, 9))
    clock.set(dt(2031, 4, 15, 9))
    svc.pick_up(bid)
    return bid


def test_late_and_damage_capped(svc, clock):
    bid = _rent(svc, clock, "1000.00")
    clock.set(dt(2031, 6, 23, 9, 1))
    st = svc.return_item(bid, damaged=True)
    assert st.charges == {"late_fee": D("750.00"), "damage_fee": D("250.00")}
    assert svc.item_status("I1") == "REPAIR"


def test_small_value_item_capped(svc, clock):
    bid = _rent(svc, clock, "100.00")
    clock.set(dt(2031, 5, 10, 9, 1))  # 25 late days: uncapped 250.00 + damage 25.00
    st = svc.return_item(bid, damaged=True)
    assert st.charges == {"late_fee": D("75.00"), "damage_fee": D("25.00")}
