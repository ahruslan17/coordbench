from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_shortfall_becomes_debt_and_can_be_paid():
    c = Clock(T(2036, 4, 1, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2036, 4, 12, 9), T(2036, 4, 13, 9))
    c.t = T(2036, 4, 12, 9)
    svc.pick_up(bid)
    c.t = T(2036, 4, 18, 10, 1)
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": Decimal("95.00")}
    assert st.deposit_refund == Decimal("0.00")
    assert st.debt_added == Decimal("15.00")
    assert svc.member_status("M1").debt == Decimal("15.00")
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.pay_debt("M1", "15.01")
    assert ei.value.code == "INVALID_ARGUMENT"
    assert len(svc.events()) == n
    assert svc.pay_debt("M1", "5.00") == Decimal("10.00")
    assert svc.events()[-1].type == "DEBT_PAID"
