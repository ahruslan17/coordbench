"""Boundary R01 -> R20: reminders for picked-up bookings close to their end."""
from datetime import datetime, timezone

import rental


def U(*a):
    return datetime(*a, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def notes(s):
    return [e for e in s.events() if e.type == "NOTIFICATION"]


def test_reminder_once_and_only_picked_up():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "100000.00")
    s.add_item("I2", "city_bike", "100000.00")
    s.add_member("M1", "One", "BRONZE")
    s.add_member("M2", "Two", "GOLD")
    s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9))
    b2 = s.book("M2", "I2", U(2033, 2, 12, 9), U(2033, 2, 14, 9))
    c.t = U(2033, 2, 12, 9)
    s.pick_up(b2)
    c.t = U(2033, 2, 14, 2, 59)
    assert s.tick() is None
    assert notes(s) == []
    c.t = U(2033, 2, 14, 3)
    s.tick()
    s.tick()
    ns = notes(s)
    assert len(ns) == 1
    assert ns[0].data == {"member_id": "M2", "kind": "reminder", "booking_id": b2}
    assert ns[0].at == U(2033, 2, 14, 3)
