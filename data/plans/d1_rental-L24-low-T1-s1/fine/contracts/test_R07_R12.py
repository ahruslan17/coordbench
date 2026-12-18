"""Boundary R07 -> R12: three late returns suspend the member."""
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


def late_cycle(s, c, item, day):
    s.add_item(item, "city_bike", "100000.00")
    bid = s.book("M1", item, U(2033, 2, day, 9), U(2033, 2, day + 1, 9))
    c.t = U(2033, 2, day, 9)
    s.pick_up(bid)
    c.t = U(2033, 2, day + 1, 9, 1)
    s.return_item(bid)
    return bid


@pytest.fixture
def env():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_member("M1", "One", "GOLD")
    late_cycle(s, c, "L1", 12)
    late_cycle(s, c, "L2", 15)
    assert s.member_status("M1").suspended_until is None
    late_cycle(s, c, "L3", 18)
    return s, c


def test_suspension_and_event_order(env):
    s, c = env
    until = U(2033, 3, 5, 9, 1)
    assert s.member_status("M1").suspended_until == until
    types = [e.type for e in s.events()]
    assert types[-2:] == ["RETURNED", "SUSPENDED"]
    assert s.events()[-1].data == {"member_id": "M1", "until": until}
    s.add_item("X", "city_bike", "100000.00")
    assert code_of(lambda: s.book("M1", "X", U(2033, 2, 20, 9, 1), U(2033, 2, 21, 9, 1))) == "MEMBER_SUSPENDED"
    assert code_of(lambda: s.quote("M1", "X", U(2033, 2, 20, 9, 1), U(2033, 2, 21, 9, 1))) == "MEMBER_SUSPENDED"
    assert code_of(lambda: s.book("M1", "X", U(2033, 2, 20, 9, 1), U(2033, 2, 21, 9, 1), promo_code="NOPE")) == "PROMO_INVALID"


def test_suspension_is_half_open_and_returns_not_reused(env):
    s, c = env
    c.t = U(2033, 3, 5, 9, 1)
    assert s.member_status("M1").suspended_until is None
    s.add_item("X", "city_bike", "100000.00")
    bid = s.book("M1", "X", U(2033, 3, 6, 9), U(2033, 3, 7, 9))
    c.t = U(2033, 3, 6, 9)
    s.pick_up(bid)
    c.t = U(2033, 3, 7, 9, 1)
    s.return_item(bid)  # 4th late return, earlier ones already used
    assert s.member_status("M1").suspended_until is None
