"""Boundary R01 -> R18: utilization from pick-up/return timestamps."""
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
    s.add_item("I1", "city_bike", "100000.00")
    s.add_item("I2", "city_bike", "100000.00")
    s.add_member("M1", "One", "GOLD")
    return s, c


DAY = (U(2033, 2, 12, 9), U(2033, 2, 13, 9))


def test_returned_and_never_rented(env):
    s, c = env
    bid = s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    c.t = U(2033, 2, 12, 9)
    s.pick_up(bid)
    c.t = U(2033, 2, 12, 21)
    s.return_item(bid)
    rep = s.report("utilization", DAY)
    assert rep == {"I1": Decimal("0.5000"), "I2": Decimal("0.0000")}
    assert rep["I1"].as_tuple().exponent == -4
    assert rep["I2"].as_tuple().exponent == -4


def test_open_rental_counts_to_now(env):
    s, c = env
    bid = s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 16, 9))
    c.t = U(2033, 2, 12, 9)
    s.pick_up(bid)
    c.t = U(2033, 2, 12, 17)
    assert s.report("utilization", DAY)["I1"] == Decimal("0.3333")


def test_report_errors(env):
    s, c = env
    with pytest.raises(rental.DomainError) as ei:
        s.report("nonsense", DAY)
    assert ei.value.code == "INVALID_ARGUMENT"
    with pytest.raises(rental.DomainError) as ei:
        s.report("utilization", (datetime(2033, 2, 12, 9), datetime(2033, 2, 13, 9)))
    assert ei.value.code == "INVALID_ARGUMENT"
