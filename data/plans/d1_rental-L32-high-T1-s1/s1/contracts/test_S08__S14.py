"""Boundary tests S08 -> S14 (late returns after grace -> suspensions)."""
from datetime import datetime, timezone
from decimal import Decimal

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


def _rent(svc, clock, bid, start, ret):
    clock.set(start)
    svc.pick_up(bid)
    clock.set(ret)
    return svc.return_item(bid)


def test_two_late_returns_suspend(svc, clock):
    svc.add_member("M1", "One", "GOLD")
    for i in range(1, 5):
        svc.add_item(f"L{i}", "camera", "100000.00")
    b1 = svc.book("M1", "L1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    b2 = svc.book("M1", "L2", dt(2031, 2, 17, 9), dt(2031, 2, 18, 9))
    b3 = svc.book("M1", "L3", dt(2031, 2, 25, 9), dt(2031, 2, 26, 9))
    b4 = svc.book("M1", "L4", dt(2031, 3, 10, 9), dt(2031, 3, 11, 9))
    _rent(svc, clock, b1, dt(2031, 2, 14, 9), dt(2031, 2, 16, 9, 1))
    assert svc.member_status("M1").suspended_until is None
    _rent(svc, clock, b2, dt(2031, 2, 17, 9), dt(2031, 2, 19, 9, 1))
    until = dt(2031, 3, 5, 9, 1)
    assert svc.member_status("M1").suspended_until == until
    types = [e.type for e in svc.events()]
    assert types[-2:] == ["RETURNED", "SUSPENDED"]
    assert svc.events()[-1].data == {"member_id": "M1", "until": until}
    svc.add_item("X", "camera", "100000.00")
    n = len(svc.events())
    assert code_of(svc.book, "M1", "X", dt(2031, 2, 20, 9), dt(2031, 2, 21, 9)) == "MEMBER_SUSPENDED"
    assert code_of(svc.quote, "M1", "X", dt(2031, 2, 20, 9), dt(2031, 2, 21, 9)) == "MEMBER_SUSPENDED"
    assert len(svc.events()) == n
    # existing bookings are not affected
    clock.set(dt(2031, 2, 25, 9))
    svc.pick_up(b3)
    clock.set(dt(2031, 2, 25, 20))
    svc.return_item(b3)
    # the suspension is half-open
    clock.set(until)
    assert svc.member_status("M1").suspended_until is None
    svc.book("M1", "X", dt(2031, 3, 6, 9), dt(2031, 3, 7, 9))
    # late returns before the end of the previous suspension do not count again
    _rent(svc, clock, b4, dt(2031, 3, 10, 9), dt(2031, 3, 12, 9, 1))
    assert svc.member_status("M1").suspended_until is None


def test_returns_within_grace_do_not_count(svc, clock):
    svc.add_member("M1", "One", "GOLD")
    svc.add_item("L1", "camera", "100000.00")
    svc.add_item("L2", "camera", "100000.00")
    b1 = svc.book("M1", "L1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    b2 = svc.book("M1", "L2", dt(2031, 2, 17, 9), dt(2031, 2, 18, 9))
    _rent(svc, clock, b1, dt(2031, 2, 14, 9), dt(2031, 2, 16, 9))
    _rent(svc, clock, b2, dt(2031, 2, 17, 9), dt(2031, 2, 19, 9))
    assert svc.member_status("M1").suspended_until is None
    assert "SUSPENDED" not in [e.type for e in svc.events()]
