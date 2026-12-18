"""Boundary tests R01 -> R23 (branches on entities and in the booking check order)."""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import rental  # noqa: E402


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


class FakeClock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return FakeClock(T(2036, 2, 17, 9, 0))


@pytest.fixture
def svc(clock):
    s = rental.RentalService(clock)
    s.add_item("I1", "camera", "100000.00", branch_id="central")
    s.add_member("M1", "Member One", "GOLD", branch_id="central")
    s.add_member("M2", "Member Two", "GOLD", branch_id="harbor")
    s.add_member("M3", "Member Three", "GOLD")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


P = (T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0))


def test_same_branch_books_other_branches_rejected(svc):
    assert err(svc.book, "M2", "I1", *P) == "WRONG_BRANCH"
    assert err(svc.quote, "M3", "I1", *P) == "WRONG_BRANCH"
    svc.book("M1", "I1", *P)
    assert svc.item_branch("I1") == "central"


def test_wrong_branch_before_availability_after_promo(svc):
    svc.book("M1", "I1", *P)
    assert err(svc.book, "M2", "I1", *P) == "WRONG_BRANCH"
    assert err(svc.book, "M2", "I1", *P, promo_code="NOPE") == "PROMO_INVALID"
    assert err(svc.book, "M2", "I1", P[1], P[0]) == "INVALID_PERIOD"


def test_default_and_unknown_branch(svc):
    svc.add_item("I2", "camera", "100000.00")
    assert svc.item_branch("I2") == "airport"
    svc.book("M3", "I2", *P)
    assert err(svc.add_item, "I3", "camera", "100000.00", branch_id="nowhere") == "NOT_FOUND"
    assert err(svc.item_status, "I3") == "NOT_FOUND"
    assert err(svc.add_member, "M9", "Nine", branch_id="nowhere") == "NOT_FOUND"
    assert err(svc.member_status, "M9") == "NOT_FOUND"
    assert err(svc.item_branch, "NOPE") == "NOT_FOUND"
