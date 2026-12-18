"""Boundary tests R23 -> R24 (return to another branch: fee and item move)."""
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
    s = rental.RentalService(clock)
    s.add_item("I1", "camera", "100000.00")
    s.add_member("M1", "Member One", "GOLD")
    s.add_member("M2", "Member Two", "GOLD")
    s.add_member("H1", "Harbor", "GOLD", branch_id="harbor")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def picked(svc, clock):
    bid = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(bid)
    clock.set(T(2036, 2, 19, 5, 0))
    return bid


def test_return_to_other_branch(svc, clock):
    later = svc.book("M2", "I1", T(2036, 2, 25, 9, 0), T(2036, 2, 26, 9, 0))
    bid = picked(svc, clock)
    st = svc.return_item(bid, branch_id="harbor")
    assert st.charges == {"branch_fee": Decimal("30.00")}
    assert st.debt_added == Decimal("30.00")
    assert svc.member_status("M1").debt == Decimal("30.00")
    assert svc.item_branch("I1") == "harbor"
    # existing booking stays valid and can still be picked up
    assert svc.booking(later).status == "BOOKED"
    clock.set(T(2036, 2, 25, 9, 0))
    svc.pick_up(later)
    assert svc.booking(later).status == "PICKED_UP"


def test_new_bookings_use_new_branch(svc, clock):
    bid = picked(svc, clock)
    svc.return_item(bid, branch_id="harbor")
    assert err(svc.book, "M2", "I1", T(2036, 3, 1, 9, 0), T(2036, 3, 2, 9, 0)) == "WRONG_BRANCH"
    svc.book("H1", "I1", T(2036, 3, 1, 9, 0), T(2036, 3, 2, 9, 0))


def test_same_branch_no_fee(svc, clock):
    bid = picked(svc, clock)
    st = svc.return_item(bid, branch_id="airport")
    assert "branch_fee" not in st.charges
    assert svc.item_branch("I1") == "airport"


def test_unknown_branch_changes_nothing(svc, clock):
    bid = picked(svc, clock)
    assert err(svc.return_item, bid, branch_id="nowhere") == "NOT_FOUND"
    assert svc.booking(bid).status == "PICKED_UP"
    assert svc.item_branch("I1") == "airport"
    assert svc.member_status("M1").debt == Decimal("0.00")


def test_branch_fee_after_late_fee_and_not_capped(svc, clock):
    svc.add_item("C1", "camera", "10.00")
    svc.add_member("B1", "Bronze", "BRONZE")
    bid = svc.book("B1", "C1", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(bid)
    clock.set(T(2036, 2, 21, 9, 0))   # 2 late days = 18.00, capped to the value 10.00
    st = svc.return_item(bid, branch_id="central")
    assert list(st.charges) == ["late_fee", "branch_fee"]
    assert st.charges == {"late_fee": Decimal("10.00"), "branch_fee": Decimal("30.00")}
    assert st.debt_added == Decimal("40.00")
