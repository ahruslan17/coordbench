"""Boundary R04 -> R05: tier after promo; promo usage counting and check order."""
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
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    for i in ("I1", "I2", "I3"):
        s.add_item(i, "city_bike", "1000.00")
    s.add_member("G", "Gold", "GOLD")
    return s, c


def code_of(fn):
    with pytest.raises(rental.DomainError) as ei:
        fn()
    return ei.value.code


def test_tier_applies_after_promo(env):
    s, c = env
    assert s.quote("G", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="YFFCK24") == Decimal("19.04")
    assert s.quote("G", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78") == Decimal("5.76")


def test_usage_counted_on_book_only(env):
    s, c = env
    for _ in range(3):
        s.quote("G", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")
    b1 = s.book("G", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")
    s.book("G", "I2", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")
    s.cancel(b1)
    assert code_of(lambda: s.book("G", "I3", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")) == "PROMO_INVALID"
    assert code_of(lambda: s.quote("G", "I3", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")) == "PROMO_INVALID"


def test_failed_book_does_not_consume_use(env):
    s, c = env
    s.book("G", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9))
    assert code_of(lambda: s.book("G", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")) == "ITEM_UNAVAILABLE"
    s.book("G", "I2", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")
    s.book("G", "I3", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")


def test_check_order_and_window(env):
    s, c = env
    assert code_of(lambda: s.book("G", "I1", U(2033, 2, 14, 9), U(2033, 2, 12, 9), promo_code="NOPE")) == "INVALID_PERIOD"
    assert code_of(lambda: s.book("X", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="NOPE")) == "NOT_FOUND"
    s.book("G", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9))
    assert code_of(lambda: s.book("G", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="NOPE")) == "PROMO_INVALID"
    c.t = U(2033, 2, 10, 9)  # KHNJP21 valid_to is exclusive
    assert code_of(lambda: s.quote("G", "I2", U(2033, 2, 10, 10), U(2033, 2, 11, 10), promo_code="KHNJP21")) == "PROMO_INVALID"
    c.t = U(2033, 2, 10, 8, 59)
    assert s.quote("G", "I2", U(2033, 2, 10, 10), U(2033, 2, 11, 10), promo_code="KHNJP21") > Decimal("0.00")
