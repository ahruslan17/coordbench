"""Boundary tests S01 -> S17 (4 h maintenance buffer in the overlap test)."""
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
    svc = rental.RentalService(clock)
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    return svc


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_buffer_after_end(svc):
    svc.book("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 16, 9))
    assert code_of(svc.book, "M2", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == "ITEM_UNAVAILABLE"
    assert code_of(svc.quote, "M2", "I1", dt(2031, 2, 16, 12, 59), dt(2031, 2, 17, 9)) == "ITEM_UNAVAILABLE"
    svc.book("M2", "I1", dt(2031, 2, 16, 13), dt(2031, 2, 17, 9))


def test_buffer_before_next_start(svc):
    svc.book("M1", "I1", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9))
    assert code_of(svc.book, "M2", "I1", dt(2031, 2, 17, 9), dt(2031, 2, 18, 5, 1)) == "ITEM_UNAVAILABLE"
    svc.book("M2", "I1", dt(2031, 2, 17, 9), dt(2031, 2, 18, 5))


def test_inactive_bookings_do_not_occupy(svc, clock):
    b1 = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(b1)
    clock.set(dt(2031, 2, 14, 21))
    svc.return_item(b1)
    svc.book("M2", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 16, 9))
    b3 = svc.book("M1", "I1", dt(2031, 2, 20, 9), dt(2031, 2, 21, 9))
    svc.cancel(b3)
    svc.book("M2", "I1", dt(2031, 2, 21, 10), dt(2031, 2, 22, 9))
