from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def _cycle(svc, c, day):
    bid = svc.book("M1", "I1", T(2036, 1, day, 9), T(2036, 1, day + 1, 9))
    c.t = T(2036, 1, day, 9)
    svc.pick_up(bid)
    c.t = T(2036, 1, day + 1, 8)
    return bid


def test_third_return_starts_maintenance_and_cancels_overlapping_booking():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    svc.return_item(_cycle(svc, c, 14))
    svc.return_item(_cycle(svc, c, 17))
    assert svc.item_status("I1") == "AVAILABLE"
    last = _cycle(svc, c, 20)
    c.t = T(2036, 1, 20, 10)
    victim = svc.book("M2", "I1", T(2036, 1, 21, 14), T(2036, 1, 22, 14))
    c.t = T(2036, 1, 21, 8)
    svc.return_item(last)
    ev = svc.events()
    types = [e.type for e in ev]
    i = types.index("RETURNED", len(types) - 3)
    assert types[i:i + 3] == ["RETURNED", "MAINTENANCE_STARTED", "CANCELLED"]
    assert ev[i + 1].data == {"item_id": "I1", "until": T(2036, 1, 22, 8)}
    assert ev[i + 2].data == {"booking_id": victim, "refund": Decimal("56.75"), "reason": "maintenance"}
    assert svc.booking(victim).status == "CANCELLED"
    assert svc.item_status("I1") == "MAINTENANCE"
    with pytest.raises(rental.DomainError) as ei:
        svc.quote("M2", "I1", T(2036, 1, 22, 7, 59), T(2036, 1, 23, 8))
    assert ei.value.code == "ITEM_UNAVAILABLE"
    c.t = T(2036, 1, 22, 8)
    assert svc.item_status("I1") == "AVAILABLE"
    svc.book("M2", "I1", T(2036, 1, 22, 8), T(2036, 1, 23, 8))
