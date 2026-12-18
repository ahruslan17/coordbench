"""Boundary tests s01_s11: return pipeline + item blocks + refund helper (S01) -> maintenance (S11)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import DomainError

UTC = timezone.utc
D = Decimal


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
    return Clock(dt(2031, 2, 4, 9, 0))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


STARTS = [dt(2031, 2, 5, 9), dt(2031, 2, 8, 9), dt(2031, 2, 11, 9)]


def _setup(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    own = [svc.book("M1", "I1", s, s + timedelta(days=1)) for s in STARTS]
    hit = svc.book("M2", "I1", dt(2031, 2, 12, 10), dt(2031, 2, 12, 11))    # overlaps maintenance
    miss = svc.book("M2", "I1", dt(2031, 2, 12, 20), dt(2031, 2, 12, 21))   # starts at its end
    return own, hit, miss


def _cycle(svc, clock, bid, start):
    clock.set(start)
    svc.pick_up(bid)
    clock.set(start + timedelta(hours=23))
    return svc.return_item(bid)


def test_two_returns_no_maintenance(svc, clock):
    own, hit, miss = _setup(svc)
    _cycle(svc, clock, own[0], STARTS[0])
    _cycle(svc, clock, own[1], STARTS[1])
    assert svc.item_status("I1") == "AVAILABLE"
    assert "MAINTENANCE_STARTED" not in [e.type for e in svc.events()]


def test_third_return_starts_maintenance_and_cancels_overlapping(svc, clock):
    own, hit, miss = _setup(svc)
    for bid, s in zip(own, STARTS):
        _cycle(svc, clock, bid, s)
    assert clock.now() == dt(2031, 2, 12, 8)
    assert svc.item_status("I1") == "MAINTENANCE"
    evs = svc.events()
    assert [e.type for e in evs[-3:]] == ["RETURNED", "MAINTENANCE_STARTED", "CANCELLED"]
    assert evs[-2].data == {"item_id": "I1", "until": dt(2031, 2, 12, 20)}
    assert evs[-1].data == {"booking_id": hit, "refund": D("44.39"), "reason": "maintenance"}
    assert [e.seq for e in evs] == list(range(1, len(evs) + 1))
    assert svc.booking(hit).status == "CANCELLED"
    assert svc.booking(miss).status == "BOOKED"
    assert svc.member_status("M2").active_bookings == 1
    assert code_of(svc.book, "M1", "I1", dt(2031, 2, 12, 19), dt(2031, 2, 12, 20)) == "ITEM_UNAVAILABLE"
    assert code_of(svc.quote, "M1", "I1", dt(2031, 2, 12, 19), dt(2031, 2, 12, 20)) == "ITEM_UNAVAILABLE"


def test_maintenance_ends_half_open(svc, clock):
    own, hit, miss = _setup(svc)
    for bid, s in zip(own, STARTS):
        _cycle(svc, clock, bid, s)
    clock.set(dt(2031, 2, 12, 19, 59))
    assert svc.item_status("I1") == "MAINTENANCE"
    clock.set(dt(2031, 2, 12, 20, 0))
    assert svc.item_status("I1") == "AVAILABLE"
    svc.pick_up(miss)
    assert svc.item_status("I1") == "RENTED"
