"""Boundary tests s01_s03: pick-up/return pipeline (S01) -> deposits (S03)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import DomainError
from rental import catalog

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
    return Clock(dt(2031, 2, 4, 9, 0))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_deposit_table():
    assert catalog.DEPOSIT == {"camera": Decimal("445.00"), "lens": Decimal("195.00"), "drone": Decimal("95.00")}


@pytest.mark.parametrize("cat,dep", [("camera", "445.00"), ("lens", "195.00"), ("drone", "95.00")])
def test_deposit_returned_in_full(svc, clock, cat, dep):
    svc.add_item("I1", cat, "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 3, 7, 9), dt(2031, 3, 8, 9))
    clock.set(dt(2031, 3, 7, 9))
    svc.pick_up(bid)
    assert svc.events()[-1].type == "PICKED_UP"
    assert svc.events()[-1].data == {"booking_id": bid}
    clock.set(dt(2031, 3, 8, 9))
    st = svc.return_item(bid)
    assert st.booking_id == bid
    assert st.charges == {}
    assert st.deposit_refund == Decimal(dep)
    assert st.debt_added == Decimal("0.00")
    ev = svc.events()[-1]
    assert ev.type == "RETURNED"
    assert ev.data == {"booking_id": bid, "charges": {}, "deposit_refund": Decimal(dep),
                       "debt_added": Decimal("0.00")}


def test_cancel_refunds_price_only(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 3, 7, 9), dt(2031, 3, 8, 9))
    assert svc.cancel(bid) == Decimal("48.25")


def test_rejected_pick_up_holds_nothing(svc, clock):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 3, 7, 9), dt(2031, 3, 8, 9))
    n = len(svc.events())
    assert code_of(svc.pick_up, bid) == "INVALID_STATE"  # before start
    assert len(svc.events()) == n
    assert svc.booking(bid).status == "BOOKED"
    clock.set(dt(2031, 3, 7, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 3, 7, 18))
    assert svc.return_item(bid).deposit_refund == Decimal("445.00")
