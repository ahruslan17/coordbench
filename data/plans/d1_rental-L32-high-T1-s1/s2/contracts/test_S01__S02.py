"""Boundary tests S01 -> S02 (pricing engine -> weekend surcharge)."""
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


def test_single_saturday_surcharge(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    p = svc.quote("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 16, 9))
    assert p == Decimal("37.89")
    assert isinstance(p, Decimal) and p.as_tuple().exponent == -2


def test_saturday_and_sunday(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    assert svc.quote("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 17, 9)) == Decimal("75.79")


def test_weekend_surcharge_uses_seasonal_rate(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    # Sat 2031-07-05: rental 39.6175 -> 39.62, surcharge 3.96175 -> 3.96
    assert svc.quote("M1", "I1", dt(2031, 7, 5, 9), dt(2031, 7, 6, 9)) == Decimal("43.58")


def test_weekday_has_no_surcharge(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    assert svc.quote("M1", "I1", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9)) == Decimal("34.45")


def test_quote_read_only_and_book_event(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    n = len(svc.events())
    svc.quote("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 17, 9))
    assert len(svc.events()) == n
    bid = svc.book("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 17, 9))
    assert bid == "B1"
    assert svc.booking(bid).price == Decimal("75.79")
    evs = svc.events()
    assert [e.seq for e in evs] == [1, 2, 3]
    assert [e.type for e in evs] == ["ITEM_ADDED", "MEMBER_ADDED", "BOOKED"]
    assert evs[-1].data == {"booking_id": "B1", "member_id": "M1", "item_id": "I1",
                            "price": Decimal("75.79"), "auto": False}
    assert svc.events(2)[0].seq == 3
