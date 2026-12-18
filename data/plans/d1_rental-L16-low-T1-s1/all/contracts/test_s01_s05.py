"""Boundary tests s01_s05: late fee computed in the return flow and added to debt."""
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


@pytest.fixture
def clock():
    return Clock(T(2034, 9, 18))


@pytest.fixture
def svc(clock):
    s = rental.RentalService(clock)
    s.add_item("I1", "tent", "100000.00")
    s.add_item("I2", "kayak", "100000.00")
    s.add_member("M1", "One")
    return s


def picked(svc, clock, item="I1"):
    bid = svc.book("M1", item, T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    return bid


@pytest.mark.parametrize("late,fee", [
    (timedelta(minutes=1), "4.50"),
    (timedelta(hours=48), "9.00"),
    (timedelta(days=4, minutes=1), "41.50"),
    (timedelta(days=6), "59.00"),
])
def test_late_fee_brackets(svc, clock, late, fee):
    bid = picked(svc, clock)
    clock.set(T(2034, 9, 20) + late)
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": Decimal(fee)}
    assert st.debt_added == Decimal(fee)
    assert svc.member_status("M1").debt == Decimal(fee)
    ev = svc.events()[-1]
    assert ev.type == "RETURNED"
    assert ev.data["charges"] == {"late_fee": Decimal(fee)}
    assert ev.data["debt_added"] == Decimal(fee)
    assert st.charges["late_fee"].as_tuple().exponent == -2


def test_on_time_has_no_charges(svc, clock):
    bid = picked(svc, clock)
    clock.set(T(2034, 9, 20))
    st = svc.return_item(bid)
    assert st.charges == {}
    assert st.debt_added == Decimal("0.00")


def test_debt_accumulates(svc, clock):
    b1 = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    b2 = svc.book("M1", "I2", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(b1)
    svc.pick_up(b2)
    clock.set(T(2034, 9, 20, 9, 1))
    svc.return_item(b1)
    svc.return_item(b2)
    assert svc.member_status("M1").debt == Decimal("9.00")
    assert svc.pay_debt("M1", "9.00") == Decimal("0.00")
