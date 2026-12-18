"""Boundary tests R03 -> R04 (promo codes combined with the tier discount)."""
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import rental  # noqa: E402


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


class FakeClock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return FakeClock(T(2036, 2, 17, 9, 0))


@pytest.fixture
def svc(clock):
    s = rental.RentalService(clock)
    for i in range(1, 4):
        s.add_item(f"I{i}", "camera", "100000.00")
        s.add_member(f"M{i}", f"Member {i}", "BRONZE")
    s.add_member("S", "Silver", "SILVER")
    s.add_member("G", "Gold", "GOLD")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def is_money(x):
    return isinstance(x, Decimal) and x.as_tuple().exponent == -2


MON, WED = T(2036, 2, 18, 9, 0), T(2036, 2, 20, 9, 0)


def test_percent_bronze(svc):
    assert svc.quote("M1", "I1", MON, WED, promo_code="SYFKV83") == Decimal("24.36")


def test_percent_then_gold_tier_on_net(svc):
    # 34.80 - 10.44 - 2.92 (12% of 24.36)
    assert svc.quote("G", "I1", MON, WED, promo_code="SYFKV83") == Decimal("21.44")


def test_fixed_then_silver_tier_on_net(svc):
    # 34.80 - 27.00 - 0.23 (3% of 7.80)
    assert svc.quote("S", "I1", MON, WED, promo_code="SELGU21") == Decimal("7.57")


def test_fixed_never_more_than_gross(svc, clock):
    clock.set(T(2036, 2, 27, 9, 0))
    p = svc.quote("M1", "I1", T(2036, 2, 28, 9, 0), T(2036, 2, 29, 9, 0), promo_code="YGMEC60")
    assert p == Decimal("0.00") and is_money(p)


def test_not_yet_valid(svc, clock):
    clock.set(T(2036, 2, 27, 8, 59))
    assert err(svc.quote, "M1", "I1", T(2036, 2, 28, 9, 0), T(2036, 2, 29, 9, 0), promo_code="YGMEC60") == "PROMO_INVALID"


def test_window_end_is_exclusive(svc, clock):
    clock.set(T(2036, 2, 16, 8, 59))
    # Sat 2036-02-16: 17.40 + 3.48 = 20.88, promo 6.26
    assert svc.quote("M1", "I1", T(2036, 2, 16, 10, 0), T(2036, 2, 17, 10, 0), promo_code="TZEFS44") == Decimal("14.62")
    clock.set(T(2036, 2, 16, 9, 0))
    assert err(svc.book, "M1", "I1", T(2036, 2, 16, 10, 0), T(2036, 2, 17, 10, 0), promo_code="TZEFS44") == "PROMO_INVALID"


def test_max_uses_quote_free_cancel_not_returned(svc):
    for _ in range(3):
        svc.quote("M1", "I1", MON, WED, promo_code="SELGU21")
    b1 = svc.book("M1", "I1", MON, WED, promo_code="SELGU21")
    assert svc.booking(b1).price == Decimal("7.80")
    svc.cancel(b1)
    svc.book("M2", "I2", MON, WED, promo_code="SELGU21")
    assert err(svc.book, "M3", "I3", MON, WED, promo_code="SELGU21") == "PROMO_INVALID"
    assert err(svc.quote, "M3", "I3", MON, WED, promo_code="SELGU21") == "PROMO_INVALID"
    assert svc.member_status("M3").active_bookings == 0


def test_unknown_code(svc):
    assert err(svc.book, "M1", "I1", MON, WED, promo_code="NOPE") == "PROMO_INVALID"


def test_check_order_around_promo(svc):
    assert err(svc.book, "ZZ", "I1", MON, WED, promo_code="NOPE") == "NOT_FOUND"
    assert err(svc.book, "M1", "I1", WED, MON, promo_code="NOPE") == "INVALID_PERIOD"
    assert err(svc.book, "M1", "I1", MON, WED, promo_code=123) == "INVALID_ARGUMENT"
