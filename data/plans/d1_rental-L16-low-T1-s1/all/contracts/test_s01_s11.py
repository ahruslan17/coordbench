"""Boundary tests s01_s11: credit notes issued from cancellations."""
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


@pytest.fixture
def clock():
    return Clock(T(2034, 9, 18))


@pytest.fixture
def svc(clock):
    s = rental.RentalService(clock)
    s.add_item("I1", "tent", "1000.00")
    s.add_item("BAG", "sleeping_bag", "1000.00")
    s.add_member("M1", "One")
    return s


def test_cancel_issues_one_note(svc):
    bid = svc.book("M1", "I1", T(2034, 9, 28), T(2034, 9, 30))
    assert svc.credit_notes(bid) == []
    n = len(svc.events())
    assert svc.cancel(bid) == Decimal("98.80")
    assert [e.type for e in svc.events(n)] == ["CANCELLED"]
    notes = svc.credit_notes(bid)
    assert len(notes) == 1
    assert notes[0].booking_id == bid
    assert notes[0].amount == Decimal("-98.80")
    assert notes[0].amount.as_tuple().exponent == -2
    assert notes[0].reason == "cancellation"
    assert svc.invoice(bid).total == Decimal("98.80")
    m = len(svc.events())
    svc.credit_notes(bid)
    assert len(svc.events()) == m


def test_zero_refund_issues_no_note(svc):
    bid = svc.book("M1", "BAG", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20")
    assert svc.cancel(bid) == Decimal("0.00")
    assert svc.credit_notes(bid) == []


def test_returned_booking_has_no_note(svc, clock):
    bid = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    clock.set(T(2034, 9, 20))
    svc.return_item(bid)
    assert svc.credit_notes(bid) == []


def test_unknown_booking(svc):
    with pytest.raises(rental.DomainError) as ei:
        svc.credit_notes("B42")
    assert ei.value.code == "NOT_FOUND"
