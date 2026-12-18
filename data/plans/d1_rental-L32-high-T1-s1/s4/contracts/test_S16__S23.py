"""Boundary tests S16 -> S23 (negative reschedule differences issue credit notes)."""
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
    svc.add_member("M1", "One", "GOLD")
    return svc


def test_negative_delta_credit_note(svc):
    bid = svc.book("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 19, 9))
    assert svc.reschedule(bid, dt(2031, 2, 15, 9), dt(2031, 2, 16, 9)) == Decimal("-88.27")
    notes = svc.credit_notes(bid)
    assert [(n.booking_id, n.amount, n.reason) for n in notes] == [(bid, Decimal("-88.27"), "reschedule")]


def test_positive_delta_no_credit_note(svc):
    bid = svc.book("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 16, 9))
    assert svc.reschedule(bid, dt(2031, 2, 18, 9), dt(2031, 2, 22, 9)) == Decimal("82.40")
    assert svc.credit_notes(bid) == []
