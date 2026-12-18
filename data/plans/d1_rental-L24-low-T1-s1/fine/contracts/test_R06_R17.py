"""Boundary R06 -> R17: the category deposit absorbs charges before debt."""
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


def late_return(category, at):
    c = Clock(U(2033, 5, 1, 9))
    s = rental.RentalService(c)
    s.add_item("I1", category, "100000.00")
    s.add_member("M1", "One", "BRONZE")
    bid = s.book("M1", "I1", U(2033, 5, 12, 9), U(2033, 5, 13, 9))
    c.t = U(2033, 5, 12, 9)
    s.pick_up(bid)
    c.t = at
    return s, s.return_item(bid)


@pytest.mark.parametrize("category,at,refund,debt", [
    ("city_bike", U(2033, 5, 13, 9, 1), "120.50", "0.00"),
    ("city_bike", U(2033, 5, 23, 9, 1), "0.00", "16.50"),
    ("mountain_bike", U(2033, 5, 23, 9, 1), "288.50", "0.00"),
])
def test_deposit_covers_charges(category, at, refund, debt):
    s, st = late_return(category, at)
    assert st.deposit_refund == Decimal(refund)
    assert st.debt_added == Decimal(debt)
    assert st.deposit_refund.as_tuple().exponent == -2
    assert st.debt_added.as_tuple().exponent == -2
    assert s.member_status("M1").debt == Decimal(debt)
