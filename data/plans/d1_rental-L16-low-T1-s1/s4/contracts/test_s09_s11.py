"""Boundary tests s09_s11: maintenance cancellation issues a 'maintenance' credit note."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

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


def rent(svc, clock, member, item, start):
    bid = svc.book(member, item, start, start + timedelta(days=1))
    clock.set(start)
    svc.pick_up(bid)
    clock.set(start + timedelta(hours=23))
    svc.return_item(bid)
    return bid


def test_maintenance_note():
    clock = Clock(T(2034, 9, 18))
    svc = rental.RentalService(clock)
    svc.add_item("I1", "tent", "1000.00")
    svc.add_member("M1", "One")
    svc.add_member("M2", "Two", "GOLD")
    victim = svc.book("M2", "I1", T(2034, 9, 26, 12), T(2034, 9, 27, 12))
    price = svc.booking(victim).price
    assert price == Decimal("45.45")
    rented = [rent(svc, clock, "M1", "I1", T(2034, 9, d)) for d in (19, 22, 25)]
    notes = svc.credit_notes(victim)
    assert len(notes) == 1
    assert notes[0].booking_id == victim
    assert notes[0].amount == Decimal("-45.45")
    assert notes[0].reason == "maintenance"
    for b in rented:
        assert svc.credit_notes(b) == []
    cancelled = [e for e in svc.events() if e.type == "CANCELLED"]
    assert [e.data["reason"] for e in cancelled] == ["maintenance"]
    assert cancelled[0].data["refund"] == Decimal("45.45")
