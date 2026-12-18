"""Boundary tests R11 -> R16 (suspended members are skipped by the waitlist)."""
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
    s = rental.RentalService(clock)
    for i in ("I1", "J1", "J2"):
        s.add_item(i, "camera", "100000.00")
    s.add_member("M1", "Holder", "GOLD")
    s.add_member("W1", "Suspended waiter", "BRONZE")
    s.add_member("W2", "Waiter", "GOLD")
    return s


def late_cycle(svc, clock, member, item, day):
    bid = svc.book(member, item, day, day + timedelta(days=1))
    clock.set(day)
    svc.pick_up(bid)
    clock.set(day + timedelta(days=1, minutes=1))
    svc.return_item(bid)
    debt = svc.member_status(member).debt
    if debt > Decimal("0.00"):
        svc.pay_debt(member, debt)


def test_suspended_member_is_skipped(svc, clock):
    late_cycle(svc, clock, "W1", "J1", T(2036, 2, 18, 9, 0))
    late_cycle(svc, clock, "W1", "J2", T(2036, 2, 20, 9, 0))
    assert svc.member_status("W1").suspended_until == T(2036, 3, 6, 9, 1)
    b = svc.book("M1", "I1", T(2036, 2, 25, 9, 0), T(2036, 2, 27, 9, 0))
    want = (T(2036, 2, 25, 9, 0), T(2036, 2, 26, 9, 0))
    assert svc.join_waitlist("W1", "I1", *want) == 1
    assert svc.join_waitlist("W2", "I1", *want) == 2
    svc.cancel(b)
    autos = [e for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]
    assert [e.data["member_id"] for e in autos] == ["W2"]
    notes = [e for e in svc.events() if e.type == "NOTIFICATION"]
    assert [e.data["member_id"] for e in notes] == ["W2"]
    assert svc.member_status("W1").active_bookings == 0
