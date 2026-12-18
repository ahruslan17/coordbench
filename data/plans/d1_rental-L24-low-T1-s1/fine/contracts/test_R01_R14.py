"""Boundary R01 -> R14: availability with a 1 h buffer and overdue blocking."""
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
    s.add_item("I1", "city_bike", "100000.00")
    s.add_member("M1", "One", "GOLD")
    s.add_member("M2", "Two", "GOLD")
    return s, c


def test_buffer_after_end(env):
    s, c = env
    s.book("M1", "I1", U(2033, 2, 13, 9), U(2033, 2, 14, 9))
    assert code_of(lambda: s.book("M2", "I1", U(2033, 2, 14, 9), U(2033, 2, 15, 9))) == "ITEM_UNAVAILABLE"
    assert code_of(lambda: s.quote("M2", "I1", U(2033, 2, 14, 9, 59), U(2033, 2, 15, 9))) == "ITEM_UNAVAILABLE"
    s.book("M2", "I1", U(2033, 2, 14, 10), U(2033, 2, 15, 9))


def test_buffer_before_start(env):
    s, c = env
    s.book("M1", "I1", U(2033, 2, 16, 9), U(2033, 2, 17, 9))
    assert code_of(lambda: s.book("M2", "I1", U(2033, 2, 15, 9), U(2033, 2, 16, 8, 1))) == "ITEM_UNAVAILABLE"
    s.book("M2", "I1", U(2033, 2, 15, 9), U(2033, 2, 16, 8))


def test_overdue_blocks_forever_and_return_frees(env):
    s, c = env
    bid = s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    c.t = U(2033, 2, 12, 9)
    s.pick_up(bid)
    c.t = U(2033, 2, 12, 10)
    s.quote("M2", "I1", U(2033, 3, 1, 9), U(2033, 3, 2, 9))
    c.t = U(2033, 2, 13, 9)
    assert code_of(lambda: s.quote("M2", "I1", U(2033, 3, 1, 9), U(2033, 3, 2, 9))) == "ITEM_UNAVAILABLE"
    c.t = U(2033, 2, 13, 9, 30)
    s.return_item(bid)
    s.book("M2", "I1", U(2033, 2, 13, 9, 30), U(2033, 2, 14, 9))
