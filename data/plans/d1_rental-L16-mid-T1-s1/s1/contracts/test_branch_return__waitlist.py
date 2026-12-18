"""Boundary tests branch_return__waitlist (s11-branch-return -> s12-waitlist)."""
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
    svc = rental.RentalService(c)
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "Holder", "GOLD")
    svc.add_member("WU", "Uni waiter", "GOLD", branch_id="university")
    svc.add_member("WC", "Central waiter", "GOLD")
    b = svc.book("M1", "I1", U(2031, 3, 21), U(2031, 3, 25))
    assert svc.join_waitlist("WU", "I1", U(2031, 3, 23), U(2031, 3, 24)) == 1
    assert svc.join_waitlist("WC", "I1", U(2031, 3, 23), U(2031, 3, 24)) == 2
    c.set(U(2031, 3, 21))
    svc.pick_up(b)
    c.set(U(2031, 3, 22))
    return svc, c, b


def _after_returned(svc):
    evs = svc.events()
    i = max(k for k, e in enumerate(evs) if e.type == "RETURNED")
    return evs[i + 1:]


def test_waitlist_uses_branch_after_move(env):
    svc, clock, b = env
    st = svc.return_item(b, branch_id="university")
    assert st.charges == {"branch_fee": Decimal("10.00")}
    after = _after_returned(svc)
    assert [e.type for e in after] == ["BOOKED", "NOTIFICATION"]
    assert after[0].data["member_id"] == "WU" and after[0].data["auto"] is True
    assert after[0].data["price"] == Decimal("25.25")
    assert after[1].data == {"member_id": "WU", "kind": "waitlist", "booking_id": after[0].data["booking_id"]}
    assert svc.member_status("M1").debt == Decimal("10.00")
    assert svc.member_status("WU").debt == Decimal("0.00")


def test_return_to_own_branch_serves_central_member(env):
    svc, clock, b = env
    svc.return_item(b)
    after = _after_returned(svc)
    assert [e.type for e in after] == ["BOOKED", "NOTIFICATION"]
    assert after[0].data["member_id"] == "WC"
