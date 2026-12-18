"""Boundary tests core__branches (s01-core-seasonal -> s10-branches)."""
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import rental  # noqa: E402


def U(y, mo, d, h=9, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def env():
    c = Clock(U(2031, 3, 20))
    return rental.RentalService(c), c


def test_wrong_branch_order(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00", branch_id="station")
    svc.add_member("M1", "One", "GOLD", branch_id="station")
    svc.add_member("M2", "Two", "GOLD", branch_id="university")
    svc.book("M1", "I1", U(2031, 3, 22), U(2031, 3, 23))
    n = len(svc.events())
    # unavailable AND wrong branch -> WRONG_BRANCH first
    for call in (svc.book, svc.quote):
        with pytest.raises(rental.DomainError) as ei:
            call("M2", "I1", U(2031, 3, 22), U(2031, 3, 23))
        assert ei.value.code == "WRONG_BRANCH"
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M2", "I1", U(2031, 3, 23), U(2031, 3, 22))
    assert ei.value.code == "INVALID_PERIOD"
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M2", "NOPE", U(2031, 3, 22), U(2031, 3, 23))
    assert ei.value.code == "NOT_FOUND"
    assert len(svc.events()) == n


def test_default_branch_and_item_branch(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One")
    assert svc.item_branch("I1") == "central"
    svc.book("M1", "I1", U(2031, 3, 22), U(2031, 3, 23))
    n = len(svc.events())
    svc.item_branch("I1")
    assert len(svc.events()) == n
    with pytest.raises(rental.DomainError) as ei:
        svc.item_branch("NOPE")
    assert ei.value.code == "NOT_FOUND"


def test_unknown_branch_is_atomic(env):
    svc, clock = env
    for call in (lambda: svc.add_item("I1", "tent", "500.00", branch_id="nowhere"),
                 lambda: svc.add_member("M1", "One", branch_id="nowhere")):
        with pytest.raises(rental.DomainError) as ei:
            call()
        assert ei.value.code == "NOT_FOUND"
    assert svc.events() == []
    svc.add_item("I1", "tent", "500.00", branch_id="university")
    svc.add_member("M1", "One", branch_id="university")
    assert [e.type for e in svc.events()] == ["ITEM_ADDED", "MEMBER_ADDED"]
    assert [e.seq for e in svc.events()] == [1, 2]
    with pytest.raises(rental.DomainError) as ei:
        svc.add_item("I1", "tent", "500.00", branch_id="nowhere")
    assert ei.value.code == "DUPLICATE_ID"
