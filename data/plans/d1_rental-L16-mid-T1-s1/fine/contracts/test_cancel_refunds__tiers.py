"""Boundary tests cancel_refunds__tiers (s04-cancel-refunds -> s06-tiers)."""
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


def test_full_refund_cancels_earned_tier(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One", "BRONZE")
    start = U(2031, 3, 24)  # notice 96 h
    bid = svc.book("M1", "I1", start, start + timedelta(days=16))
    assert svc.booking(bid).price == Decimal("404.00")
    assert svc.member_status("M1").tier == "SILVER"
    assert svc.cancel(bid) == Decimal("404.00")
    assert svc.member_status("M1").tier == "BRONZE"


def test_half_refund_keeps_half_payment(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One", "BRONZE")
    start = U(2031, 3, 21)  # notice exactly 24 h
    bid = svc.book("M1", "I1", start, start + timedelta(days=32))
    assert svc.booking(bid).price == Decimal("808.00")
    assert svc.member_status("M1").tier == "GOLD"
    assert svc.cancel(bid) == Decimal("404.00")
    assert svc.member_status("M1").tier == "SILVER"


def test_zero_refund_keeps_tier(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One", "BRONZE")
    start = U(2031, 3, 20, 20)  # notice 11 h
    bid = svc.book("M1", "I1", start, start + timedelta(days=14))
    assert svc.booking(bid).price == Decimal("353.50")
    assert svc.cancel(bid) == Decimal("0.00")
    assert svc.member_status("M1").tier == "SILVER"


def test_failed_cancel_does_not_touch_tier(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One", "BRONZE")
    start = U(2031, 3, 24)
    bid = svc.book("M1", "I1", start, start + timedelta(days=16))
    svc.cancel(bid)
    with pytest.raises(rental.DomainError):
        svc.cancel(bid)
    assert svc.member_status("M1").tier == "BRONZE"
