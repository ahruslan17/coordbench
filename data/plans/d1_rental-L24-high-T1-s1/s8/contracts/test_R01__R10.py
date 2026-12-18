"""Boundary tests R01 -> R10 (concurrent booking limits in the check pipeline)."""
import sys
from datetime import datetime, timezone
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
    s = rental.RentalService(clock)
    for i in range(1, 8):
        s.add_item(f"I{i}", "camera", "100000.00")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


S, E = T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0)


@pytest.mark.parametrize("tier,limit", [("BRONZE", 2), ("SILVER", 4), ("GOLD", 5)])
def test_limit_per_tier(svc, tier, limit):
    svc.add_member("M1", "Member One", tier)
    for i in range(1, limit + 1):
        svc.book("M1", f"I{i}", S, E)
    assert err(svc.book, "M1", f"I{limit + 1}", S, E) == "LIMIT_EXCEEDED"
    assert err(svc.quote, "M1", f"I{limit + 1}", S, E) == "LIMIT_EXCEEDED"
    assert svc.member_status("M1").active_bookings == limit


def test_cancel_frees_slot(svc):
    svc.add_member("M1", "Member One", "BRONZE")
    first = svc.book("M1", "I1", S, E)
    svc.book("M1", "I2", S, E)
    svc.cancel(first)
    svc.book("M1", "I3", S, E)
    assert svc.member_status("M1").active_bookings == 2


def test_picked_up_counts_and_return_frees(svc, clock):
    svc.add_member("M1", "Member One", "BRONZE")
    b1 = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    svc.book("M1", "I2", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(b1)
    assert err(svc.book, "M1", "I3", T(2036, 2, 20, 9, 0), T(2036, 2, 21, 9, 0)) == "LIMIT_EXCEEDED"
    clock.set(T(2036, 2, 18, 12, 0))
    svc.return_item(b1)
    svc.book("M1", "I3", T(2036, 2, 20, 9, 0), T(2036, 2, 21, 9, 0))
    assert svc.member_status("M1").active_bookings == 2


def test_limit_checked_before_availability(svc):
    svc.add_member("M1", "Member One", "BRONZE")
    svc.add_member("M2", "Member Two", "BRONZE")
    svc.book("M2", "I3", S, E)
    svc.book("M1", "I1", S, E)
    svc.book("M1", "I2", S, E)
    assert err(svc.book, "M1", "I3", S, E) == "LIMIT_EXCEEDED"
