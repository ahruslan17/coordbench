"""Boundary tests R23 -> R16 (members of another branch are skipped by the waitlist)."""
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
    s.add_item("I1", "camera", "100000.00")
    s.add_member("M1", "Holder", "GOLD")
    s.add_member("WH", "Harbor waiter", "GOLD", branch_id="harbor")
    s.add_member("WA", "Airport waiter", "GOLD")
    return s


WANT = (T(2036, 2, 20, 9, 0), T(2036, 2, 21, 9, 0))


def test_other_branch_member_skipped(svc):
    b = svc.book("M1", "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 22, 9, 0))
    assert svc.join_waitlist("WH", "I1", *WANT) == 1
    assert svc.join_waitlist("WA", "I1", *WANT) == 2
    svc.cancel(b)
    autos = [e for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]
    assert [e.data["member_id"] for e in autos] == ["WA"]
    assert svc.member_status("WH").active_bookings == 0


def test_item_moved_to_waiter_branch_serves_waiter(svc, clock):
    b = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 22, 9, 0))
    svc.join_waitlist("WH", "I1", *WANT)
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(b)
    clock.set(T(2036, 2, 19, 9, 0))
    svc.return_item(b, branch_id="harbor")   # step 7 moves the item before step 8
    autos = [e for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]
    assert [e.data["member_id"] for e in autos] == ["WH"]
