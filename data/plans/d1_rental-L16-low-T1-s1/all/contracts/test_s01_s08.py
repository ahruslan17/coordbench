"""Boundary tests s01_s08: 1 h buffer around active bookings."""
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


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


@pytest.fixture
def clock():
    return Clock(T(2034, 9, 18))


@pytest.fixture
def svc(clock):
    s = rental.RentalService(clock)
    s.add_item("I1", "tent", "1000.00")
    s.add_member("M1", "One", "GOLD")
    s.add_member("M2", "Two", "GOLD")
    return s


def test_buffer_after_end(svc):
    svc.book("M1", "I1", T(2034, 9, 20), T(2034, 9, 21))
    n = len(svc.events())
    assert code_of(svc.book, "M2", "I1", T(2034, 9, 21), T(2034, 9, 22)) == "ITEM_UNAVAILABLE"
    assert code_of(svc.quote, "M2", "I1", T(2034, 9, 21, 9, 59), T(2034, 9, 22)) == "ITEM_UNAVAILABLE"
    assert len(svc.events()) == n
    assert svc.book("M2", "I1", T(2034, 9, 21, 10, 0), T(2034, 9, 22)) == "B2"


def test_buffer_before_start(svc):
    svc.book("M1", "I1", T(2034, 9, 23), T(2034, 9, 24))
    assert code_of(svc.book, "M2", "I1", T(2034, 9, 22), T(2034, 9, 23, 8, 1)) == "ITEM_UNAVAILABLE"
    svc.book("M2", "I1", T(2034, 9, 22), T(2034, 9, 23, 8, 0))


def test_cancelled_booking_does_not_occupy(svc):
    bid = svc.book("M1", "I1", T(2034, 9, 20), T(2034, 9, 21))
    svc.cancel(bid)
    svc.book("M2", "I1", T(2034, 9, 21), T(2034, 9, 22))
    svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))


def test_overdue_blocks_until_returned(svc, clock):
    bid = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    clock.set(T(2034, 9, 20))
    assert code_of(svc.book, "M2", "I1", T(2034, 9, 25), T(2034, 9, 26)) == "ITEM_UNAVAILABLE"
    svc.return_item(bid)
    svc.book("M2", "I1", T(2034, 9, 20), T(2034, 9, 21))


def test_picked_up_not_overdue_keeps_buffer(svc, clock):
    bid = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    assert code_of(svc.book, "M2", "I1", T(2034, 9, 20, 9, 30), T(2034, 9, 21)) == "ITEM_UNAVAILABLE"
    svc.book("M2", "I1", T(2034, 9, 20, 10, 0), T(2034, 9, 21))
