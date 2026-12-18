"""Boundary tests S21 -> S23 (credit notes are not part of the invoice total)."""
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


def test_cancellation_note_not_in_invoice(svc, clock):
    clock.set(dt(2031, 2, 20, 9))
    bid = svc.book("M1", "I1", dt(2031, 2, 23, 9), dt(2031, 2, 25, 9))
    price = svc.booking(bid).price
    svc.cancel(bid)
    n = len(svc.events())
    inv = svc.invoice(bid)
    assert inv.total == price
    assert all(l.kind not in ("credit_note", "cancellation") for l in inv.lines)
    assert svc.credit_notes(bid)[0].amount == -price
    assert len(svc.events()) == n


def test_reschedule_note_not_in_invoice(svc):
    bid = svc.book("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 19, 9))
    svc.reschedule(bid, dt(2031, 2, 15, 9), dt(2031, 2, 16, 9))
    assert svc.invoice(bid).total == Decimal("34.86")
    assert sum(l.amount for l in svc.invoice(bid).lines) == Decimal("34.86")
    assert svc.credit_notes(bid)[0].amount == Decimal("-88.27")
