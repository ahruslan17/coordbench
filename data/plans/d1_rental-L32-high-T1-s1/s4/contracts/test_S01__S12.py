"""Boundary tests S01 -> S12 (concurrent booking limits)."""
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


@pytest.mark.parametrize("tier, limit", [("BRONZE", 1), ("SILVER", 4), ("GOLD", 5)])
def test_limit_per_tier(svc, tier, limit):
    for i in range(limit + 1):
        svc.add_item(f"I{i}", "camera", "1000.00")
    svc.add_member("M1", "One", tier)
    for i in range(limit):
        svc.book("M1", f"I{i}", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9))
    n = len(svc.events())
    assert code_of(svc.book, "M1", f"I{limit}", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9)) == "LIMIT_EXCEEDED"
    assert code_of(svc.quote, "M1", f"I{limit}", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9)) == "LIMIT_EXCEEDED"
    assert len(svc.events()) == n
    assert svc.member_status("M1").active_bookings == limit


def test_limit_before_item_unavailable(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    svc.book("M1", "I1", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9))
    assert code_of(svc.book, "M1", "I1", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9)) == "LIMIT_EXCEEDED"


def test_cancel_and_return_free_slots(svc, clock):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_item("I2", "camera", "1000.00")
    svc.add_member("M1", "One")
    b1 = svc.book("M1", "I1", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9))
    svc.cancel(b1)
    assert svc.member_status("M1").active_bookings == 0
    b2 = svc.book("M1", "I2", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9))
    clock.set(dt(2031, 2, 18, 9))
    svc.pick_up(b2)
    assert svc.member_status("M1").active_bookings == 1
    clock.set(dt(2031, 2, 18, 20))
    svc.return_item(b2)
    svc.book("M1", "I1", dt(2031, 2, 20, 9), dt(2031, 2, 21, 9))
    assert svc.member_status("M1").active_bookings == 1
