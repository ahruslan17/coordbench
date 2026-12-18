"""Boundary tests R08 -> R09 (late + damage fines capped, late fee reduced first)."""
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


@pytest.mark.parametrize("value,returned_at,expected", [
    ("1000.00", T(2036, 6, 9, 9, 1), {"late_fee": "850.00", "damage_fee": "150.00"}),  # 43 days
    ("10.00", T(2036, 4, 30, 9, 0), {"late_fee": "8.50", "damage_fee": "1.50"}),       # 18.00 + 1.50
    ("1000.00", T(2036, 4, 28, 9, 0), {"damage_fee": "150.00"}),                        # on time
    ("100.00", T(2036, 4, 29, 9, 0), {"late_fee": "9.00", "damage_fee": "15.00"}),     # below cap
])
def test_late_and_damage_cap(svc, clock, value, returned_at, expected):
    svc.add_item("I1", "camera", value)
    svc.add_member("M1", "Member One", "BRONZE")
    bid = svc.book("M1", "I1", T(2036, 4, 27, 9, 0), T(2036, 4, 28, 9, 0))
    clock.set(T(2036, 4, 27, 9, 0))
    svc.pick_up(bid)
    clock.set(returned_at)
    st = svc.return_item(bid, damaged=True)
    assert st.charges == {k: Decimal(v) for k, v in expected.items()}
    total = sum((Decimal(v) for v in expected.values()), Decimal("0.00"))
    assert st.debt_added == total
    assert svc.item_status("I1") == "REPAIR"
