"""Boundary tests S19 -> S30 (branches in booking checks and waitlist)."""
from datetime import datetime, timezone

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


def test_branch_rule_and_defaults(svc):
    svc.add_item("I1", "camera", "100000.00", branch_id="harbor")
    svc.add_item("I2", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD", branch_id="harbor")
    svc.add_member("M2", "Two", "GOLD", branch_id="central")
    svc.add_member("M3", "Three", "GOLD")
    assert svc.item_branch("I1") == "harbor" and svc.item_branch("I2") == "old_town"
    assert svc.events()[0].data == {"item_id": "I1"}
    svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    assert code_of(svc.book, "M2", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == "WRONG_BRANCH"
    assert code_of(svc.quote, "M3", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == "WRONG_BRANCH"
    svc.book("M3", "I2", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9))
    # order: PROMO_INVALID < WRONG_BRANCH < ITEM_UNAVAILABLE
    assert code_of(svc.book, "M2", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9), promo_code="NOPE") == "PROMO_INVALID"
    assert code_of(svc.book, "M2", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9)) == "WRONG_BRANCH"


def test_unknown_branch(svc):
    n = len(svc.events())
    assert code_of(svc.add_item, "I2", "camera", "100000.00", branch_id="nowhere") == "NOT_FOUND"
    assert code_of(svc.add_member, "M9", "Nine", branch_id="nowhere") == "NOT_FOUND"
    assert code_of(svc.item_branch, "IX") == "NOT_FOUND"
    assert len(svc.events()) == n


def test_waitlist_skips_other_branch(svc):
    svc.add_item("I1", "camera", "100000.00", branch_id="harbor")
    svc.add_member("H", "Holder", "GOLD", branch_id="harbor")
    svc.add_member("W", "Waiter", "GOLD", branch_id="central")
    svc.add_member("W2", "Waiter 2", "GOLD", branch_id="harbor")
    hb = svc.book("H", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 18, 9))
    assert svc.join_waitlist("W", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == 1
    assert svc.join_waitlist("W2", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == 2
    svc.cancel(hb)
    autos = [e.data["member_id"] for e in svc.events() if e.type == "BOOKED" and e.data["auto"]]
    assert autos == ["W2"]
