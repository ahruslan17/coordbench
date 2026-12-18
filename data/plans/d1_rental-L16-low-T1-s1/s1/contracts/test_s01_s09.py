"""Boundary tests s01_s09: maintenance triggered from the return flow."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental


def T(y, mo, d, h=9, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def rent(svc, clock, member, item, start):
    """Book a 1-day rental, pick it up at start, return it 1 h early."""
    bid = svc.book(member, item, start, start + timedelta(days=1))
    clock.set(start)
    svc.pick_up(bid)
    clock.set(start + timedelta(hours=23))
    svc.return_item(bid)
    return bid


@pytest.fixture
def clock():
    return Clock(T(2034, 9, 18))


@pytest.fixture
def svc(clock):
    s = rental.RentalService(clock)
    s.add_item("I1", "tent", "1000.00")
    s.add_item("I2", "tent", "1000.00")
    for m in ("M1", "M2", "M3"):
        s.add_member(m, m)
    return s


def test_event_order_and_cancellation(svc, clock):
    victim = svc.book("M2", "I1", T(2034, 9, 26, 12), T(2034, 9, 27, 12))
    survivor = svc.book("M3", "I1", T(2034, 9, 28), T(2034, 9, 29))
    rent(svc, clock, "M1", "I1", T(2034, 9, 19))
    rent(svc, clock, "M1", "I1", T(2034, 9, 22))
    n = len(svc.events())
    last = rent(svc, clock, "M1", "I1", T(2034, 9, 25))
    evs = [e for e in svc.events(n) if e.type not in ("BOOKED", "PICKED_UP")]
    assert [e.type for e in evs] == ["RETURNED", "MAINTENANCE_STARTED", "CANCELLED"]
    assert evs[0].data["booking_id"] == last
    assert evs[1].data == {"item_id": "I1", "until": T(2034, 9, 26, 20)}
    assert evs[2].data == {"booking_id": victim, "refund": Decimal("49.40"), "reason": "maintenance"}
    seqs = [e.seq for e in svc.events()]
    assert seqs == list(range(1, len(seqs) + 1))
    assert svc.booking(victim).status == "CANCELLED"
    assert svc.booking(survivor).status == "BOOKED"
    assert svc.member_status("M2").active_bookings == 0


def test_window_blocks_and_ends(svc, clock):
    for d in (19, 22, 25):
        rent(svc, clock, "M1", "I1", T(2034, 9, d))
    assert svc.item_status("I1") == "MAINTENANCE"
    n = len(svc.events())
    assert code_of(svc.book, "M2", "I1", T(2034, 9, 26, 19, 59), T(2034, 9, 27, 20)) == "ITEM_UNAVAILABLE"
    assert code_of(svc.quote, "M2", "I1", T(2034, 9, 26, 19, 59), T(2034, 9, 27, 20)) == "ITEM_UNAVAILABLE"
    assert len(svc.events()) == n
    clock.set(T(2034, 9, 26, 20))
    assert svc.item_status("I1") == "AVAILABLE"
    svc.book("M2", "I1", T(2034, 9, 26, 20), T(2034, 9, 27, 20))


def test_counter_resets_and_is_per_item(svc, clock):
    rent(svc, clock, "M1", "I1", T(2034, 9, 19))
    rent(svc, clock, "M1", "I2", T(2034, 9, 20))
    rent(svc, clock, "M1", "I1", T(2034, 9, 22))
    assert svc.item_status("I1") == "AVAILABLE"
    assert svc.item_status("I2") == "AVAILABLE"
    rent(svc, clock, "M1", "I1", T(2034, 9, 25))
    assert svc.item_status("I1") == "MAINTENANCE"
    rent(svc, clock, "M1", "I1", T(2034, 9, 28))
    rent(svc, clock, "M1", "I1", T(2034, 10, 1))
    assert svc.item_status("I1") == "AVAILABLE"
    assert len([e for e in svc.events() if e.type == "MAINTENANCE_STARTED"]) == 1
    rent(svc, clock, "M1", "I1", T(2034, 10, 4))
    assert svc.item_status("I1") == "MAINTENANCE"
    assert len([e for e in svc.events() if e.type == "MAINTENANCE_STARTED"]) == 2


def test_rejected_return_does_not_count(svc, clock):
    b1 = rent(svc, clock, "M1", "I1", T(2034, 9, 19))
    rent(svc, clock, "M1", "I1", T(2034, 9, 22))
    assert code_of(svc.return_item, b1) == "INVALID_STATE"
    assert svc.item_status("I1") == "AVAILABLE"
    assert not [e for e in svc.events() if e.type == "MAINTENANCE_STARTED"]
