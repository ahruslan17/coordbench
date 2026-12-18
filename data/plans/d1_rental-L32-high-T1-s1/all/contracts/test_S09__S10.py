"""Boundary tests S09 -> S10 (late + damage capped, late reduced first)."""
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


def _out(svc, clock, value, book_start, book_end, ret):
    svc.add_item("I1", "camera", value)
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", book_start, book_end)
    clock.set(book_start)
    svc.pick_up(bid)
    clock.set(ret)
    return bid


def test_late_and_damage_cap(svc, clock):
    bid = _out(svc, clock, "1000.00", dt(2031, 4, 24, 9), dt(2031, 4, 25, 9), dt(2031, 5, 24, 10, 1))
    st = svc.return_item(bid, damaged=True)
    assert st.charges == {"late_fee": Decimal("850.00"), "damage_fee": Decimal("150.00")}
    assert list(st.charges) == ["late_fee", "damage_fee"]
    assert svc.item_status("I1") == "REPAIR"


def test_small_value_late_reduced_first(svc, clock):
    bid = _out(svc, clock, "50.00", dt(2031, 3, 25, 9), dt(2031, 3, 26, 9), dt(2031, 3, 30, 10, 1))
    st = svc.return_item(bid, damaged=True)
    assert st.charges == {"late_fee": Decimal("42.50"), "damage_fee": Decimal("7.50")}


def test_damage_only_not_reduced(svc, clock):
    bid = _out(svc, clock, "1000.00", dt(2031, 4, 14, 9), dt(2031, 4, 15, 9), dt(2031, 4, 15, 9))
    assert svc.return_item(bid, damaged=True).charges == {"damage_fee": Decimal("150.00")}
