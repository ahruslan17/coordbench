"""Boundary tests s03_s08: held deposit (S03) -> settlement with deposit (S08)."""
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


def test_settle_function():
    assert fees.settle(D("445.00"), D("5.00")) == (D("440.00"), D("0.00"))
    assert fees.settle(D("445.00"), D("445.50")) == (D("0.00"), D("0.50"))
    assert fees.settle(D("445.00"), D("445.00")) == (D("0.00"), D("0.00"))
    assert fees.settle(D("195.00"), D("0.00")) == (D("195.00"), D("0.00"))


def _rent(svc, clock, cat, value):
    svc.add_item("I1", cat, value)
    svc.add_member("M1", "One", "BRONZE")
    bid = svc.book("M1", "I1", dt(2031, 5, 5, 9), dt(2031, 5, 6, 9))
    clock.set(dt(2031, 5, 5, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 5, 6, 9))
    return bid


def test_damage_equal_to_deposit(svc, clock):
    bid = _rent(svc, clock, "camera", "1780.00")
    st = svc.return_item(bid, damaged=True)
    assert st.charges == {"damage_fee": D("445.00")}
    assert st.deposit_refund == D("0.00")
    assert st.debt_added == D("0.00")
    assert svc.member_status("M1").debt == D("0.00")


def test_lens_deposit_covers_damage(svc, clock):
    bid = _rent(svc, clock, "lens", "100.00")
    st = svc.return_item(bid, damaged=True)
    assert st.charges == {"damage_fee": D("25.00")}
    assert st.deposit_refund == D("170.00")
    assert st.debt_added == D("0.00")
    ev = svc.events()[-1]
    assert ev.type == "RETURNED"
    assert ev.data["deposit_refund"] == D("170.00")
    assert ev.data["debt_added"] == D("0.00")
