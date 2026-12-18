"""Boundary tests s04_s08: late-fee charges (S04) -> settlement and debt (S08)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import DomainError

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


def code_of(fn, *a, **kw):
    with pytest.raises(DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def _rent(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "BRONZE")
    bid = svc.book("M1", "I1", dt(2031, 5, 5, 9), dt(2031, 5, 6, 9))
    clock.set(dt(2031, 5, 5, 9))
    svc.pick_up(bid)
    return bid


def test_small_late_fee_taken_from_deposit(svc, clock):
    bid = _rent(svc, clock)
    clock.set(dt(2031, 5, 6, 9, 1))
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": D("5.00")}
    assert st.deposit_refund == D("440.00")
    assert st.debt_added == D("0.00")
    assert svc.member_status("M1").debt == D("0.00")


def test_shortfall_becomes_debt_and_can_be_paid(svc, clock):
    bid = _rent(svc, clock)
    clock.set(dt(2031, 6, 16, 9, 1))
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": D("445.50")}
    assert st.deposit_refund == D("0.00")
    assert st.debt_added == D("0.50")
    ev = [e for e in svc.events() if e.type == "RETURNED"][0]
    assert ev.data["debt_added"] == D("0.50")
    assert svc.member_status("M1").debt == D("0.50")
    assert svc.pay_debt("M1", "0.50") == D("0.00")
    ev = svc.events()[-1]
    assert ev.type == "DEBT_PAID"
    assert ev.data == {"member_id": "M1", "amount": D("0.50")}
    assert svc.member_status("M1").debt == D("0.00")


def test_rejected_pay_debt_is_atomic(svc, clock):
    bid = _rent(svc, clock)
    clock.set(dt(2031, 6, 16, 9, 1))
    svc.return_item(bid)
    n = len(svc.events())
    assert code_of(svc.pay_debt, "M1", "0.51") == "INVALID_ARGUMENT"
    assert code_of(svc.pay_debt, "M1", "0") == "INVALID_ARGUMENT"
    assert code_of(svc.pay_debt, "M1", "-1.00") == "INVALID_ARGUMENT"
    assert code_of(svc.pay_debt, "NOPE", "0.10") == "NOT_FOUND"
    assert len(svc.events()) == n
    assert svc.member_status("M1").debt == D("0.50")
    assert svc.pay_debt("M1", D("0.20")) == D("0.30")
