"""Boundary tests S01 -> S11 (cancellation refunds)."""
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


@pytest.mark.parametrize("now, refund", [
    (dt(2031, 5, 1, 9), "72.34"),     # exactly 72 h
    (dt(2031, 5, 1, 9, 1), "36.17"),  # just under 72 h
    (dt(2031, 5, 3, 21), "36.17"),    # exactly 12 h
    (dt(2031, 5, 3, 22), "0.00"),     # 11 h
])
def test_refund_by_notice(svc, clock, now, refund):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 5, 4, 9), dt(2031, 5, 6, 9))
    assert svc.booking(bid).price == Decimal("72.34")
    clock.set(now)
    r = svc.cancel(bid)
    assert r == Decimal(refund) and r.as_tuple().exponent == -2
    ev = svc.events()[-1]
    assert ev.type == "CANCELLED"
    assert ev.data == {"booking_id": bid, "refund": Decimal(refund), "reason": "member"}


def test_cancel_errors(svc, clock):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 5, 4, 9), dt(2031, 5, 6, 9))
    svc.cancel(bid)
    n = len(svc.events())
    assert code_of(svc.cancel, bid) == "INVALID_STATE"
    assert code_of(svc.cancel, "B99") == "NOT_FOUND"
    assert len(svc.events()) == n
