"""Boundary tests s05_s06: late fee capped at the item value."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental


def T(y, mo, d, h=9, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


def run(value, late):
    clock = Clock(T(2034, 9, 18))
    svc = rental.RentalService(clock)
    svc.add_item("I1", "tent", value)
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    clock.set(T(2034, 9, 20) + late)
    return svc, svc.return_item(bid)


def test_fee_above_value_is_capped():
    svc, st = run("50.00", timedelta(days=6))
    assert st.charges == {"late_fee": Decimal("50.00")}
    assert st.debt_added == Decimal("50.00")
    assert svc.member_status("M1").debt == Decimal("50.00")
    assert svc.events()[-1].data["charges"] == {"late_fee": Decimal("50.00")}


def test_fee_below_value_unchanged():
    _, st = run("50.00", timedelta(days=4))
    assert st.charges == {"late_fee": Decimal("27.50")}


def test_fee_equal_to_value():
    _, st = run(Decimal("13.50"), timedelta(days=3))
    assert st.charges["late_fee"] == Decimal("13.50")
    assert st.charges["late_fee"].as_tuple().exponent == -2


def test_large_cap_example():
    _, st = run("1000.00", timedelta(days=59, minutes=1))
    assert st.charges["late_fee"] == Decimal("1000.00")
    _, st = run("1000.00", timedelta(days=58, minutes=1))
    assert st.charges["late_fee"] == Decimal("986.50")
