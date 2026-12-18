"""Boundary tests s01_s15: branches in registration and in the booking check order."""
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


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


@pytest.fixture
def svc():
    return rental.RentalService(Clock(T(2034, 9, 18)))


def test_registration_with_branches(svc):
    svc.add_item("I1", "tent", "1000.00", branch_id="old_town")
    svc.add_member("M1", "One", "GOLD", branch_id="old_town")
    svc.add_item("I2", "kayak", "1000.00")
    assert svc.item_branch("I1") == "old_town"
    assert svc.item_branch("I2") == "harbor"
    assert [e.data for e in svc.events()] == [{"item_id": "I1"}, {"member_id": "M1"}, {"item_id": "I2"}]


def test_unknown_branch_is_atomic(svc):
    n = len(svc.events())
    assert code_of(svc.add_item, "I9", "tent", "1000.00", branch_id="nowhere") == "NOT_FOUND"
    assert code_of(svc.add_member, "M9", "Nine", branch_id="nowhere") == "NOT_FOUND"
    assert len(svc.events()) == n
    assert code_of(svc.item_branch, "I9") == "NOT_FOUND"
    svc.add_item("I9", "tent", "1000.00", branch_id="airport")
    svc.add_member("M9", "Nine", branch_id="airport")
    assert svc.item_branch("I9") == "airport"


def test_registration_error_order(svc):
    svc.add_item("I1", "tent", "1000.00")
    assert code_of(svc.add_item, "I1", "tent", "1000.00", branch_id="nowhere") == "DUPLICATE_ID"
    assert code_of(svc.add_item, "I2", "canoe", "1000.00", branch_id="nowhere") == "INVALID_ARGUMENT"


def test_wrong_branch_position_in_check_order(svc):
    svc.add_item("I1", "tent", "1000.00", branch_id="old_town")
    svc.add_member("M1", "One", branch_id="old_town")
    svc.add_member("M2", "Two", branch_id="airport")
    svc.add_member("M3", "Three")
    svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    assert code_of(svc.book, "M2", "I1", T(2034, 9, 19), T(2034, 9, 20)) == "WRONG_BRANCH"
    assert code_of(svc.quote, "M3", "I1", T(2034, 9, 22), T(2034, 9, 23)) == "WRONG_BRANCH"
    assert code_of(svc.book, "M2", "I1", T(2034, 9, 19), T(2034, 9, 20), promo_code="NOPE") == "PROMO_INVALID"
    assert code_of(svc.book, "M2", "I1", T(2034, 9, 20), T(2034, 9, 19)) == "INVALID_PERIOD"
