"""Boundary tests S30 -> S31 (transfers between branches)."""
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


def test_transfer_in_transit_then_bookable(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD", branch_id="harbor")
    svc.add_member("M2", "Two", "GOLD")
    svc.transfer_item("I1", "harbor")
    e = svc.events()[-1]
    assert e.type == "TRANSFER_STARTED"
    assert e.data == {"item_id": "I1", "to_branch": "harbor", "until": dt(2031, 2, 14, 9)}
    assert svc.item_branch("I1") == "harbor"
    assert svc.item_status("I1") == "IN_TRANSIT"
    assert code_of(svc.book, "M1", "I1", dt(2031, 2, 14, 8, 59), dt(2031, 2, 15, 9)) == "ITEM_UNAVAILABLE"
    # the item belongs to the new branch immediately
    assert code_of(svc.book, "M2", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9)) == "WRONG_BRANCH"
    svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    clock.set(dt(2031, 2, 14, 9))
    assert svc.item_status("I1") == "AVAILABLE"


def test_transfer_errors(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    n = len(svc.events())
    assert code_of(svc.transfer_item, "I1", "old_town") == "INVALID_ARGUMENT"
    assert code_of(svc.transfer_item, "I1", "nowhere") == "NOT_FOUND"
    assert code_of(svc.transfer_item, "IX", "harbor") == "NOT_FOUND"
    assert len(svc.events()) == n
    svc.book("M1", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9))
    assert code_of(svc.transfer_item, "I1", "harbor") == "INVALID_STATE"
    assert svc.item_branch("I1") == "old_town"
