"""Boundary tests R01 -> R17 (maintenance after every 3 returns)."""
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
    s.add_item("I1", "camera", "100000.00")
    s.add_member("M1", "Member One", "GOLD")
    s.add_member("M2", "Member Two", "GOLD")
    s.add_member("M3", "Member Three", "GOLD")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def cycle(svc, clock, day, damaged=False):
    """M1 books I1 [day, day+1d), picks up at day, returns 1 h before the end."""
    bid = svc.book("M1", "I1", day, day + timedelta(days=1))
    clock.set(day)
    svc.pick_up(bid)
    clock.set(day + timedelta(hours=23))
    svc.return_item(bid, damaged=damaged)
    return bid


def test_third_return_starts_maintenance(svc, clock):
    cycle(svc, clock, T(2036, 2, 18, 9, 0))
    cycle(svc, clock, T(2036, 2, 21, 9, 0))
    assert svc.item_status("I1") == "AVAILABLE"
    cycle(svc, clock, T(2036, 2, 24, 9, 0))   # returned 2036-02-25 08:00
    assert svc.item_status("I1") == "MAINTENANCE"
    ev = [e for e in svc.events() if e.type == "MAINTENANCE_STARTED"]
    assert len(ev) == 1 and ev[0].data == {"item_id": "I1", "until": T(2036, 2, 25, 20, 0)}
    assert err(svc.book, "M2", "I1", T(2036, 2, 25, 19, 59), T(2036, 2, 26, 20, 0)) == "ITEM_UNAVAILABLE"
    clock.set(T(2036, 2, 25, 20, 0))
    assert svc.item_status("I1") == "AVAILABLE"
    svc.book("M2", "I1", T(2036, 2, 25, 20, 0), T(2036, 2, 26, 20, 0))


def test_overlapping_bookings_cancelled_with_refund(svc, clock):
    cycle(svc, clock, T(2036, 2, 18, 9, 0))
    cycle(svc, clock, T(2036, 2, 21, 9, 0))
    third = svc.book("M1", "I1", T(2036, 2, 24, 9, 0), T(2036, 2, 25, 9, 0))
    hit = svc.book("M2", "I1", T(2036, 2, 25, 13, 0), T(2036, 2, 26, 13, 0))
    safe = svc.book("M3", "I1", T(2036, 2, 27, 9, 0), T(2036, 2, 28, 9, 0))
    clock.set(T(2036, 2, 24, 9, 0))
    svc.pick_up(third)
    clock.set(T(2036, 2, 25, 8, 0))
    n = len(svc.events())
    svc.return_item(third)
    new = svc.events()[n:]
    assert [e.type for e in new] == ["RETURNED", "MAINTENANCE_STARTED", "CANCELLED"]
    assert new[2].data == {"booking_id": hit, "refund": Decimal("15.31"), "reason": "maintenance"}
    assert svc.booking(hit).status == "CANCELLED"
    assert svc.booking(safe).status == "BOOKED"
    assert svc.member_status("M2").active_bookings == 0


def test_counter_resets_after_maintenance(svc, clock):
    for day in (T(2036, 2, 18, 9, 0), T(2036, 2, 21, 9, 0), T(2036, 2, 24, 9, 0),
                T(2036, 2, 27, 9, 0), T(2036, 3, 1, 9, 0)):
        cycle(svc, clock, day)
    assert svc.item_status("I1") == "AVAILABLE"
    cycle(svc, clock, T(2036, 3, 4, 9, 0))
    assert svc.item_status("I1") == "MAINTENANCE"
    assert len([e for e in svc.events() if e.type == "MAINTENANCE_STARTED"]) == 2


def test_repair_has_priority_over_maintenance(svc, clock):
    cycle(svc, clock, T(2036, 2, 18, 9, 0))
    cycle(svc, clock, T(2036, 2, 21, 9, 0))
    cycle(svc, clock, T(2036, 2, 24, 9, 0), damaged=True)
    assert svc.item_status("I1") == "REPAIR"
    assert len([e for e in svc.events() if e.type == "MAINTENANCE_STARTED"]) == 1
