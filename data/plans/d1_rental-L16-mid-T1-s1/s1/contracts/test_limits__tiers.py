"""Boundary tests limits__tiers (s05-limits -> s06-tiers)."""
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


def _gold_by_payment(svc):
    for i in range(0, 8):
        svc.add_item(f"I{i}", "tent", "500.00")
    svc.add_member("M1", "One", "BRONZE")
    svc.book("M1", "I0", U(2031, 3, 21), U(2031, 4, 22))  # 808.00 -> GOLD


def test_earned_tier_raises_limit(env):
    svc, clock = env
    _gold_by_payment(svc)
    assert svc.member_status("M1").tier == "GOLD"
    for i in range(1, 6):
        svc.book("M1", f"I{i}", U(2031, 3, 22), U(2031, 3, 23))
    assert svc.member_status("M1").active_bookings == 6
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", "I6", U(2031, 3, 22), U(2031, 3, 23))
    assert ei.value.code == "LIMIT_EXCEEDED"


def test_limit_drops_when_payments_leave_window(env):
    svc, clock = env
    _gold_by_payment(svc)
    svc.book("M1", "I1", U(2031, 3, 22), U(2031, 3, 23))
    svc.book("M1", "I2", U(2031, 3, 22), U(2031, 3, 23))
    clock.set(U(2031, 7, 18, 8, 59))
    assert svc.member_status("M1").tier == "GOLD"
    assert svc.quote("M1", "I7", U(2031, 7, 20), U(2031, 7, 21)) == Decimal("25.25")
    clock.set(U(2031, 7, 18, 9, 0))
    assert svc.member_status("M1").tier == "BRONZE"
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", "I7", U(2031, 7, 20), U(2031, 7, 21))
    assert ei.value.code == "LIMIT_EXCEEDED"
    assert svc.member_status("M1").active_bookings == 3
