"""Boundary R20 -> R21: disabled kinds suppress the event but not the reminder itself."""
from datetime import datetime, timezone

import pytest

import rental


def U(*a):
    return datetime(*a, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def test_disabled_then_enabled():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "100000.00")
    s.add_member("M1", "One", "BRONZE")
    s.set_notifications("M1", set())
    ev = s.events()[-1]
    assert ev.type == "NOTIFICATIONS_SET" and ev.data == {"member_id": "M1", "kinds": []}
    bid = s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    c.t = U(2033, 2, 12, 9)
    s.pick_up(bid)
    c.t = U(2033, 2, 13, 8, 59)
    s.tick()
    assert not [e for e in s.events() if e.type == "NOTIFICATION"]
    s.set_notifications("M1", {"reminder"})
    assert s.events()[-1].data["kinds"] == ["reminder"]
    s.tick()  # already reminded (silently) -> still nothing
    assert not [e for e in s.events() if e.type == "NOTIFICATION"]


def test_errors():
    s = rental.RentalService(Clock(U(2033, 2, 11, 9)))
    s.add_member("M1", "One", "GOLD")
    with pytest.raises(rental.DomainError) as ei:
        s.set_notifications("M1", {"carrier_pigeon"})
    assert ei.value.code == "INVALID_ARGUMENT"
    with pytest.raises(rental.DomainError) as ei:
        s.set_notifications("X", set())
    assert ei.value.code == "NOT_FOUND"
