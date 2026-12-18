"""Boundary tests s01_s12: refund helper (S01) -> credit notes (S12)."""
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


def test_credit_note_type_exported():
    assert hasattr(rental, "CreditNote")


def test_member_cancel_issues_credit_note(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "BRONZE")
    clock.set(dt(2031, 2, 14, 9))
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9))
    assert svc.credit_notes(bid) == []
    assert svc.cancel(bid) == D("96.50")
    n = len(svc.events())
    notes = svc.credit_notes(bid)
    assert len(svc.events()) == n
    assert len(notes) == 1
    assert notes[0].booking_id == bid
    assert notes[0].amount == D("-96.50")
    assert notes[0].reason == "cancellation"
    assert code_of(svc.cancel, bid) == "INVALID_STATE"
    assert len(svc.credit_notes(bid)) == 1
    assert len(svc.events()) == n


def test_credit_notes_unknown_booking(svc):
    assert code_of(svc.credit_notes, "B42") == "NOT_FOUND"
