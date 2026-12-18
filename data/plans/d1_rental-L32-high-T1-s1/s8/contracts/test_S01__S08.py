"""Boundary tests S01 -> S08 (grace period)."""
from datetime import datetime, timedelta, timezone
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


@pytest.mark.parametrize("tier, grace", [
    ("BRONZE", timedelta(hours=1)),
    ("SILVER", timedelta(hours=6)),
    ("GOLD", timedelta(hours=24)),
])
def test_return_at_grace_boundary_is_not_late(svc, clock, tier, grace):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", tier)
    bid = svc.book("M1", "I1", dt(2031, 4, 4, 9), dt(2031, 4, 5, 9))
    clock.set(dt(2031, 4, 4, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 4, 5, 9) + grace)
    st = svc.return_item(bid)
    assert st.charges == {}
    assert st.deposit_refund == Decimal("440.00")


def test_grace_does_not_change_availability(svc, clock):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 15, 9, 30))   # overdue (now >= end) although within GOLD grace
    assert code_of(svc.book, "M2", "I1", dt(2031, 2, 20, 9), dt(2031, 2, 21, 9)) == "ITEM_UNAVAILABLE"
    st = svc.return_item(bid)
    assert st.charges == {}
    svc.book("M2", "I1", dt(2031, 2, 20, 9), dt(2031, 2, 21, 9))
