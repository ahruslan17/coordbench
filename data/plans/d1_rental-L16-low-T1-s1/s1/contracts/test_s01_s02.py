"""Boundary tests s01_s02: core pricing -> tier discount."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental


def T(y, mo, d, h=9, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return Clock(T(2034, 9, 18))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def test_silver_weekend_quote_equals_book(svc, clock):
    svc.add_item("I1", "tent", "1000.00")
    svc.add_member("M1", "One", "SILVER")
    clock.set(T(2034, 9, 30, 8))
    n = len(svc.events())
    q = svc.quote("M1", "I1", T(2034, 9, 30), T(2034, 10, 2))
    assert q == Decimal("119.80")
    assert len(svc.events()) == n
    bid = svc.book("M1", "I1", T(2034, 9, 30), T(2034, 10, 2))
    assert svc.booking(bid).price == Decimal("119.80")
    ev = svc.events()[-1]
    assert ev.type == "BOOKED"
    assert ev.data["price"] == Decimal("119.80")


def test_gold_weekday(svc):
    svc.add_item("I1", "tent", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    p = svc.quote("M1", "I1", T(2034, 9, 20), T(2034, 9, 22))
    assert p == Decimal("90.90")
    assert p.as_tuple().exponent == -2


def test_bronze_has_no_discount(svc):
    svc.add_item("I1", "tent", "1000.00")
    svc.add_member("M1", "One")
    assert svc.quote("M1", "I1", T(2034, 9, 20), T(2034, 9, 22)) == Decimal("98.80")


def test_silver_rounds_line_once(svc):
    svc.add_item("I1", "kayak", "1000.00")
    svc.add_member("M1", "One", "SILVER")
    # 39.75 * 3% = 1.1925 -> 1.19 ; 39.75 - 1.19 = 38.56
    assert svc.quote("M1", "I1", T(2034, 9, 19), T(2034, 9, 20)) == Decimal("38.56")
