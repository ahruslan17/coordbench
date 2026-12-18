"""Boundary tests S01 -> S20 (scheduled maintenance after every 3 returns)."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental

UTC = timezone.utc


def dt(*a):
    return datetime(*a, tzinfo=UTC)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return Clock(dt(2031, 2, 13, 9))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def _three_returns(svc, clock, extra=None):
    """Book three rentals of I1 for M1 (GOLD) plus `extra` bookings, then run the three rentals."""
    starts = [dt(2031, 2, 14, 9), dt(2031, 2, 17, 9), dt(2031, 2, 20, 9)]
    bids = [svc.book("M1", "I1", s, s.replace(day=s.day + 1)) for s in starts]
    extra_ids = [svc.book(m, "I1", s, e) for (m, s, e) in (extra or [])]
    for bid, s in zip(bids, starts):
        clock.set(s)
        svc.pick_up(bid)
        clock.set(s.replace(day=s.day + 1, hour=8))
        if bid == bids[-1]:
            n = len(svc.events())
        svc.return_item(bid)
    return extra_ids, n


@pytest.fixture
def setup(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    svc.add_member("M3", "Three", "GOLD")
    return svc


def test_maintenance_window(setup, clock):
    svc = setup
    _three_returns(svc, clock)
    assert svc.item_status("I1") == "MAINTENANCE"
    e = [x for x in svc.events() if x.type == "MAINTENANCE_STARTED"][0]
    assert e.data == {"item_id": "I1", "until": dt(2031, 2, 22, 8)}
    assert code_of(svc.book, "M2", "I1", dt(2031, 2, 22, 7, 59), dt(2031, 2, 23, 8)) == "ITEM_UNAVAILABLE"
    clock.set(dt(2031, 2, 22, 8))
    assert svc.item_status("I1") == "AVAILABLE"
    svc.book("M2", "I1", dt(2031, 2, 22, 8), dt(2031, 2, 23, 8))


def test_overlapping_bookings_cancelled_with_full_refund(setup, clock):
    svc = setup
    extra = [("M2", dt(2031, 2, 21, 20), dt(2031, 2, 22, 20)),
             ("M3", dt(2031, 2, 23, 9), dt(2031, 2, 24, 9))]
    (b_overlap, b_later), n = _three_returns(svc, clock, extra)
    assert svc.booking(b_overlap).price == Decimal("31.69")
    new = svc.events(n)
    assert [e.type for e in new] == ["RETURNED", "MAINTENANCE_STARTED", "CANCELLED"]
    assert new[2].data == {"booking_id": b_overlap, "refund": Decimal("31.69"), "reason": "maintenance"}
    assert svc.booking(b_overlap).status == "CANCELLED"
    assert svc.booking(b_later).status == "BOOKED"


def test_two_returns_no_maintenance(setup, clock):
    svc = setup
    for s in (dt(2031, 2, 14, 9), dt(2031, 2, 17, 9)):
        bid = svc.book("M1", "I1", s, s.replace(day=s.day + 1))
        clock.set(s)
        svc.pick_up(bid)
        clock.set(s.replace(day=s.day + 1, hour=8))
        svc.return_item(bid)
    assert svc.item_status("I1") == "AVAILABLE"
    assert "MAINTENANCE_STARTED" not in [e.type for e in svc.events()]
