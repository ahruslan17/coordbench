"""Boundary tests S14 -> S19 (suspended members are skipped by the waitlist)."""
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


def test_suspended_member_skipped(svc, clock):
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("H", "Holder", "GOLD")
    svc.add_item("L1", "camera", "100000.00")
    svc.add_item("L2", "camera", "100000.00")
    svc.add_item("X", "camera", "100000.00")
    b1 = svc.book("M1", "L1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    b2 = svc.book("M1", "L2", dt(2031, 2, 17, 9), dt(2031, 2, 18, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(b1)
    clock.set(dt(2031, 2, 16, 9, 1))
    svc.return_item(b1)
    clock.set(dt(2031, 2, 17, 9))
    svc.pick_up(b2)
    clock.set(dt(2031, 2, 19, 9, 1))
    svc.return_item(b2)
    assert svc.member_status("M1").suspended_until == dt(2031, 3, 5, 9, 1)
    hb = svc.book("H", "X", dt(2031, 2, 20, 9), dt(2031, 2, 22, 9))
    assert svc.join_waitlist("M1", "X", dt(2031, 2, 21, 9), dt(2031, 2, 22, 9)) == 1
    n = len(svc.events())
    svc.cancel(hb)
    assert [e.type for e in svc.events(n)] == ["CANCELLED"]
    assert svc.member_status("M1").active_bookings == 0
