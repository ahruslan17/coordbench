"""Boundary tests core__deposits (s01-core-seasonal -> s02-deposits)."""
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


def _rent_and_return(svc, clock, category, ret_at):
    svc.add_item("I1", category, "500.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", U(2031, 4, 21), U(2031, 4, 22))
    clock.set(U(2031, 4, 21))
    svc.pick_up(bid)
    clock.set(ret_at)
    return bid, svc.return_item(bid)


@pytest.mark.parametrize("category,deposit", [("tent", "305.00"), ("kayak", "285.00"), ("sleeping_bag", "50.00")])
def test_full_deposit_refunded_per_category(env, category, deposit):
    svc, clock = env
    _, st = _rent_and_return(svc, clock, category, U(2031, 4, 22))
    assert st.deposit_refund == Decimal(deposit)
    assert st.deposit_refund.as_tuple().exponent == -2
    assert st.debt_added == Decimal("0.00")
    assert st.charges == {}


def test_early_return_refunds_full_deposit(env):
    svc, clock = env
    _, st = _rent_and_return(svc, clock, "sleeping_bag", U(2031, 4, 21, 15))
    assert st.deposit_refund == Decimal("50.00")
    assert st.debt_added == Decimal("0.00")


def test_returned_event_carries_deposit_refund(env):
    svc, clock = env
    bid, st = _rent_and_return(svc, clock, "kayak", U(2031, 4, 22))
    ev = [e for e in svc.events() if e.type == "RETURNED"][-1]
    assert ev.data["booking_id"] == bid
    assert ev.data["deposit_refund"] == st.deposit_refund == Decimal("285.00")


def test_cancel_has_no_deposit_and_failed_pickup_holds_nothing(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", U(2031, 4, 21), U(2031, 4, 22))
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.pick_up(bid)  # before start
    assert ei.value.code == "INVALID_STATE"
    assert len(svc.events()) == n
    svc.cancel(bid)
    assert svc.member_status("M1").debt == Decimal("0.00")
    assert svc.booking(bid).status == "CANCELLED"
