"""Boundary R01 -> R06: deposit held at pick-up and refunded through the Settlement."""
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
    c = Clock(U(2033, 3, 1, 9))
    s = rental.RentalService(c)
    s.add_item("C", "city_bike", "1000.00")
    s.add_item("M", "mountain_bike", "1000.00")
    s.add_item("E", "e_bike", "1000.00")
    s.add_member("G", "Gold", "GOLD")
    return s, c


@pytest.mark.parametrize("item,deposit", [("C", "125.00"), ("M", "430.00"), ("E", "465.00")])
def test_deposit_refunded_on_clean_return(env, item, deposit):
    s, c = env
    bid = s.book("G", item, U(2033, 3, 14, 9), U(2033, 3, 15, 9))
    c.t = U(2033, 3, 14, 9)
    s.pick_up(bid)
    c.t = U(2033, 3, 15, 9)
    st = s.return_item(bid)
    assert st.booking_id == bid
    assert st.charges == {}
    assert st.deposit_refund == Decimal(deposit)
    assert st.deposit_refund.as_tuple().exponent == -2
    assert st.debt_added == Decimal("0.00")
    assert st.debt_added.as_tuple().exponent == -2
    assert s.booking(bid).status == "RETURNED"


def test_pick_up_state_errors(env):
    s, c = env
    bid = s.book("G", "C", U(2033, 3, 14, 9), U(2033, 3, 15, 9))
    with pytest.raises(rental.DomainError) as ei:
        s.pick_up(bid)  # before start
    assert ei.value.code == "INVALID_STATE"
    with pytest.raises(rental.DomainError) as ei:
        s.return_item(bid)  # not picked up
    assert ei.value.code == "INVALID_STATE"
    with pytest.raises(rental.DomainError) as ei:
        s.pick_up("B999")
    assert ei.value.code == "NOT_FOUND"


def test_returned_event_carries_settlement(env):
    s, c = env
    bid = s.book("G", "C", U(2033, 3, 14, 9), U(2033, 3, 15, 9))
    c.t = U(2033, 3, 14, 9)
    s.pick_up(bid)
    c.t = U(2033, 3, 15, 9)
    s.return_item(bid)
    ev = [e for e in s.events() if e.type == "RETURNED"][-1]
    assert ev.data["booking_id"] == bid
    assert ev.data["deposit_refund"] == Decimal("125.00")
    assert ev.data["debt_added"] == Decimal("0.00")
    assert ev.data["charges"] == {}
