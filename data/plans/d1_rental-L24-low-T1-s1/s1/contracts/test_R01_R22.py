"""Boundary R01 -> R22: branch registration and the WRONG_BRANCH slot of the check order."""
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


@pytest.fixture
def svc():
    s = rental.RentalService(Clock(U(2033, 2, 11, 9)))
    s.add_item("I1", "city_bike", "100000.00", branch_id="central")
    s.add_item("S1", "city_bike", "100000.00", branch_id="station")
    s.add_member("M1", "One", "GOLD", branch_id="central")
    s.add_member("M2", "Two", branch_id="station")
    s.add_member("M3", "Three", "GOLD")
    return s


def test_branch_rules(svc):
    s = svc
    s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    assert s.item_branch("I1") == "central"
    assert code_of(lambda: s.book("M3", "I1", U(2033, 2, 14, 9), U(2033, 2, 15, 9))) == "WRONG_BRANCH"
    # branch is checked before availability ...
    assert code_of(lambda: s.book("M2", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))) == "WRONG_BRANCH"
    # ... and before the limit (M2 is BRONZE with one active booking)
    s.book("M2", "S1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    assert code_of(lambda: s.quote("M2", "I1", U(2033, 2, 14, 9), U(2033, 2, 15, 9))) == "WRONG_BRANCH"
    # ... but after the promo check
    assert code_of(lambda: s.quote("M3", "I1", U(2033, 2, 14, 9), U(2033, 2, 15, 9), promo_code="NOPE")) == "PROMO_INVALID"


def test_defaults_and_unknown(svc):
    s = svc
    s.add_item("I9", "city_bike", "100000.00")
    assert s.item_branch("I9") == "university"
    assert code_of(lambda: s.add_item("I8", "city_bike", "100000.00", branch_id="nowhere")) == "NOT_FOUND"
    assert code_of(lambda: s.add_member("M9", "Nine", branch_id="nowhere")) == "NOT_FOUND"
    assert code_of(lambda: s.item_branch("NOPE")) == "NOT_FOUND"
