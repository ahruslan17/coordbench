"""Boundary tests R01 -> R05 (deposits held at pick-up, refunded at return)."""
import sys
from datetime import datetime, timezone
from decimal import Decimal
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
    return rental.RentalService(clock)


def is_money(x):
    return isinstance(x, Decimal) and x.as_tuple().exponent == -2


@pytest.mark.parametrize("category,deposit", [("camera", "215.00"), ("lens", "140.00"), ("drone", "380.00")])
def test_deposit_refund_per_category(svc, clock, category, deposit):
    svc.add_item("I1", category, "100000.00")
    svc.add_member("M1", "Member One", "BRONZE")
    bid = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(bid)
    assert svc.member_status("M1").debt == Decimal("0.00")
    clock.set(T(2036, 2, 19, 9, 0))
    st = svc.return_item(bid)
    assert st.booking_id == bid
    assert st.charges == {}
    assert st.deposit_refund == Decimal(deposit) and is_money(st.deposit_refund)
    assert st.debt_added == Decimal("0.00") and is_money(st.debt_added)
    ev = [e for e in svc.events() if e.type == "RETURNED"][-1]
    assert ev.data["deposit_refund"] == Decimal(deposit)
    assert ev.data["booking_id"] == bid
    assert svc.member_status("M1").debt == Decimal("0.00")


def test_cancelled_booking_has_no_deposit(svc):
    svc.add_item("I1", "drone", "100000.00")
    svc.add_member("M1", "Member One", "BRONZE")
    bid = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    assert svc.cancel(bid) == Decimal("54.90")
    assert svc.member_status("M1").debt == Decimal("0.00")
