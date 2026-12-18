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


@pytest.mark.parametrize("category,deposit", [("camera", "80.00"), ("lens", "375.00"), ("drone", "55.00")])
def test_deposit_held_and_refunded(category, deposit):
    c = Clock(T(2036, 2, 10, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", category, "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2036, 2, 13, 9), T(2036, 2, 14, 9))
    c.t = T(2036, 2, 13, 9)
    svc.pick_up(bid)
    c.t = T(2036, 2, 14, 9)
    st = svc.return_item(bid)
    assert st.booking_id == bid
    assert st.charges == {}
    assert st.deposit_refund == Decimal(deposit)
    assert st.deposit_refund.as_tuple().exponent == -2
    assert st.debt_added == Decimal("0.00")
    assert svc.member_status("M1").debt == Decimal("0.00")


def test_pick_up_outside_period_is_invalid_state():
    c = Clock(T(2036, 2, 10, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2036, 2, 13, 9), T(2036, 2, 14, 9))
    with pytest.raises(rental.DomainError) as ei:
        svc.pick_up(bid)
    assert ei.value.code == "INVALID_STATE"
