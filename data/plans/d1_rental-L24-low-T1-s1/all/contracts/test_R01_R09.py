"""Boundary R01 -> R09: refund policy plugged into cancel()."""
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


def setup(now):
    c = Clock(now)
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "1000.00")
    s.add_member("M1", "One", "BRONZE")
    return s, c


@pytest.mark.parametrize("now,refund", [
    (U(2033, 4, 28, 9), "16.60"),
    (U(2033, 5, 1, 21), "8.30"),
    (U(2033, 5, 1, 22), "0.00"),
])
def test_notice_thresholds(now, refund):
    s, c = setup(now)
    bid = s.book("M1", "I1", U(2033, 5, 2, 9), U(2033, 5, 4, 9))
    r = s.cancel(bid)
    assert r == Decimal(refund)
    assert r.as_tuple().exponent == -2
    ev = s.events()[-1]
    assert ev.type == "CANCELLED"
    assert ev.data == {"booking_id": bid, "refund": Decimal(refund), "reason": "member"}
    assert s.booking(bid).status == "CANCELLED"


def test_half_even_rounding_of_refund():
    s, c = setup(U(2033, 2, 20, 21))
    bid = s.book("M1", "I1", U(2033, 2, 21, 9), U(2033, 2, 23, 9))
    assert s.cancel(bid) == Decimal("10.38")


def test_after_start_and_state_errors():
    s, c = setup(U(2033, 2, 11, 9))
    bid = s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    c.t = U(2033, 2, 12, 10)
    assert s.cancel(bid) == Decimal("0.00")
    with pytest.raises(rental.DomainError) as ei:
        s.cancel(bid)
    assert ei.value.code == "INVALID_STATE"
    with pytest.raises(rental.DomainError) as ei:
        s.cancel("B42")
    assert ei.value.code == "NOT_FOUND"
