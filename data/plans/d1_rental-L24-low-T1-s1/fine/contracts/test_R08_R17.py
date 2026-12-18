"""Boundary R08 -> R17: damage fee settled against the deposit."""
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


@pytest.mark.parametrize("value,at,charges,refund,debt", [
    ("833.33", U(2033, 5, 13, 9), {"damage_fee": "125.00"}, "0.00", "0.00"),
    ("1000.00", U(2033, 5, 13, 9), {"damage_fee": "150.00"}, "0.00", "25.00"),
    ("1000.00", U(2033, 5, 13, 9, 1), {"late_fee": "4.50", "damage_fee": "150.00"}, "0.00", "29.50"),
    ("100.00", U(2033, 5, 13, 9), {"damage_fee": "15.00"}, "110.00", "0.00"),
])
def test_damage_settlement(value, at, charges, refund, debt):
    c = Clock(U(2033, 5, 1, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", value)
    s.add_member("M1", "One", "BRONZE")
    bid = s.book("M1", "I1", U(2033, 5, 12, 9), U(2033, 5, 13, 9))
    c.t = U(2033, 5, 12, 9)
    s.pick_up(bid)
    c.t = at
    st = s.return_item(bid, damaged=True)
    assert st.charges == {k: Decimal(v) for k, v in charges.items()}
    assert st.deposit_refund == Decimal(refund)
    assert st.debt_added == Decimal(debt)
    assert s.member_status("M1").debt == Decimal(debt)
