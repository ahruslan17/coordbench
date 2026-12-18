"""Boundary tests R07 -> R22 (overdue list honours the tier grace period)."""
import sys
from datetime import datetime, timedelta, timezone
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


END = T(2036, 2, 19, 9, 0)


@pytest.mark.parametrize("tier,grace", [("BRONZE", timedelta(0)), ("SILVER", timedelta(hours=2)),
                                        ("GOLD", timedelta(hours=24))])
def test_overdue_after_grace(svc, clock, tier, grace):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "Member One", tier)
    bid = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), END)
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(bid)
    clock.set(END + grace)
    assert svc.report("overdue", None) == []
    clock.set(END + grace + timedelta(minutes=1))
    assert svc.report("overdue", None) == [bid]
