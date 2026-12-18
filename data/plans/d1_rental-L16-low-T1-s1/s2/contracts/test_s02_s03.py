"""Boundary tests s02_s03: tier discount is applied after the promo discount."""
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


@pytest.fixture
def svc():
    s = rental.RentalService(Clock(T(2034, 9, 18)))
    s.add_item("TENT", "tent", "1000.00")
    s.add_item("KAYAK", "kayak", "1000.00")
    s.add_item("BAG", "sleeping_bag", "1000.00")
    s.add_member("S", "Silver", "SILVER")
    s.add_member("G", "Gold", "GOLD")
    return s


def test_silver_percent_promo(svc):
    # gross 98.80, promo 24.70, tier 3% of 74.10 = 2.223 -> 2.22
    assert svc.quote("S", "TENT", T(2034, 9, 19), T(2034, 9, 21), promo_code="PXSCC76") == Decimal("71.88")


def test_gold_fixed_promo_weekend(svc):
    # gross 123.50, promo 35.50, tier 8% of 88.00 = 7.04
    assert svc.quote("G", "TENT", T(2034, 9, 23), T(2034, 9, 25), promo_code="GDMEK20") == Decimal("80.96")


def test_lines_rounded_once_each(svc):
    # rental 39.75, weekend 9.9375 -> 9.94, promo 12.421875 -> -12.42, tier 1.11796875 -> -1.12
    assert svc.quote("S", "KAYAK", T(2034, 9, 23), T(2034, 9, 24), promo_code="PXSCC76") == Decimal("36.15")


def test_fixed_promo_consumes_everything_no_tier(svc):
    p = svc.quote("G", "BAG", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20")
    assert p == Decimal("0.00")
    assert p.as_tuple().exponent == -2


def test_book_matches_quote(svc):
    q = svc.quote("G", "TENT", T(2034, 9, 23), T(2034, 9, 25), promo_code="PXSCC76")
    bid = svc.book("G", "TENT", T(2034, 9, 23), T(2034, 9, 25), promo_code="PXSCC76")
    assert svc.booking(bid).price == q
