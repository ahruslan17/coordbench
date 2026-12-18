"""Boundary tests R01 -> R08 (damage fee, repair blocking, complete_repair)."""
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


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def damage(svc, clock, value="1000.00"):
    svc.add_item("I1", "camera", value)
    svc.add_member("M1", "Member One", "BRONZE")
    svc.add_member("M2", "Member Two", "BRONZE")
    bid = svc.book("M1", "I1", T(2036, 4, 17, 9, 0), T(2036, 4, 18, 9, 0))
    later = svc.book("M2", "I1", T(2036, 4, 25, 9, 0), T(2036, 4, 26, 9, 0))
    clock.set(T(2036, 4, 17, 9, 0))
    svc.pick_up(bid)
    clock.set(T(2036, 4, 18, 9, 0))
    st = svc.return_item(bid, damaged=True)
    return st, later


def test_damage_fee_and_repair_status(svc, clock):
    st, _ = damage(svc, clock)
    assert st.charges == {"damage_fee": Decimal("150.00")}
    assert st.debt_added == Decimal("150.00")
    assert svc.member_status("M1").debt == Decimal("150.00")
    assert svc.item_status("I1") == "REPAIR"


def test_damage_fee_rounded_half_even(svc, clock):
    st, _ = damage(svc, clock, value="0.30")
    assert st.charges["damage_fee"] == Decimal("0.04")


def test_repair_blocks_any_period(svc, clock):
    damage(svc, clock)
    assert err(svc.quote, "M2", "I1", T(2036, 6, 1, 9, 0), T(2036, 6, 2, 9, 0)) == "ITEM_UNAVAILABLE"
    assert err(svc.book, "M2", "I1", T(2036, 6, 1, 9, 0), T(2036, 6, 2, 9, 0)) == "ITEM_UNAVAILABLE"


def test_existing_booking_stays_but_cannot_be_picked_up(svc, clock):
    _, later = damage(svc, clock)
    assert svc.booking(later).status == "BOOKED"
    clock.set(T(2036, 4, 25, 9, 0))
    assert err(svc.pick_up, later) == "ITEM_UNAVAILABLE"
    assert svc.booking(later).status == "BOOKED"
    svc.complete_repair("I1")
    assert [e for e in svc.events() if e.type == "REPAIR_COMPLETED"][-1].data == {"item_id": "I1"}
    assert svc.item_status("I1") == "AVAILABLE"
    svc.pick_up(later)
    assert svc.item_status("I1") == "RENTED"


def test_complete_repair_errors(svc, clock):
    svc.add_item("I9", "lens", "100.00")
    assert err(svc.complete_repair, "I9") == "INVALID_STATE"
    assert err(svc.complete_repair, "NOPE") == "NOT_FOUND"
