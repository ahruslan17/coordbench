"""Boundary tests S06 -> S22 (charges covered by the deposit, shortfall to debt)."""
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


def _picked(svc, clock, value="100000.00"):
    svc.add_item("I1", "camera", value)
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 5, 14, 9), dt(2031, 5, 15, 9))
    clock.set(dt(2031, 5, 14, 9))
    svc.pick_up(bid)
    return bid


def test_partial_deposit_refund(svc, clock):
    bid = _picked(svc, clock)
    clock.set(dt(2031, 5, 15, 10, 1))
    st = svc.return_item(bid)
    assert (st.deposit_refund, st.debt_added) == (Decimal("428.50"), Decimal("0.00"))
    assert svc.member_status("M1").debt == Decimal("0.00")


def test_shortfall_becomes_debt(svc, clock):
    bid = _picked(svc, clock)
    clock.set(dt(2031, 6, 1, 10, 1))
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": Decimal("470.50")}
    assert (st.deposit_refund, st.debt_added) == (Decimal("0.00"), Decimal("30.50"))
    assert svc.member_status("M1").debt == Decimal("30.50")
    ev = [e for e in svc.events() if e.type == "RETURNED"][-1]
    assert ev.data["debt_added"] == Decimal("30.50") and ev.data["deposit_refund"] == Decimal("0.00")


def test_charges_equal_deposit(svc, clock):
    bid = _picked(svc, clock, value="2933.33")
    clock.set(dt(2031, 5, 15, 9))
    st = svc.return_item(bid, damaged=True)
    assert st.charges == {"damage_fee": Decimal("440.00")}
    assert (st.deposit_refund, st.debt_added) == (Decimal("0.00"), Decimal("0.00"))
    assert st.deposit_refund.as_tuple().exponent == -2


def test_debt_accumulates_and_pay_debt(svc, clock):
    bid = _picked(svc, clock)
    clock.set(dt(2031, 6, 1, 10, 1))
    svc.return_item(bid)
    assert svc.pay_debt("M1", "10.50") == Decimal("20.00")
    assert svc.events()[-1].type == "DEBT_PAID"
    assert svc.events()[-1].data == {"member_id": "M1", "amount": Decimal("10.50")}
