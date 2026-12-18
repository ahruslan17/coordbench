"""Boundary tests s08_s09: maintenance windows are not extended by the booking buffer."""
from datetime import datetime, timedelta, timezone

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


def rent(svc, clock, member, item, start):
    bid = svc.book(member, item, start, start + timedelta(days=1))
    clock.set(start)
    svc.pick_up(bid)
    clock.set(start + timedelta(hours=23))
    svc.return_item(bid)
    return bid


@pytest.fixture
def clock():
    return Clock(T(2034, 9, 18))


@pytest.fixture
def svc(clock):
    s = rental.RentalService(clock)
    s.add_item("I1", "tent", "1000.00")
    s.add_member("M1", "One")
    s.add_member("M2", "Two")
    return s


def test_booking_at_window_end_allowed_during_maintenance(svc, clock):
    for d in (19, 22, 25):
        rent(svc, clock, "M1", "I1", T(2034, 9, d))
    assert clock.now() == T(2034, 9, 26, 8)
    assert svc.item_status("I1") == "MAINTENANCE"
    n = len(svc.events())
    assert code_of(svc.book, "M2", "I1", T(2034, 9, 26, 19), T(2034, 9, 27, 19)) == "ITEM_UNAVAILABLE"
    assert len(svc.events()) == n
    bid = svc.book("M2", "I1", T(2034, 9, 26, 20), T(2034, 9, 27, 20))
    assert svc.booking(bid).status == "BOOKED"


def test_booked_at_window_end_survives(svc, clock):
    keep = svc.book("M2", "I1", T(2034, 9, 26, 20), T(2034, 9, 27, 20))
    for d in (19, 22, 25):
        rent(svc, clock, "M1", "I1", T(2034, 9, d))
    assert svc.booking(keep).status == "BOOKED"
    assert not [e for e in svc.events() if e.type == "CANCELLED"]


def test_buffer_still_applies_between_bookings_after_maintenance(svc, clock):
    for d in (19, 22, 25):
        rent(svc, clock, "M1", "I1", T(2034, 9, d))
    svc.book("M2", "I1", T(2034, 9, 26, 20), T(2034, 9, 27, 20))
    assert code_of(svc.book, "M1", "I1", T(2034, 9, 27, 20, 30), T(2034, 9, 28, 20)) == "ITEM_UNAVAILABLE"
    svc.book("M1", "I1", T(2034, 9, 27, 21), T(2034, 9, 28, 20))
