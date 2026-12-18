"""Boundary tests R01 -> R03 (tier discount on the core pricing pipeline)."""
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
    s.add_item("I1", "camera", "100000.00")
    s.add_item("L1", "lens", "100000.00")
    s.add_member("B", "Bronze", "BRONZE")
    s.add_member("S", "Silver", "SILVER")
    s.add_member("G", "Gold", "GOLD")
    return s


def is_money(x):
    return isinstance(x, Decimal) and x.as_tuple().exponent == -2


@pytest.mark.parametrize("member,expected", [("B", "38.28"), ("S", "37.13"), ("G", "33.69")])
def test_tier_discount_after_weekend_surcharge(svc, member, expected):
    p = svc.quote(member, "I1", T(2036, 2, 29, 9, 0), T(2036, 3, 2, 9, 0))
    assert p == Decimal(expected) and is_money(p)


@pytest.mark.parametrize("member,expected", [("B", "17.40"), ("S", "16.88"), ("G", "15.31")])
def test_tier_discount_weekday(svc, member, expected):
    assert svc.quote(member, "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0)) == Decimal(expected)


def test_gold_lens_two_days(svc):
    assert svc.quote("G", "L1", T(2036, 2, 19, 9, 0), T(2036, 2, 21, 9, 0)) == Decimal("104.46")


def test_gold_high_season(svc):
    # 21.75 - 2.61
    assert svc.quote("G", "I1", T(2036, 4, 1, 9, 0), T(2036, 4, 2, 9, 0)) == Decimal("19.14")


def test_quote_has_no_side_effects(svc):
    before = len(svc.events())
    svc.quote("G", "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0))
    assert len(svc.events()) == before
    assert svc.member_status("G").active_bookings == 0
    bid = svc.book("G", "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0))
    assert bid == "B1"
    assert svc.booking(bid).price == Decimal("15.31")
