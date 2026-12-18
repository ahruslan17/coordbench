"""Boundary tests S11 -> S23 (cancellation refunds issue credit notes)."""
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
    svc = rental.RentalService(clock)
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One")
    return svc


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


@pytest.mark.parametrize("now, amount", [
    (dt(2031, 2, 20, 9), "-72.34"),
    (dt(2031, 2, 22, 21), "-36.17"),
])
def test_credit_note_for_refund(svc, clock, now, amount):
    clock.set(now)
    bid = svc.book("M1", "I1", dt(2031, 2, 23, 9), dt(2031, 2, 25, 9))
    assert svc.credit_notes(bid) == []
    n = len(svc.events())
    svc.cancel(bid)
    notes = svc.credit_notes(bid)
    assert len(notes) == 1
    assert (notes[0].booking_id, notes[0].amount, notes[0].reason) == (bid, Decimal(amount), "cancellation")
    assert notes[0].amount.as_tuple().exponent == -2
    assert [e.type for e in svc.events(n)] == ["CANCELLED"]


def test_zero_refund_no_note(svc, clock):
    clock.set(dt(2031, 2, 22, 22))
    bid = svc.book("M1", "I1", dt(2031, 2, 23, 9), dt(2031, 2, 25, 9))
    assert svc.cancel(bid) == Decimal("0.00")
    assert svc.credit_notes(bid) == []


def test_unknown_booking(svc):
    assert code_of(svc.credit_notes, "B99") == "NOT_FOUND"
