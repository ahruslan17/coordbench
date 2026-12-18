"""Boundary tests s15_s16: transfers move items between branches."""
from datetime import datetime, timezone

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


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


@pytest.fixture
def clock():
    return Clock(T(2034, 9, 18))


@pytest.fixture
def svc(clock):
    s = rental.RentalService(clock)
    s.add_item("I1", "tent", "1000.00")
    s.add_member("H", "Harbor")
    s.add_member("O", "OldTown", branch_id="old_town")
    return s


def test_transfer_moves_branch_and_blocks(svc):
    n = len(svc.events())
    svc.transfer_item("I1", "old_town")
    evs = svc.events(n)
    assert [e.type for e in evs] == ["TRANSFER_STARTED"]
    assert evs[0].data == {"item_id": "I1", "to_branch": "old_town", "until": T(2034, 9, 19)}
    assert svc.item_branch("I1") == "old_town"
    assert svc.item_status("I1") == "IN_TRANSIT"
    assert code_of(svc.book, "H", "I1", T(2034, 9, 20), T(2034, 9, 21)) == "WRONG_BRANCH"
    assert code_of(svc.book, "O", "I1", T(2034, 9, 19, 8, 59), T(2034, 9, 20)) == "ITEM_UNAVAILABLE"
    svc.book("O", "I1", T(2034, 9, 19), T(2034, 9, 20))


def test_transfer_errors_are_atomic(svc):
    n = len(svc.events())
    assert code_of(svc.transfer_item, "IX", "old_town") == "NOT_FOUND"
    assert code_of(svc.transfer_item, "I1", "nowhere") == "NOT_FOUND"
    assert code_of(svc.transfer_item, "I1", "harbor") == "INVALID_ARGUMENT"
    svc.book("H", "I1", T(2034, 9, 21), T(2034, 9, 22))
    n = len(svc.events())
    assert code_of(svc.transfer_item, "I1", "old_town") == "INVALID_STATE"
    assert len(svc.events()) == n
    assert svc.item_branch("I1") == "harbor"
    assert svc.item_status("I1") == "AVAILABLE"


def test_transfer_allowed_after_cancel_and_return(svc, clock):
    b1 = svc.book("H", "I1", T(2034, 9, 21), T(2034, 9, 22))
    svc.cancel(b1)
    b2 = svc.book("H", "I1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(b2)
    assert code_of(svc.transfer_item, "I1", "airport") == "INVALID_STATE"
    clock.set(T(2034, 9, 20))
    svc.return_item(b2)
    svc.transfer_item("I1", "airport")
    assert svc.item_branch("I1") == "airport"
    clock.set(T(2034, 9, 21))
    assert svc.item_status("I1") == "AVAILABLE"
