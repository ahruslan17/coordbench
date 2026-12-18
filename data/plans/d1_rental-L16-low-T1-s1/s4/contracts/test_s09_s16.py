"""Boundary tests s09_s16: maintenance and transit windows together."""
from datetime import datetime, timedelta, timezone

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
    bid = svc.book(member, item, start, start + timedelta(days=1))
    clock.set(start)
    svc.pick_up(bid)
    clock.set(start + timedelta(hours=23))
    svc.return_item(bid)
    return bid


def test_status_priority_and_blocking():
    clock = Clock(T(2034, 9, 18))
    svc = rental.RentalService(clock)
    svc.add_item("I1", "tent", "1000.00")
    svc.add_member("M1", "One")
    svc.add_member("O", "OldTown", branch_id="old_town")
    for d in (19, 22, 25):
        rent(svc, clock, "M1", "I1", T(2034, 9, d))
    assert clock.now() == T(2034, 9, 26, 8)
    assert svc.item_status("I1") == "MAINTENANCE"
    n = len(svc.events())
    svc.transfer_item("I1", "old_town")
    assert [e.type for e in svc.events(n)] == ["TRANSFER_STARTED"]
    assert svc.events()[-1].data["until"] == T(2034, 9, 27, 8)
    assert svc.item_status("I1") == "MAINTENANCE"
    clock.set(T(2034, 9, 26, 20))
    assert svc.item_status("I1") == "IN_TRANSIT"
    m = len(svc.events())
    assert code_of(svc.book, "O", "I1", T(2034, 9, 27, 7), T(2034, 9, 28)) == "ITEM_UNAVAILABLE"
    assert len(svc.events()) == m
    svc.book("O", "I1", T(2034, 9, 27, 8), T(2034, 9, 28, 8))
    clock.set(T(2034, 9, 27, 8))
    assert svc.item_status("I1") == "AVAILABLE"
