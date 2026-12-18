"""Boundary tests S20 -> S23 (maintenance cancellations issue credit notes)."""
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


def test_maintenance_credit_note(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    starts = [dt(2031, 2, 14, 9), dt(2031, 2, 17, 9), dt(2031, 2, 20, 9)]
    bids = [svc.book("M1", "I1", s, s.replace(day=s.day + 1)) for s in starts]
    victim = svc.book("M2", "I1", dt(2031, 2, 21, 20), dt(2031, 2, 22, 20))
    assert svc.credit_notes(victim) == []
    for bid, s in zip(bids, starts):
        clock.set(s)
        svc.pick_up(bid)
        clock.set(s.replace(day=s.day + 1, hour=8))
        svc.return_item(bid)
    notes = svc.credit_notes(victim)
    assert [(n.booking_id, n.amount, n.reason) for n in notes] == [(victim, Decimal("-31.69"), "maintenance")]
    assert svc.credit_notes(bids[-1]) == []
