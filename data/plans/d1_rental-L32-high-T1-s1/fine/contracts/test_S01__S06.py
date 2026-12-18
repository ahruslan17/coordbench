"""Boundary tests S01 -> S06 (pick-up/return pipeline -> deposits)."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental

UTC = timezone.utc


def dt(*a):
    return datetime(*a, tzinfo=UTC)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return Clock(dt(2031, 2, 13, 9))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


@pytest.mark.parametrize("category, deposit", [
    ("camera", "440.00"), ("lens", "150.00"), ("drone", "380.00"),
])
def test_deposit_returned_on_clean_return(svc, clock, category, deposit):
    svc.add_item("I1", category, "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 3, 16, 9), dt(2031, 3, 17, 9))
    clock.set(dt(2031, 3, 16, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 3, 17, 9))
    st = svc.return_item(bid)
    assert st.booking_id == bid
    assert st.charges == {}
    assert st.deposit_refund == Decimal(deposit)
    assert st.debt_added == Decimal("0.00")
    assert st.debt_added.as_tuple().exponent == -2
    ev = svc.events()[-1]
    assert ev.type == "RETURNED"
    assert ev.data == {"booking_id": bid, "charges": {}, "deposit_refund": Decimal(deposit),
                       "debt_added": Decimal("0.00")}


def test_pick_up_and_return_state_errors(svc, clock):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 3, 16, 9), dt(2031, 3, 17, 9))
    n = len(svc.events())
    assert code_of(svc.pick_up, bid) == "INVALID_STATE"          # before start
    assert code_of(svc.return_item, bid) == "INVALID_STATE"      # not picked up
    assert code_of(svc.pick_up, "B99") == "NOT_FOUND"
    assert code_of(svc.return_item, "B99") == "NOT_FOUND"
    clock.set(dt(2031, 3, 17, 9))
    assert code_of(svc.pick_up, bid) == "INVALID_STATE"          # at end
    assert len(svc.events()) == n
    clock.set(dt(2031, 3, 16, 9))
    svc.pick_up(bid)
    assert svc.booking(bid).status == "PICKED_UP"
    assert svc.item_status("I1") == "RENTED"
    assert code_of(svc.pick_up, bid) == "INVALID_STATE"
    assert code_of(svc.return_item, bid, damaged="yes") == "INVALID_ARGUMENT"
    clock.set(dt(2031, 3, 16, 20))
    svc.return_item(bid)
    assert svc.booking(bid).status == "RETURNED"
    assert svc.item_status("I1") == "AVAILABLE"
    assert code_of(svc.return_item, bid) == "INVALID_STATE"
    assert [e.type for e in svc.events()][-2:] == ["PICKED_UP", "RETURNED"]


def test_cancelled_booking_has_no_deposit(svc, clock):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 3, 16, 9), dt(2031, 3, 17, 9))
    svc.cancel(bid)
    assert svc.booking(bid).status == "CANCELLED"
    assert code_of(svc.pick_up, bid) == "INVALID_STATE"
