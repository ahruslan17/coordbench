"""Boundary tests S30 -> S32 (returns to another branch)."""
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


def _picked(svc, clock, value="100000.00", tier="GOLD"):
    svc.add_item("I1", "camera", value)
    svc.add_member("M1", "One", tier)
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(bid)
    return bid


def test_branch_fee_and_move(svc, clock):
    svc.add_member("M2", "Two", "GOLD")
    bid = _picked(svc, clock)
    later = svc.book("M2", "I1", dt(2031, 2, 20, 9), dt(2031, 2, 21, 9))
    clock.set(dt(2031, 2, 15, 5))
    st = svc.return_item(bid, branch_id="central")
    assert st.charges == {"branch_fee": Decimal("12.50")}
    assert st.deposit_refund == Decimal("427.50")
    assert svc.item_branch("I1") == "central"
    assert svc.booking(later).status == "BOOKED"
    assert svc.events()[-1].data["charges"] == {"branch_fee": Decimal("12.50")}


def test_own_branch_no_fee(svc, clock):
    bid = _picked(svc, clock)
    clock.set(dt(2031, 2, 15, 5))
    st = svc.return_item(bid, branch_id="old_town")
    assert st.charges == {}
    assert svc.item_branch("I1") == "old_town"


def test_unknown_branch_changes_nothing(svc, clock):
    bid = _picked(svc, clock)
    clock.set(dt(2031, 2, 15, 5))
    n = len(svc.events())
    assert code_of(svc.return_item, bid, branch_id="nowhere") == "NOT_FOUND"
    assert len(svc.events()) == n
    assert svc.booking(bid).status == "PICKED_UP"
    assert svc.item_branch("I1") == "old_town"


def test_branch_fee_not_capped(svc, clock):
    bid = _picked(svc, clock, value="10.00", tier="BRONZE")
    clock.set(dt(2031, 2, 15, 10, 1))   # 1 late day: 11.50 capped to the value 10.00
    st = svc.return_item(bid, branch_id="central")
    assert st.charges == {"late_fee": Decimal("10.00"), "branch_fee": Decimal("12.50")}
    assert list(st.charges) == ["late_fee", "branch_fee"]
    assert st.deposit_refund == Decimal("417.50")
