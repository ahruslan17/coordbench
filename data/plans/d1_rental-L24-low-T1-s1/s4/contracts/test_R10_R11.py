"""Boundary R10 -> R11: concurrent limit uses the effective (earned) tier."""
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


def test_earned_tier_raises_and_lowers_limit():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    for i in ("I1", "I2", "I3"):
        s.add_item(i, "city_bike", "100000.00")
    s.add_member("M1", "One", "BRONZE")
    s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 6, 2, 9))  # 853.13 -> GOLD
    s.book("M1", "I2", U(2033, 2, 23, 9), U(2033, 2, 25, 9))  # allowed: GOLD limit 5
    assert s.member_status("M1").active_bookings == 2
    c.t = U(2033, 4, 12, 9)  # payments 60 days old -> BRONZE, limit 1
    with pytest.raises(rental.DomainError) as ei:
        s.book("M1", "I3", U(2033, 4, 20, 9), U(2033, 4, 21, 9))
    assert ei.value.code == "LIMIT_EXCEEDED"
