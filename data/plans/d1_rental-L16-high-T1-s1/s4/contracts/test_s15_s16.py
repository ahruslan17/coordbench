"""Boundary tests s15_s16: branches (S15) -> transfers (S16)."""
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


def test_item_belongs_to_new_branch_immediately(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("H", "Harbor", "GOLD")
    svc.add_member("A", "Airport", "GOLD", branch_id="airport")
    svc.transfer_item("I1", "airport")
    assert svc.item_branch("I1") == "airport"
    assert code_of(svc.book, "H", "I1", dt(2031, 2, 4, 10), dt(2031, 2, 4, 11)) == "WRONG_BRANCH"
    assert code_of(svc.book, "A", "I1", dt(2031, 2, 4, 10), dt(2031, 2, 4, 11)) == "ITEM_UNAVAILABLE"
    clock.set(dt(2031, 2, 5, 9))
    svc.book("A", "I1", dt(2031, 2, 5, 9), dt(2031, 2, 6, 9))
    assert code_of(svc.book, "H", "I1", dt(2031, 2, 7, 9), dt(2031, 2, 8, 9)) == "WRONG_BRANCH"


def test_transfer_validation_uses_current_branch(svc, clock):
    svc.add_item("I1", "camera", "100000.00", branch_id="university")
    assert code_of(svc.transfer_item, "I1", "university") == "INVALID_ARGUMENT"
    assert code_of(svc.transfer_item, "I1", "moon") == "NOT_FOUND"
    assert svc.item_branch("I1") == "university"
    svc.transfer_item("I1", "harbor")
    assert svc.item_branch("I1") == "harbor"
    assert svc.events()[-1].data["to_branch"] == "harbor"
    clock.set(dt(2031, 2, 5, 9))
    assert code_of(svc.transfer_item, "I1", "harbor") == "INVALID_ARGUMENT"
