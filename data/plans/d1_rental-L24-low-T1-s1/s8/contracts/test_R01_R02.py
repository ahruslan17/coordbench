"""Boundary R01 -> R02: seasonal day rate feeds the weekend surcharge line."""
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
def env():
    c = Clock(U(2033, 1, 10, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "1000.00")
    s.add_member("M1", "One", "BRONZE")
    return s, c


def test_weekend_in_season_uses_seasonal_rate(env):
    s, c = env
    p = s.quote("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    assert p == Decimal("12.46")
    assert p.as_tuple().exponent == -2


def test_weekend_out_of_season(env):
    s, c = env
    # Sat 2033-01-15: 8.30 + 20% = 9.96
    assert s.quote("M1", "I1", U(2033, 1, 15, 9), U(2033, 1, 16, 9)) == Decimal("9.96")


def test_weekday_no_surcharge(env):
    s, c = env
    assert s.quote("M1", "I1", U(2033, 1, 31, 9), U(2033, 2, 1, 9)) == Decimal("8.30")


def test_two_weekend_days_and_book_price(env):
    s, c = env
    n = len(s.events())
    assert s.quote("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9)) == Decimal("24.90")
    assert len(s.events()) == n  # quote changes nothing
    bid = s.book("M1", "I1", U(2033, 2, 13, 9), U(2033, 2, 15, 9))
    assert bid == "B1"
    assert s.booking(bid).price == Decimal("22.83")


def test_naive_datetime_rejected(env):
    s, c = env
    with pytest.raises(rental.DomainError) as ei:
        s.quote("M1", "I1", datetime(2033, 2, 12, 9), U(2033, 2, 13, 9))
    assert ei.value.code == "INVALID_ARGUMENT"
