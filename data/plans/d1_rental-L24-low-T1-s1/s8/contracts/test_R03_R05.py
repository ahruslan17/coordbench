"""Boundary R03 -> R05: only the larger of promo and duration discount applies."""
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
    s = rental.RentalService(Clock(U(2033, 2, 11, 9)))
    s.add_item("I1", "city_bike", "1000.00")
    s.add_member("M1", "One", "BRONZE")
    return s


def test_percent_promo_without_duration(svc):
    assert svc.quote("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="YFFCK24") == Decimal("21.16")


def test_promo_larger_than_duration(svc):
    # 4 days: duration 7.5% < promo 15% of 45.65 = 6.8475
    assert svc.quote("M1", "I1", U(2033, 3, 3, 9), U(2033, 3, 7, 9), promo_code="YFFCK24") == Decimal("38.80")
    # 8 days: fixed 18.50 > duration 13.0725
    assert svc.quote("M1", "I1", U(2033, 3, 3, 9), U(2033, 3, 11, 9), promo_code="TJTMH78") == Decimal("68.65")


def test_duration_larger_or_equal_wins(svc):
    assert svc.quote("M1", "I1", U(2033, 3, 3, 9), U(2033, 3, 17, 9), promo_code="YFFCK24") == Decimal("115.16")
    assert svc.quote("M1", "I1", U(2033, 3, 3, 9), U(2033, 3, 11, 9), promo_code="YFFCK24") == Decimal("74.08")


def test_fixed_promo_capped_at_gross(svc):
    p = svc.quote("M1", "I1", U(2033, 2, 14, 9), U(2033, 2, 15, 9), promo_code="TJTMH78")
    assert p == Decimal("0.00")
    assert p.as_tuple().exponent == -2


def test_fixed_example(svc):
    assert svc.quote("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78") == Decimal("6.40")
