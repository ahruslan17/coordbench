"""Boundary tests s01_s15: booking check pipeline + registration (S01) -> branches (S15)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import DomainError

UTC = timezone.utc
D = Decimal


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


def test_same_branch_only(svc):
    svc.add_item("I1", "camera", "100000.00", branch_id="airport")
    svc.add_member("M1", "One", "GOLD", branch_id="airport")
    svc.add_member("M2", "Two", "GOLD", branch_id="university")
    svc.add_member("M3", "Three", "GOLD")
    svc.book("M1", "I1", dt(2031, 2, 5, 9), dt(2031, 2, 6, 9))
    n = len(svc.events())
    assert code_of(svc.book, "M2", "I1", dt(2031, 2, 6, 9), dt(2031, 2, 7, 9)) == "WRONG_BRANCH"
    assert code_of(svc.book, "M3", "I1", dt(2031, 2, 6, 9), dt(2031, 2, 7, 9)) == "WRONG_BRANCH"
    assert code_of(svc.quote, "M3", "I1", dt(2031, 2, 6, 9), dt(2031, 2, 7, 9)) == "WRONG_BRANCH"
    assert len(svc.events()) == n
    assert svc.item_branch("I1") == "airport"


def test_check_order(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("A1", "Air", "GOLD", branch_id="airport")
    svc.book("M1", "I1", dt(2031, 2, 5, 9), dt(2031, 2, 6, 9))
    assert code_of(svc.book, "A1", "IX", dt(2031, 2, 5, 9), dt(2031, 2, 6, 9)) == "NOT_FOUND"
    assert code_of(svc.book, "A1", "I1", dt(2031, 2, 6, 9), dt(2031, 2, 5, 9)) == "INVALID_PERIOD"
    assert code_of(svc.book, "A1", "I1", dt(2031, 2, 3, 9), dt(2031, 2, 5, 9)) == "INVALID_PERIOD"
    # item is already booked for this period: branch check comes before availability
    assert code_of(svc.book, "A1", "I1", dt(2031, 2, 5, 9), dt(2031, 2, 6, 9)) == "WRONG_BRANCH"
    assert code_of(svc.book, "M1", "I1", dt(2031, 2, 5, 9), dt(2031, 2, 6, 9)) == "ITEM_UNAVAILABLE"


def test_defaults_and_unknown_branch(svc):
    svc.add_item("I1", "camera", "100000.00")
    assert svc.item_branch("I1") == "harbor"
    n = len(svc.events())
    assert code_of(svc.add_item, "I2", "camera", "100000.00", branch_id="nowhere") == "NOT_FOUND"
    assert code_of(svc.add_member, "M9", "Nine", branch_id="nowhere") == "NOT_FOUND"
    assert len(svc.events()) == n
    assert code_of(svc.item_branch, "I2") == "NOT_FOUND"
    svc.add_item("I2", "camera", "100000.00", branch_id="university")
    svc.add_member("M9", "Nine", branch_id="university")
    assert svc.events()[-1].data == {"member_id": "M9"}
    assert svc.events()[-2].data == {"item_id": "I2"}


def test_duplicate_checked_before_branch(svc):
    svc.add_item("I1", "camera", "100000.00")
    assert code_of(svc.add_item, "I1", "camera", "100000.00", branch_id="nowhere") == "DUPLICATE_ID"
