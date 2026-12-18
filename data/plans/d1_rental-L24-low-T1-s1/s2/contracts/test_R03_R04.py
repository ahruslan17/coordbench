"""Boundary R03 -> R04: tier discount applies to the amount after the duration discount."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental


def U(*a):
    return datetime(*a, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


@pytest.fixture
def svc():
    s = rental.RentalService(Clock(U(2033, 2, 13, 8)))
    s.add_item("I1", "city_bike", "1000.00")
    s.add_member("B", "Bronze", "BRONZE")
    s.add_member("S", "Silver", "SILVER")
    s.add_member("G", "Gold", "GOLD")
    return s


def test_tier_without_duration(svc):
    assert svc.quote("S", "I1", U(2033, 2, 23, 9), U(2033, 2, 25, 9)) == Decimal("19.30")
    assert svc.quote("G", "I1", U(2033, 2, 23, 9), U(2033, 2, 25, 9)) == Decimal("18.67")
    assert svc.quote("G", "I1", U(2033, 2, 13, 9), U(2033, 2, 14, 9)) == Decimal("11.22")


def test_tier_after_duration(svc):
    # 4 days Thu 03-03..Mon 03-07: gross 45.65, duration 3.42375, rest 42.22625
    assert svc.quote("B", "I1", U(2033, 3, 3, 9), U(2033, 3, 7, 9)) == Decimal("42.23")
    assert svc.quote("S", "I1", U(2033, 3, 3, 9), U(2033, 3, 7, 9)) == Decimal("39.27")
    assert svc.quote("G", "I1", U(2033, 3, 3, 9), U(2033, 3, 7, 9)) == Decimal("38.01")
