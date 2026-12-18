"""Boundary tests s13_s14: notification settings filter tick() reminders."""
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
    s.add_item("I2", "tent", "1000.00")
    s.add_member("M1", "One")
    s.add_member("M2", "Two")
    return s


def reminded(svc):
    return [e.data["booking_id"] for e in svc.events() if e.type == "NOTIFICATION"]


def test_per_member_filter_and_no_resend(svc, clock):
    svc.set_notifications("M1", set())
    b1 = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    b2 = svc.book("M2", "I2", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(b1)
    svc.pick_up(b2)
    clock.set(T(2034, 9, 19, 21))
    svc.tick()
    assert reminded(svc) == [b2]
    svc.set_notifications("M1", {"reminder"})
    svc.tick()
    assert reminded(svc) == [b2]


def test_set_event_sorted_list(svc):
    svc.set_notifications("M1", ["reminder"])
    e = svc.events()[-1]
    assert e.type == "NOTIFICATIONS_SET"
    assert e.data == {"member_id": "M1", "kinds": ["reminder"]}
    svc.set_notifications("M1", set())
    assert svc.events()[-1].data == {"member_id": "M1", "kinds": []}


def test_errors_are_atomic(svc, clock):
    n = len(svc.events())
    assert code_of(svc.set_notifications, "MX", {"carrier_pigeon"}) == "NOT_FOUND"
    assert code_of(svc.set_notifications, "M1", {"reminder", "carrier_pigeon"}) == "INVALID_ARGUMENT"
    assert len(svc.events()) == n
    b1 = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(b1)
    clock.set(T(2034, 9, 19, 21))
    svc.tick()
    assert reminded(svc) == [b1]
