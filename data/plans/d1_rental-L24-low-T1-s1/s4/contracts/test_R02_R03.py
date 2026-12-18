"""Boundary R02 -> R03: duration discount is a percentage of rental + weekend (unrounded)."""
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
    s = rental.RentalService(Clock(U(2033, 3, 3, 8)))
    s.add_item("I1", "city_bike", "1000.00")
    s.add_member("M1", "One", "BRONZE")
    return s


@pytest.mark.parametrize("end,price", [
    (U(2033, 3, 6, 9), "33.20"),   # 3 days, no discount
    (U(2033, 3, 7, 9), "42.23"),   # 4 days, 7.5% of 45.65
    (U(2033, 3, 11, 9), "74.08"),  # 8 days, 15% of 87.15
    (U(2033, 3, 17, 9), "115.16"),  # 14 days, 25% of 153.55
])
def test_duration_steps(svc, end, price):
    p = svc.quote("M1", "I1", U(2033, 3, 3, 9), end)
    assert p == Decimal(price)
    assert p.as_tuple().exponent == -2
