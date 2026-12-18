"""Boundary tests s11_s12: maintenance cancellations (S11) -> credit notes (S12)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental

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


STARTS = [dt(2031, 2, 5, 9), dt(2031, 2, 8, 9), dt(2031, 2, 11, 9)]


def test_maintenance_cancellation_issues_maintenance_note(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    own = [svc.book("M1", "I1", s, s + timedelta(days=1)) for s in STARTS]
    hit = svc.book("M2", "I1", dt(2031, 2, 12, 10), dt(2031, 2, 12, 11))
    miss = svc.book("M2", "I1", dt(2031, 2, 12, 20), dt(2031, 2, 12, 21))
    for bid, s in zip(own, STARTS):
        clock.set(s)
        svc.pick_up(bid)
        clock.set(s + timedelta(hours=23))
        svc.return_item(bid)
    cancelled = [e for e in svc.events() if e.type == "CANCELLED"]
    assert len(cancelled) == 1
    notes = svc.credit_notes(hit)
    assert len(notes) == 1
    assert notes[0].booking_id == hit
    assert notes[0].reason == "maintenance"
    assert notes[0].amount == -cancelled[0].data["refund"] == D("-44.39")
    assert svc.credit_notes(miss) == []
    assert svc.credit_notes(own[0]) == []
