"""Boundary R17 -> R24: branch fee is covered by the deposit like any other charge."""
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


@pytest.mark.parametrize("value,damaged,charges,refund,debt", [
    ("100000.00", False, {"branch_fee": "17.50"}, "107.50", "0.00"),
    ("1000.00", True, {"damage_fee": "150.00", "branch_fee": "17.50"}, "0.00", "42.50"),
])
def test_branch_fee_settlement(value, damaged, charges, refund, debt):
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", value)
    s.add_member("M1", "One", "GOLD")
    bid = s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    c.t = U(2033, 2, 12, 9)
    s.pick_up(bid)
    c.t = U(2033, 2, 13, 5)
    st = s.return_item(bid, damaged=damaged, branch_id="station")
    assert st.charges == {k: Decimal(v) for k, v in charges.items()}
    assert st.deposit_refund == Decimal(refund)
    assert st.debt_added == Decimal(debt)
    assert s.item_branch("I1") == "station"
