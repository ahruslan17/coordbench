"""Boundary R11 -> R16: maintenance cancels overlapping bookings with a full refund in the ledger."""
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


def cycle(s, c, day):
    bid = s.book("M1", "I1", U(2033, 2, day, 9), U(2033, 2, day + 1, 9))
    c.t = U(2033, 2, day, 9)
    s.pick_up(bid)
    c.t = U(2033, 2, day + 1, 8)
    s.return_item(bid)


def test_maintenance_cancels_with_full_refund():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "100000.00")
    s.add_member("M1", "One", "GOLD")
    s.add_member("M2", "Two", "BRONZE")
    victim = s.book("M2", "I1", U(2033, 2, 20, 9), U(2033, 7, 20, 9))
    price = s.booking(victim).price
    assert s.member_status("M2").tier == "GOLD"
    cycle(s, c, 12)
    cycle(s, c, 15)
    assert s.item_status("I1") == "AVAILABLE"
    assert s.booking(victim).status == "BOOKED"
    cycle(s, c, 18)
    assert s.item_status("I1") == "MAINTENANCE"
    tail = s.events()[-3:]
    assert [e.type for e in tail] == ["RETURNED", "MAINTENANCE_STARTED", "CANCELLED"]
    assert tail[1].data == {"item_id": "I1", "until": U(2033, 2, 21, 8)}
    assert tail[2].data == {"booking_id": victim, "refund": price, "reason": "maintenance"}
    assert s.booking(victim).status == "CANCELLED"
    assert s.member_status("M2").tier == "BRONZE"  # charge and refund cancel out
    with pytest.raises(rental.DomainError) as ei:
        s.book("M2", "I1", U(2033, 2, 21, 7, 59), U(2033, 2, 22, 8))
    assert ei.value.code == "ITEM_UNAVAILABLE"
    c.t = U(2033, 2, 21, 8)
    assert s.item_status("I1") == "AVAILABLE"
    s.book("M2", "I1", U(2033, 2, 21, 8), U(2033, 2, 22, 8))
