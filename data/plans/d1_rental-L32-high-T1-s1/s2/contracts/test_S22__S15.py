"""Boundary tests S22 -> S15 (debt from settlement -> DEBT_LIMIT)."""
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


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def _indebted(svc, clock):
    svc.add_item("I1", "camera", "9733.33")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 15, 9))
    st = svc.return_item(bid, damaged=True)
    assert st.debt_added == Decimal("1020.00")
    svc.add_item("X", "camera", "100000.00")


def test_debt_limit_strict(svc, clock):
    _indebted(svc, clock)
    n = len(svc.events())
    assert code_of(svc.book, "M1", "X", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == "DEBT_LIMIT"
    assert code_of(svc.quote, "M1", "X", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == "DEBT_LIMIT"
    assert len(svc.events()) == n
    assert svc.pay_debt("M1", Decimal("999.99")) == Decimal("20.01")
    assert code_of(svc.book, "M1", "X", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == "DEBT_LIMIT"
    assert svc.pay_debt("M1", "0.01") == Decimal("20.00")
    svc.book("M1", "X", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9))
    assert svc.member_status("M1").debt == Decimal("20.00")


def test_debt_limit_check_order(svc, clock):
    _indebted(svc, clock)
    # INVALID_PERIOD and PROMO_INVALID come first
    assert code_of(svc.book, "M1", "X", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9)) == "INVALID_PERIOD"
    assert code_of(svc.book, "M1", "X", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9), promo_code="NOPE") == "PROMO_INVALID"
    svc.add_member("M2", "Two", "GOLD")
    svc.book("M2", "X", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9))
    # DEBT_LIMIT comes before ITEM_UNAVAILABLE
    assert code_of(svc.book, "M1", "X", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == "DEBT_LIMIT"


def test_pay_debt_errors(svc, clock):
    _indebted(svc, clock)
    n = len(svc.events())
    assert code_of(svc.pay_debt, "MX", "1.00") == "NOT_FOUND"
    assert code_of(svc.pay_debt, "M1", "0") == "INVALID_ARGUMENT"
    assert code_of(svc.pay_debt, "M1", "-5.00") == "INVALID_ARGUMENT"
    assert code_of(svc.pay_debt, "M1", "1020.01") == "INVALID_ARGUMENT"
    assert code_of(svc.pay_debt, "M1", 5.0) == "INVALID_ARGUMENT"
    assert len(svc.events()) == n
    assert svc.member_status("M1").debt == Decimal("1020.00")
