"""Boundary tests s01_s13: tick() reminders recorded through the event log."""
from datetime import datetime, timezone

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
    s.add_member("M1", "One")
    s.add_member("M2", "Two")
    return s


def notes(svc):
    return [e for e in svc.events() if e.type == "NOTIFICATION"]


def test_threshold_and_once(svc, clock):
    svc.add_item("I1", "tent", "1000.00")
    bid = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 21))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    clock.set(T(2034, 9, 20, 20, 59))
    n = len(svc.events())
    svc.tick()
    assert len(svc.events()) == n
    clock.set(T(2034, 9, 20, 21, 0))
    svc.tick()
    svc.tick()
    ns = notes(svc)
    assert len(ns) == 1
    assert ns[0].data == {"member_id": "M1", "kind": "reminder", "booking_id": bid}
    assert ns[0].at == T(2034, 9, 20, 21, 0)


def test_only_picked_up_in_numeric_order(svc, clock):
    ids = []
    for i in range(1, 11):
        svc.add_item(f"I{i}", "kayak", "1000.00")
        ids.append(svc.book("M2" if i in (2, 10) else "M1", f"I{i}", T(2034, 9, 19), T(2034, 9, 20)))
    clock.set(T(2034, 9, 19))
    svc.pick_up("B10")
    svc.pick_up("B2")
    clock.set(T(2034, 9, 19, 21, 0))
    svc.tick()
    assert [e.data["booking_id"] for e in notes(svc)] == ["B2", "B10"]
    assert all(e.data["member_id"] == "M2" for e in notes(svc))


def test_returned_booking_not_reminded(svc, clock):
    svc.add_item("I1", "tent", "1000.00")
    bid = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 21))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    clock.set(T(2034, 9, 20, 8))
    svc.return_item(bid)
    clock.set(T(2034, 9, 20, 22))
    svc.tick()
    assert notes(svc) == []
