"""Boundary tests S28 -> S29 (notification settings filter _notify)."""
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


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_set_event_sorted(svc):
    svc.add_member("M1", "One", "GOLD")
    svc.set_notifications("M1", {"waitlist", "reminder"})
    e = svc.events()[-1]
    assert e.type == "NOTIFICATIONS_SET"
    assert e.data == {"member_id": "M1", "kinds": ["reminder", "waitlist"]}
    svc.set_notifications("M1", set())
    assert svc.events()[-1].data == {"member_id": "M1", "kinds": []}


def test_disabled_reminder_marked_but_not_recorded(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One")
    svc.set_notifications("M1", set())
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 15, 8, 59))
    svc.tick()
    assert not [e for e in svc.events() if e.type == "NOTIFICATION"]
    svc.set_notifications("M1", {"reminder"})
    svc.tick()   # already reminded: not resent
    assert not [e for e in svc.events() if e.type == "NOTIFICATION"]


def test_disabled_waitlist_still_auto_books(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("H", "Holder", "GOLD")
    svc.add_member("W1", "Waiter", "GOLD")
    svc.set_notifications("W1", ["reminder"])
    b = svc.book("H", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 18, 9))
    svc.join_waitlist("W1", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9))
    n = len(svc.events())
    svc.cancel(b)
    new = svc.events(n)
    assert [e.type for e in new] == ["CANCELLED", "BOOKED"]
    assert new[1].data["auto"] is True and new[1].data["member_id"] == "W1"


def test_errors(svc):
    svc.add_member("M1", "One", "GOLD")
    n = len(svc.events())
    assert code_of(svc.set_notifications, "M1", {"carrier_pigeon"}) == "INVALID_ARGUMENT"
    assert code_of(svc.set_notifications, "M1", "reminder") == "INVALID_ARGUMENT"
    assert code_of(svc.set_notifications, "X", set()) == "NOT_FOUND"
    assert len(svc.events()) == n
