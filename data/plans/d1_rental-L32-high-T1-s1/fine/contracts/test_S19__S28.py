"""Boundary tests S19 -> S28 (tick sends return reminders via _notify)."""
from datetime import datetime, timezone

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


def notes(svc):
    return [e for e in svc.events() if e.type == "NOTIFICATION"]


def test_reminder_threshold_and_once(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 16, 6, 59))
    n = len(svc.events())
    svc.tick()
    assert len(svc.events()) == n
    clock.set(dt(2031, 2, 16, 7))
    svc.tick()
    svc.tick()
    assert [e.data for e in notes(svc)] == [{"member_id": "M1", "kind": "reminder", "booking_id": bid}]


def test_only_picked_up_in_id_order(svc, clock):
    for i in (1, 2, 3):
        svc.add_item(f"I{i}", "camera", "100000.00")
        svc.add_member(f"M{i}", f"Member {i}", "GOLD")
    b1 = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9))
    b2 = svc.book("M2", "I2", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9))
    b3 = svc.book("M3", "I3", dt(2031, 2, 14, 9), dt(2031, 2, 16, 8))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(b3)
    svc.pick_up(b2)
    clock.set(dt(2031, 2, 16, 8, 59))
    svc.tick()
    assert [e.data["booking_id"] for e in notes(svc)] == [b2, b3]
    assert b1 not in [e.data["booking_id"] for e in notes(svc)]


def test_returned_booking_not_reminded(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 15, 9))
    svc.return_item(bid)
    clock.set(dt(2031, 2, 16, 8))
    svc.tick()
    assert notes(svc) == []
