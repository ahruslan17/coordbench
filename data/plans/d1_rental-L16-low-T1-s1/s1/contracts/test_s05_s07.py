"""Boundary tests s05_s07: debt from late fees and the strict 0.00 limit."""
from datetime import datetime, timezone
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


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_cent_blocks_zero_allows():
    clock = Clock(T(2034, 9, 18))
    svc = rental.RentalService(clock)
    svc.add_item("I1", "tent", "1000.00")
    svc.add_item("X", "tent", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    clock.set(T(2034, 9, 21, 9, 1))  # 2 days + 1 minute late -> 3 days -> 13.50
    st = svc.return_item(bid)
    assert st.debt_added == Decimal("13.50")
    assert code_of(svc.book, "M1", "X", T(2034, 9, 22), T(2034, 9, 23)) == "DEBT_LIMIT"
    assert svc.pay_debt("M1", Decimal("13.49")) == Decimal("0.01")
    assert code_of(svc.quote, "M1", "X", T(2034, 9, 22), T(2034, 9, 23)) == "DEBT_LIMIT"
    assert code_of(svc.pay_debt, "M1", Decimal("0.02")) == "INVALID_ARGUMENT"
    assert svc.pay_debt("M1", Decimal("0.01")) == Decimal("0.00")
    assert svc.member_status("M1").debt == Decimal("0.00")
    assert svc.book("M1", "X", T(2034, 9, 22), T(2034, 9, 23)) == "B2"


def test_on_time_return_does_not_block():
    clock = Clock(T(2034, 9, 18))
    svc = rental.RentalService(clock)
    svc.add_item("I1", "tent", "1000.00")
    svc.add_item("X", "tent", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    clock.set(T(2034, 9, 20))
    svc.return_item(bid)
    svc.book("M1", "X", T(2034, 9, 22), T(2034, 9, 23))
