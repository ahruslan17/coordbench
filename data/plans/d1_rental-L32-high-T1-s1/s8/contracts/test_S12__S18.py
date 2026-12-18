"""Boundary tests S12 -> S18 (bundle items count against the concurrent limit)."""
from datetime import datetime, timezone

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
    svc = rental.RentalService(clock)
    for i in range(1, 8):
        svc.add_item(f"I{i}", "camera", "100000.00")
    svc.add_bundle("K", ["I6", "I7"])
    return svc


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_bronze_cannot_book_two_item_bundle(svc):
    svc.add_member("M1", "One")
    n = len(svc.events())
    assert code_of(svc.book_bundle, "M1", "K", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9)) == "LIMIT_EXCEEDED"
    assert svc.member_status("M1").active_bookings == 0
    assert len(svc.events()) == n


def test_silver_with_three_active(svc):
    svc.add_member("M1", "One", "SILVER")
    for i in range(1, 4):
        svc.book("M1", f"I{i}", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9))
    assert code_of(svc.book_bundle, "M1", "K", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9)) == "LIMIT_EXCEEDED"
    assert svc.member_status("M1").active_bookings == 3


def test_gold_with_three_active_fits(svc):
    svc.add_member("M1", "One", "GOLD")
    for i in range(1, 4):
        svc.book("M1", f"I{i}", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9))
    ids = svc.book_bundle("M1", "K", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9))
    assert len(ids) == 2
    assert svc.member_status("M1").active_bookings == 5
