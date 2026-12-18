"""Boundary R10 -> R15: bundle items count one by one against the concurrent limit."""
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


def test_bundle_limit_and_atomicity():
    s = rental.RentalService(Clock(U(2033, 2, 11, 9)))
    for i in ("I0", "I1", "I2", "I3"):
        s.add_item(i, "city_bike", "100000.00")
    s.add_member("S", "Silver", "SILVER")
    s.book("S", "I0", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    s.add_bundle("K3", ["I1", "I2", "I3"])
    s.add_bundle("K2", ["I1", "I2"])
    with pytest.raises(rental.DomainError) as ei:
        s.book_bundle("S", "K3", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    assert ei.value.code == "LIMIT_EXCEEDED"
    assert s.member_status("S").active_bookings == 1
    ids = s.book_bundle("S", "K2", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    assert ids == ["B2", "B3"]
    assert s.member_status("S").active_bookings == 3


def test_bundle_unavailable_item_rolls_back():
    s = rental.RentalService(Clock(U(2033, 2, 11, 9)))
    s.add_item("I1", "city_bike", "100000.00")
    s.add_item("I2", "mountain_bike", "100000.00")
    s.add_member("M1", "One", "GOLD")
    s.add_member("M2", "Two", "GOLD")
    s.add_bundle("K", ["I1", "I2"])
    s.book("M2", "I2", U(2033, 2, 13, 9), U(2033, 2, 15, 9))
    with pytest.raises(rental.DomainError) as ei:
        s.book_bundle("M1", "K", U(2033, 2, 13, 9), U(2033, 2, 15, 9))
    assert ei.value.code == "ITEM_UNAVAILABLE"
    assert s.member_status("M1").active_bookings == 0
    assert s.book("M1", "I1", U(2033, 2, 13, 9), U(2033, 2, 15, 9)) == "B2"
