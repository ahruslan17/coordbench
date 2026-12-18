"""Boundary tests R01 -> R02 (weekend surcharge on the core pricing pipeline)."""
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
    s.add_member("M1", "Member One", "BRONZE")
    return s


def is_money(x):
    return isinstance(x, Decimal) and x.as_tuple().exponent == -2


def test_saturday_one_day(svc):
    p = svc.quote("M1", "I1", T(2036, 2, 23, 9, 0), T(2036, 2, 24, 9, 0))
    assert p == Decimal("20.88") and is_money(p)


def test_saturday_and_sunday(svc):
    assert svc.quote("M1", "I1", T(2036, 2, 23, 9, 0), T(2036, 2, 25, 9, 0)) == Decimal("41.76")


def test_weekdays_have_no_surcharge(svc):
    assert svc.quote("M1", "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 21, 9, 0)) == Decimal("34.80")


def test_surcharge_uses_seasonal_rate(svc):
    # Sat 2036-04-05 is a high-season weekend day: 21.75 + 4.35
    assert svc.quote("M1", "I1", T(2036, 4, 5, 9, 0), T(2036, 4, 6, 9, 0)) == Decimal("26.10")


def test_starting_instant_decides(svc):
    # one rental day starting Friday 23:00 -> no surcharge even though it ends on Saturday
    assert svc.quote("M1", "I1", T(2036, 2, 22, 23, 0), T(2036, 2, 23, 23, 0)) == Decimal("17.40")


def test_partial_second_day_on_saturday(svc):
    # Fri 09:00 -> Sat 10:00 = 2 rental days, the second starts Sat 09:00
    assert svc.quote("M1", "I1", T(2036, 2, 22, 9, 0), T(2036, 2, 23, 10, 0)) == Decimal("38.28")


def test_booked_price_matches_quote(svc):
    bid = svc.book("M1", "I1", T(2036, 2, 23, 9, 0), T(2036, 2, 24, 9, 0))
    assert svc.booking(bid).price == Decimal("20.88")
    booked = [e for e in svc.events() if e.type == "BOOKED"]
    assert booked[-1].data["price"] == Decimal("20.88")
