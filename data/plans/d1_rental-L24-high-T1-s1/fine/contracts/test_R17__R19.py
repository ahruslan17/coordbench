"""Boundary tests R17 -> R19 (maintenance cancellations issue credit notes)."""
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import rental  # noqa: E402


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


class FakeClock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return FakeClock(T(2036, 2, 17, 9, 0))


@pytest.fixture
def svc(clock):
    s = rental.RentalService(clock)
    s.add_item("I1", "camera", "100000.00")
    s.add_item("I2", "camera", "100000.00")
    s.add_member("M1", "Member One", "GOLD")
    s.add_member("M2", "Member Two", "GOLD")
    s.add_member("B", "Bronze", "BRONZE")
    return s


def cycle(svc, clock, day):
    bid = svc.book("M1", "I1", day, day + timedelta(days=1))
    clock.set(day)
    svc.pick_up(bid)
    clock.set(day + timedelta(hours=23))
    svc.return_item(bid)


def test_maintenance_cancellation_credit_note(svc, clock):
    cycle(svc, clock, T(2036, 2, 18, 9, 0))
    cycle(svc, clock, T(2036, 2, 21, 9, 0))
    third = svc.book("M1", "I1", T(2036, 2, 24, 9, 0), T(2036, 2, 25, 9, 0))
    hit = svc.book("M2", "I1", T(2036, 2, 25, 13, 0), T(2036, 2, 26, 13, 0))
    clock.set(T(2036, 2, 24, 9, 0))
    svc.pick_up(third)
    clock.set(T(2036, 2, 25, 8, 0))
    svc.return_item(third)
    notes = svc.credit_notes(hit)
    assert [(n.booking_id, n.amount, n.reason) for n in notes] == [(hit, Decimal("-15.31"), "maintenance")]
    assert svc.credit_notes(third) == []


def test_member_cancellation_credit_note(svc, clock):
    clock.set(T(2036, 2, 27, 9, 0))
    bid = svc.book("B", "I2", T(2036, 2, 27, 9, 0), T(2036, 2, 29, 9, 0))
    assert svc.cancel(bid) == Decimal("34.80")
    notes = svc.credit_notes(bid)
    assert len(notes) == 1
    assert (notes[0].amount, notes[0].reason) == (Decimal("-34.80"), "cancellation")
