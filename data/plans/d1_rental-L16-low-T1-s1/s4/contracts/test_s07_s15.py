"""Boundary tests s07_s15: WRONG_BRANCH is checked before DEBT_LIMIT."""
from datetime import datetime, timezone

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


def test_branch_before_debt():
    clock = Clock(T(2034, 9, 18))
    svc = rental.RentalService(clock)
    svc.add_item("H1", "tent", "1000.00")
    svc.add_item("H2", "tent", "1000.00")
    svc.add_item("A1", "tent", "1000.00", branch_id="airport")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "H1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    clock.set(T(2034, 9, 20, 10))
    svc.return_item(bid)
    n = len(svc.events())
    assert code_of(svc.book, "M1", "A1", T(2034, 9, 22), T(2034, 9, 23)) == "WRONG_BRANCH"
    assert code_of(svc.quote, "M1", "A1", T(2034, 9, 22), T(2034, 9, 23)) == "WRONG_BRANCH"
    assert code_of(svc.book, "M1", "H2", T(2034, 9, 22), T(2034, 9, 23)) == "DEBT_LIMIT"
    assert len(svc.events()) == n
    svc.pay_debt("M1", "4.50")
    assert code_of(svc.book, "M1", "A1", T(2034, 9, 22), T(2034, 9, 23)) == "WRONG_BRANCH"
    assert svc.book("M1", "H2", T(2034, 9, 22), T(2034, 9, 23)) == "B2"
