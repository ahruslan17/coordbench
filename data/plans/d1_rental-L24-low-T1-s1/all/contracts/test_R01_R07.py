"""Boundary R01 -> R07: late fee appears in Settlement.charges."""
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


def run(return_at):
    c = Clock(U(2033, 3, 1, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "100000.00")
    s.add_member("M1", "One", "BRONZE")
    bid = s.book("M1", "I1", U(2033, 3, 23, 9), U(2033, 3, 24, 9))
    c.t = U(2033, 3, 23, 9)
    s.pick_up(bid)
    c.t = return_at
    return s.return_item(bid)


def test_exactly_at_end_is_not_late():
    assert run(U(2033, 3, 24, 9)).charges == {}


@pytest.mark.parametrize("at,fee", [
    (U(2033, 3, 24, 9, 1), "4.50"),
    (U(2033, 3, 25, 9, 1), "9.00"),
    (U(2033, 3, 26, 9, 1), "17.50"),
    (U(2033, 3, 31, 9, 1), "74.00"),
])
def test_marginal_brackets(at, fee):
    st = run(at)
    assert st.charges == {"late_fee": Decimal(fee)}
    assert st.charges["late_fee"].as_tuple().exponent == -2
