"""Boundary R22 -> R23: transfer moves the branch at once and blocks the item for 48 h."""
from datetime import datetime, timezone

import pytest

import rental


def U(*a):
    return datetime(*a, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def code_of(fn):
    with pytest.raises(rental.DomainError) as ei:
        fn()
    return ei.value.code


def test_transfer_flow():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "100000.00")
    s.add_member("M1", "One", "GOLD", branch_id="central")
    s.add_member("U1", "Uni", "GOLD")
    s.transfer_item("I1", "central")
    assert s.item_branch("I1") == "central"
    assert s.item_status("I1") == "IN_TRANSIT"
    assert s.events()[-1].data == {"item_id": "I1", "to_branch": "central", "until": U(2033, 2, 13, 9)}
    assert code_of(lambda: s.book("U1", "I1", U(2033, 2, 14, 9), U(2033, 2, 15, 9))) == "WRONG_BRANCH"
    assert code_of(lambda: s.book("M1", "I1", U(2033, 2, 13, 8, 59), U(2033, 2, 14, 9))) == "ITEM_UNAVAILABLE"
    bid = s.book("M1", "I1", U(2033, 2, 13, 9), U(2033, 2, 14, 9))
    assert code_of(lambda: s.transfer_item("I1", "station")) == "INVALID_STATE"
    c.t = U(2033, 2, 13, 9)
    assert s.item_status("I1") == "AVAILABLE"
    s.pick_up(bid)
    assert code_of(lambda: s.transfer_item("I1", "station")) == "INVALID_STATE"


def test_transfer_errors():
    s = rental.RentalService(Clock(U(2033, 2, 11, 9)))
    s.add_item("I1", "city_bike", "100000.00")
    assert code_of(lambda: s.transfer_item("I1", "university")) == "INVALID_ARGUMENT"
    assert code_of(lambda: s.transfer_item("I1", "nowhere")) == "NOT_FOUND"
    assert code_of(lambda: s.transfer_item("NOPE", "central")) == "NOT_FOUND"
    assert s.item_branch("I1") == "university"
    assert s.item_status("I1") == "AVAILABLE"
