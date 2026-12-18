"""Boundary tests R06 -> R07 (late days measured from end + tier grace)."""
import sys
from datetime import datetime, timedelta, timezone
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


END = T(2036, 2, 20, 9, 0)


@pytest.mark.parametrize("tier,after_end,fee", [
    ("BRONZE", timedelta(0), None),
    ("BRONZE", timedelta(minutes=1), "9.00"),
    ("SILVER", timedelta(hours=2), None),
    ("SILVER", timedelta(hours=2, minutes=1), "9.00"),
    ("GOLD", timedelta(hours=24), None),
    ("GOLD", timedelta(hours=24, minutes=1), "9.00"),
    ("GOLD", timedelta(days=3), "18.00"),
])
def test_grace_by_tier(svc, clock, tier, after_end, fee):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "Member One", tier)
    bid = svc.book("M1", "I1", T(2036, 2, 19, 9, 0), END)
    clock.set(T(2036, 2, 19, 9, 0))
    svc.pick_up(bid)
    clock.set(END + after_end)
    st = svc.return_item(bid)
    if fee is None:
        assert "late_fee" not in st.charges
        assert st.debt_added == Decimal("0.00")
    else:
        assert st.charges.get("late_fee") == Decimal(fee)
