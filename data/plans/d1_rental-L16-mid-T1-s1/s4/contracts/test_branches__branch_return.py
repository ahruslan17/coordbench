"""Boundary tests branches__branch_return (s10-branches -> s11-branch-return)."""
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
    svc = rental.RentalService(c)
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "Central", "GOLD")
    svc.add_member("M2", "Uni", "GOLD", branch_id="university")
    return svc, c


def test_item_moves_and_branch_rule_follows(env):
    svc, clock = env
    b1 = svc.book("M1", "I1", U(2031, 3, 21), U(2031, 3, 22))
    b2 = svc.book("M1", "I1", U(2031, 3, 25), U(2031, 3, 26))
    clock.set(U(2031, 3, 21))
    svc.pick_up(b1)
    clock.set(U(2031, 3, 22, 5))
    svc.return_item(b1, branch_id="university")
    assert svc.item_branch("I1") == "university"
    # existing booking of the central member stays valid
    assert svc.booking(b2).status == "BOOKED"
    clock.set(U(2031, 3, 25))
    svc.pick_up(b2)
    assert svc.booking(b2).status == "PICKED_UP"
    # new bookings follow the new branch
    svc.book("M2", "I1", U(2031, 3, 28), U(2031, 3, 29))
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", "I1", U(2031, 3, 30), U(2031, 3, 31))
    assert ei.value.code == "WRONG_BRANCH"


def test_default_return_keeps_branch(env):
    svc, clock = env
    b1 = svc.book("M1", "I1", U(2031, 3, 21), U(2031, 3, 22))
    clock.set(U(2031, 3, 21))
    svc.pick_up(b1)
    clock.set(U(2031, 3, 22))
    st = svc.return_item(b1)
    assert "branch_fee" not in st.charges
    assert svc.item_branch("I1") == "central"
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M2", "I1", U(2031, 3, 28), U(2031, 3, 29))
    assert ei.value.code == "WRONG_BRANCH"
