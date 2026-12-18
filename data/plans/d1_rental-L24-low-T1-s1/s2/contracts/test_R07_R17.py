"""Boundary R07 -> R17: late fee exceeding the deposit creates debt that can be paid."""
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


def test_debt_and_pay_debt():
    c = Clock(U(2033, 5, 1, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "100000.00")
    s.add_member("M1", "One", "BRONZE")
    bid = s.book("M1", "I1", U(2033, 5, 12, 9), U(2033, 5, 13, 9))
    c.t = U(2033, 5, 12, 9)
    s.pick_up(bid)
    c.t = U(2033, 5, 23, 9, 1)
    st = s.return_item(bid)
    assert st.charges == {"late_fee": Decimal("141.50")}
    assert (st.deposit_refund, st.debt_added) == (Decimal("0.00"), Decimal("16.50"))
    ev = [e for e in s.events() if e.type == "RETURNED"][-1]
    assert ev.data["debt_added"] == Decimal("16.50")
    for bad in ("0", "-1", "16.51", 1.5):
        with pytest.raises(rental.DomainError) as ei:
            s.pay_debt("M1", bad)
        assert ei.value.code == "INVALID_ARGUMENT"
    with pytest.raises(rental.DomainError) as ei:
        s.pay_debt("NOPE", "1.00")
    assert ei.value.code == "NOT_FOUND"
    rest = s.pay_debt("M1", "6.50")
    assert rest == Decimal("10.00") and rest.as_tuple().exponent == -2
    assert s.events()[-1].type == "DEBT_PAID"
    assert s.pay_debt("M1", Decimal("10.00")) == Decimal("0.00")
    assert s.member_status("M1").debt == Decimal("0.00")
