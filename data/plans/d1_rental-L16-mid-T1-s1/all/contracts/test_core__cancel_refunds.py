"""Boundary tests core__cancel_refunds (s01-core-seasonal -> s04-cancel-refunds)."""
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


START = U(2031, 6, 8)


@pytest.mark.parametrize("notice,days,expected", [
    (timedelta(hours=72), 2, "50.50"),
    (timedelta(hours=71, minutes=59), 2, "25.25"),
    (timedelta(hours=24), 2, "25.25"),
    (timedelta(hours=23, minutes=59), 2, "0.00"),
    (timedelta(hours=30), 1, "12.62"),   # 25.25 * 0.5 = 12.625 -> half-even 12.62
    (timedelta(hours=30), 3, "37.88"),   # 75.75 * 0.5 = 37.875 -> half-even 37.88
])
def test_refund_by_notice(env, notice, days, expected):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One", "GOLD")
    clock.set(START - notice)
    bid = svc.book("M1", "I1", START, START + timedelta(days=days))
    refund = svc.cancel(bid)
    assert refund == Decimal(expected)
    assert refund.as_tuple().exponent == -2
    ev = svc.events()[-1]
    assert ev.type == "CANCELLED"
    assert ev.data == {"booking_id": bid, "refund": Decimal(expected), "reason": "member"}
    assert svc.booking(bid).status == "CANCELLED"


def test_booked_past_start_refunds_zero(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", START, START + timedelta(days=1))
    clock.set(START + timedelta(hours=2))
    assert svc.cancel(bid) == Decimal("0.00")


def test_cancel_twice_is_invalid_state_and_atomic(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", START, START + timedelta(days=1))
    svc.cancel(bid)
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.cancel(bid)
    assert ei.value.code == "INVALID_STATE"
    with pytest.raises(rental.DomainError) as ei:
        svc.cancel("B99")
    assert ei.value.code == "NOT_FOUND"
    assert len(svc.events()) == n
