"""Boundary tests s01_s02: pricing pipeline (S01) -> tier discount (S02)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import DomainError
from rental import pricing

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
    return Clock(dt(2031, 2, 4, 9, 0))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_tier_discount_rates():
    assert pricing.tier_discount_rate("BRONZE") == Decimal("0")
    assert pricing.tier_discount_rate("SILVER") == Decimal("0.03")
    assert pricing.tier_discount_rate("GOLD") == Decimal("0.08")


def test_price_lines_duration_then_tier_on_unrounded_values():
    lines = pricing.price_lines("camera", dt(2031, 2, 16, 9), dt(2031, 2, 19, 9), "GOLD")
    assert lines == [
        ("rental", Decimal("144.75")),
        ("duration_discount", Decimal("-10.86")),
        ("tier_discount", Decimal("-10.71")),
    ]
    assert pricing.compute_price("camera", dt(2031, 2, 16, 9), dt(2031, 2, 19, 9), "GOLD") == Decimal("123.18")


def test_bronze_has_no_tier_line():
    lines = pricing.price_lines("camera", dt(2031, 2, 16, 9), dt(2031, 2, 18, 9), "BRONZE")
    assert lines == [("rental", Decimal("96.50"))]


def test_silver_half_even_rounding():
    # 96.50 * 0.03 = 2.895 -> 2.90 (ROUND_HALF_EVEN)
    lines = pricing.price_lines("camera", dt(2031, 2, 16, 9), dt(2031, 2, 18, 9), "SILVER")
    assert lines == [("rental", Decimal("96.50")), ("tier_discount", Decimal("-2.90"))]


@pytest.mark.parametrize("tier,price", [("BRONZE", "96.50"), ("SILVER", "93.60"), ("GOLD", "88.78")])
def test_quote_uses_member_tier(svc, tier, price):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", tier)
    assert svc.quote("M1", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 18, 9)) == Decimal(price)


def test_book_charges_quoted_price_and_quote_is_read_only(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    n = len(svc.events())
    q = svc.quote("M1", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 18, 9))
    assert len(svc.events()) == n
    bid = svc.book("M1", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 18, 9))
    assert q == Decimal("88.78")
    assert svc.booking(bid).price == q
    ev = svc.events()[-1]
    assert ev.type == "BOOKED"
    assert ev.data == {"booking_id": bid, "member_id": "M1", "item_id": "I1",
                       "price": Decimal("88.78"), "auto": False}


def test_quote_errors_same_as_book(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "SILVER")
    assert code_of(svc.quote, "M1", "I1", dt(2031, 2, 18, 9), dt(2031, 2, 16, 9)) == "INVALID_PERIOD"
    assert code_of(svc.quote, "MX", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 18, 9)) == "NOT_FOUND"
    assert code_of(svc.quote, "M1", "I1", datetime(2031, 2, 16, 9), datetime(2031, 2, 18, 9)) == "INVALID_ARGUMENT"
