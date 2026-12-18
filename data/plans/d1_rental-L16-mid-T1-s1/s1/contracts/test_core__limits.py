"""Boundary tests core__limits (s01-core-seasonal -> s05-limits)."""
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


S, E = U(2031, 3, 22), U(2031, 3, 23)


def _items(svc, n):
    for i in range(1, n + 1):
        svc.add_item(f"I{i}", "tent", "500.00")


@pytest.mark.parametrize("tier,limit", [("BRONZE", 2), ("SILVER", 4), ("GOLD", 6)])
def test_limit_per_base_tier(env, tier, limit):
    svc, clock = env
    _items(svc, limit + 1)
    svc.add_member("M1", "One", tier)
    for i in range(1, limit + 1):
        svc.book("M1", f"I{i}", S, E)
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", f"I{limit + 1}", S, E)
    assert ei.value.code == "LIMIT_EXCEEDED"
    with pytest.raises(rental.DomainError) as ei:
        svc.quote("M1", f"I{limit + 1}", S, E)
    assert ei.value.code == "LIMIT_EXCEEDED"
    assert len(svc.events()) == n
    assert svc.member_status("M1").active_bookings == limit


def test_limit_checked_before_availability_and_after_period(env):
    svc, clock = env
    _items(svc, 2)
    svc.add_member("M1", "One", "BRONZE")
    svc.book("M1", "I1", S, E)
    svc.book("M1", "I2", S, E)
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", "I1", S, E)  # also unavailable, but limit comes first
    assert ei.value.code == "LIMIT_EXCEEDED"
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", "I1", E, S)  # invalid period comes before limit
    assert ei.value.code == "INVALID_PERIOD"


def test_picked_up_counts_returned_frees_and_ids_stay_contiguous(env):
    svc, clock = env
    _items(svc, 3)
    svc.add_member("M1", "One", "BRONZE")
    b1 = svc.book("M1", "I1", U(2031, 3, 21), U(2031, 3, 22))
    svc.book("M1", "I2", S, E)
    clock.set(U(2031, 3, 21))
    svc.pick_up(b1)
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", "I3", S, E)
    assert ei.value.code == "LIMIT_EXCEEDED"
    clock.set(U(2031, 3, 21, 20))
    svc.return_item(b1)
    assert svc.member_status("M1").active_bookings == 1
    assert svc.book("M1", "I3", S, E) == "B3"
