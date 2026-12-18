"""Boundary tests S03 -> S05 (duration discount vs promo codes)."""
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


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_percent_and_fixed(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    assert svc.quote("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9), promo_code="YUGYP75") == Decimal("63.66")
    assert svc.quote("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9), promo_code="GQVYB50") == Decimal("61.34")


def test_larger_of_promo_and_duration(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    # 4 days: promo 12% beats duration 7.5%
    assert svc.quote("M1", "I1", dt(2031, 3, 5, 9), dt(2031, 3, 9, 9), promo_code="YUGYP75") == Decimal("124.29")
    # 7 days: duration 15% beats promo 12%
    assert svc.quote("M1", "I1", dt(2031, 3, 5, 9), dt(2031, 3, 12, 9), promo_code="YUGYP75") == Decimal("210.83")


def test_invalid_codes_and_check_order(svc, clock):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    assert code_of(svc.quote, "M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9), promo_code="NOPE") == "PROMO_INVALID"
    # XNXHJ43 starts 2031-02-23
    assert code_of(svc.quote, "M1", "I1", dt(2031, 2, 24, 9), dt(2031, 2, 25, 9), promo_code="XNXHJ43") == "PROMO_INVALID"
    # INVALID_PERIOD is checked before the promo code
    assert code_of(svc.quote, "M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 14, 9), promo_code="NOPE") == "INVALID_PERIOD"
    clock.set(dt(2031, 2, 12, 9))
    assert code_of(svc.book, "M1", "I1", dt(2031, 2, 12, 10), dt(2031, 2, 13, 10), promo_code="GXZQB55") == "PROMO_INVALID"
    clock.set(dt(2031, 2, 12, 8, 59))
    assert svc.quote("M1", "I1", dt(2031, 2, 12, 10), dt(2031, 2, 13, 10), promo_code="GXZQB55") == Decimal("17.23")


def test_use_counting(svc):
    for i in range(1, 4):
        svc.add_item(f"I{i}", "camera", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    for _ in range(3):
        svc.quote("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9), promo_code="GQVYB50")
    b1 = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9), promo_code="GQVYB50")
    svc.book("M1", "I2", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9), promo_code="GQVYB50")
    svc.cancel(b1)
    n = len(svc.events())
    assert code_of(svc.book, "M1", "I3", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9), promo_code="GQVYB50") == "PROMO_INVALID"
    assert len(svc.events()) == n
