"""Boundary R01 -> R10: per-tier concurrent booking limits in the book pipeline."""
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


def code_of(fn):
    with pytest.raises(rental.DomainError) as ei:
        fn()
    return ei.value.code


@pytest.fixture
def env():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    for i in range(1, 6):
        s.add_item(f"I{i}", "city_bike", "1000.00")
    s.add_member("B", "Bronze")
    s.add_member("S", "Silver", "SILVER")
    return s, c


def test_bronze_limit_and_order(env):
    s, c = env
    bid = s.book("B", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    assert code_of(lambda: s.book("B", "I2", U(2033, 2, 12, 9), U(2033, 2, 13, 9))) == "LIMIT_EXCEEDED"
    assert code_of(lambda: s.quote("B", "I2", U(2033, 2, 12, 9), U(2033, 2, 13, 9))) == "LIMIT_EXCEEDED"
    # limit is checked before availability
    assert code_of(lambda: s.book("B", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))) == "LIMIT_EXCEEDED"
    assert s.member_status("B").active_bookings == 1
    c.t = U(2033, 2, 12, 9)
    s.pick_up(bid)
    assert s.member_status("B").active_bookings == 1
    c.t = U(2033, 2, 13, 9)
    s.return_item(bid)
    assert s.member_status("B").active_bookings == 0
    s.book("B", "I2", U(2033, 2, 14, 9), U(2033, 2, 15, 9))


def test_silver_limit(env):
    s, c = env
    for i in (1, 2, 3):
        s.book("S", f"I{i}", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    assert code_of(lambda: s.book("S", "I4", U(2033, 2, 12, 9), U(2033, 2, 13, 9))) == "LIMIT_EXCEEDED"
    assert s.member_status("S").active_bookings == 3
