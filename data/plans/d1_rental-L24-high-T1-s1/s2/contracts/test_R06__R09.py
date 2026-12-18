"""Boundary tests R06 -> R09 (late fee capped at the item value)."""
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


@pytest.mark.parametrize("value,returned_at,fee", [
    ("1000.00", T(2036, 6, 16, 9, 1), "1000.00"),   # 50 late days, uncapped 1010.00
    ("50.00", T(2036, 5, 6, 9, 0), "50.00"),        # 8 late days, uncapped 107.00
    ("1000.00", T(2036, 4, 30, 9, 0), "18.00"),     # 2 late days, below the cap
])
def test_late_fee_cap(svc, clock, value, returned_at, fee):
    svc.add_item("I1", "camera", value)
    svc.add_member("M1", "Member One", "BRONZE")
    bid = svc.book("M1", "I1", T(2036, 4, 27, 9, 0), T(2036, 4, 28, 9, 0))
    clock.set(T(2036, 4, 27, 9, 0))
    svc.pick_up(bid)
    clock.set(returned_at)
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": Decimal(fee)}
    assert st.debt_added == Decimal(fee)
    assert svc.member_status("M1").debt == Decimal(fee)
