"""Boundary tests late_fees__branch_return (s03-late-fees -> s11-branch-return)."""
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
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", U(2031, 3, 21), U(2031, 3, 22))
    c.set(U(2031, 3, 21))
    svc.pick_up(bid)
    return svc, c, bid


def test_late_and_branch_fee_in_order(env):
    svc, clock, bid = env
    clock.set(U(2031, 3, 22, 9, 1))
    st = svc.return_item(bid, branch_id="station")
    assert list(st.charges.items()) == [("late_fee", Decimal("3.50")), ("branch_fee", Decimal("10.00"))]
    assert st.debt_added == Decimal("13.50")
    assert svc.member_status("M1").debt == Decimal("13.50")
    ev = [e for e in svc.events() if e.type == "RETURNED"][-1]
    assert list(ev.data["charges"].items()) == list(st.charges.items())


def test_branch_fee_only_when_on_time(env):
    svc, clock, bid = env
    clock.set(U(2031, 3, 22))
    st = svc.return_item(bid, branch_id="university")
    assert st.charges == {"branch_fee": Decimal("10.00")}
    assert st.debt_added == Decimal("10.00")
    assert st.deposit_refund == Decimal("305.00")


def test_own_branch_explicit_or_default_no_fee(env):
    svc, clock, bid = env
    clock.set(U(2031, 3, 22, 9, 1))
    st = svc.return_item(bid, branch_id="central")
    assert st.charges == {"late_fee": Decimal("3.50")}


def test_unknown_branch_is_atomic(env):
    svc, clock, bid = env
    clock.set(U(2031, 3, 22, 9, 1))
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.return_item(bid, branch_id="nowhere")
    assert ei.value.code == "NOT_FOUND"
    assert len(svc.events()) == n
    assert svc.booking(bid).status == "PICKED_UP"
    assert svc.member_status("M1").debt == Decimal("0.00")
    assert svc.item_branch("I1") == "central"
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": Decimal("3.50")}
