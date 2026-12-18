"""Boundary tests waitlist__maintenance (s12-waitlist -> s13-maintenance)."""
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
    for m in ("M1", "M2", "W1", "W2"):
        svc.add_member(m, m, "GOLD")
    bm = svc.book("M2", "I1", U(2031, 4, 15, 8), U(2031, 4, 17, 8))
    assert svc.join_waitlist("W1", "I1", U(2031, 4, 16, 10), U(2031, 4, 16, 20)) == 1
    assert svc.join_waitlist("W2", "I1", U(2031, 4, 15, 9), U(2031, 4, 15, 20)) == 2
    return svc, c, bm


def _cycles(svc, clock, n):
    for k in range(n):
        day = U(2031, 4, 1 + 3 * k, 8)
        clock.set(day)
        b = svc.book("M1", "I1", day + timedelta(hours=1), day + timedelta(hours=25))
        clock.set(day + timedelta(hours=1))
        svc.pick_up(b)
        clock.set(day + timedelta(hours=24))
        svc.return_item(b)


def test_fifth_return_event_order_and_waitlist_after_maintenance(env):
    svc, clock, bm = env
    _cycles(svc, clock, 5)  # 5th return at 2031-04-14 08:00
    evs = svc.events()
    i = max(k for k, e in enumerate(evs) if e.type == "RETURNED")
    after = evs[i + 1:]
    assert [e.type for e in after] == ["MAINTENANCE_STARTED", "CANCELLED", "BOOKED", "NOTIFICATION"]
    assert after[0].data == {"item_id": "I1", "until": U(2031, 4, 16, 8)}
    assert after[1].data == {"booking_id": bm, "refund": Decimal("50.50"), "reason": "maintenance"}
    assert after[2].data["member_id"] == "W1" and after[2].data["auto"] is True
    assert after[3].data["member_id"] == "W1" and after[3].data["kind"] == "waitlist"
    assert svc.booking(bm).status == "CANCELLED"
    assert svc.item_status("I1") == "MAINTENANCE"
    # W2's period lies inside the maintenance window: still unavailable, not served
    assert [e.data["member_id"] for e in evs if e.type == "BOOKED" and e.data.get("auto")] == ["W1"]
    seqs = [e.seq for e in evs]
    assert seqs == list(range(1, len(evs) + 1))


def test_four_returns_no_maintenance(env):
    svc, clock, bm = env
    _cycles(svc, clock, 4)
    assert svc.item_status("I1") == "AVAILABLE"
    assert svc.booking(bm).status == "BOOKED"
    assert not [e for e in svc.events() if e.type in ("MAINTENANCE_STARTED", "NOTIFICATION")]
