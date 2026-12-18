"""Boundary tests S15 -> S19 (members above the debt limit are skipped by the waitlist)."""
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


def test_indebted_member_skipped_then_served(svc, clock):
    svc.add_item("I1", "camera", "9733.33")
    svc.add_item("X", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("H", "Holder", "GOLD")
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 15, 9))
    svc.return_item(bid, damaged=True)
    assert svc.member_status("M1").debt == Decimal("1020.00")
    hb = svc.book("H", "X", dt(2031, 2, 16, 9), dt(2031, 2, 18, 9))
    assert svc.join_waitlist("M1", "X", dt(2031, 2, 17, 9), dt(2031, 2, 18, 9)) == 1
    n = len(svc.events())
    svc.cancel(hb)
    assert [e.type for e in svc.events(n)] == ["CANCELLED"]
    svc.pay_debt("M1", "1000.00")
    hb2 = svc.book("H", "X", dt(2031, 2, 16, 9), dt(2031, 2, 18, 9))
    n = len(svc.events())
    svc.cancel(hb2)
    new = svc.events(n)
    assert [e.type for e in new] == ["CANCELLED", "BOOKED", "NOTIFICATION"]
    assert new[1].data["member_id"] == "M1" and new[1].data["auto"] is True
