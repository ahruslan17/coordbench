"""Boundary tests s01_s04: deposit held at pick-up and refunded at return."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental


def T(y, mo, d, h=9, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return Clock(T(2034, 9, 18))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


@pytest.mark.parametrize("category,deposit", [("tent", "210.00"), ("kayak", "80.00"), ("sleeping_bag", "430.00")])
def test_deposit_refund_per_category(svc, clock, category, deposit):
    svc.add_item("I1", category, "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    assert svc.member_status("M1").debt == Decimal("0.00")
    clock.set(T(2034, 9, 20))
    st = svc.return_item(bid)
    assert st.booking_id == bid
    assert st.charges == {}
    assert st.deposit_refund == Decimal(deposit)
    assert st.deposit_refund.as_tuple().exponent == -2
    assert st.debt_added == Decimal("0.00")
    assert st.debt_added.as_tuple().exponent == -2
    assert svc.member_status("M1").debt == Decimal("0.00")
    ev = svc.events()[-1]
    assert ev.type == "RETURNED"
    assert ev.data["deposit_refund"] == Decimal(deposit)
    assert ev.data["debt_added"] == Decimal("0.00")


def test_early_return_refunds_deposit(svc, clock):
    svc.add_item("I1", "kayak", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 21))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    clock.set(T(2034, 9, 20))
    assert svc.return_item(bid).deposit_refund == Decimal("80.00")


def test_pick_up_records_only_picked_up(svc, clock):
    svc.add_item("I1", "tent", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    n = len(svc.events())
    svc.pick_up(bid)
    evs = svc.events(n)
    assert [e.type for e in evs] == ["PICKED_UP"]
    assert evs[0].data == {"booking_id": bid}
