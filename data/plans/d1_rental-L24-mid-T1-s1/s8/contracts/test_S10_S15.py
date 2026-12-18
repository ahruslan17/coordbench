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


def test_each_bundle_item_counts_towards_limit():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    for i in ("I1", "I2", "I3", "I4"):
        svc.add_item(i, "camera", "1000.00")
    svc.add_member("M1", "One", "SILVER")
    svc.book("M1", "I1", T(2036, 1, 15, 9), T(2036, 1, 16, 9))
    svc.book("M1", "I2", T(2036, 1, 15, 9), T(2036, 1, 16, 9))
    svc.add_bundle("K", ["I3", "I4"])
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.book_bundle("M1", "K", T(2036, 1, 15, 9), T(2036, 1, 16, 9))
    assert ei.value.code == "LIMIT_EXCEEDED"
    assert len(svc.events()) == n
    assert svc.member_status("M1").active_bookings == 2


def test_bundle_success_books_in_order():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_item("I2", "lens", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_bundle("K", ["I2", "I1"])
    ids = svc.book_bundle("M1", "K", T(2036, 1, 15, 9), T(2036, 1, 17, 9))
    assert ids == ["B1", "B2"]
    assert [svc.booking(b).item_id for b in ids] == ["I2", "I1"]
    assert [svc.booking(b).price for b in ids] == [Decimal("72.60"), Decimal("113.50")]
    booked = [e for e in svc.events() if e.type == "BOOKED"]
    assert [e.data["booking_id"] for e in booked] == ids
    assert all(e.data["auto"] is False for e in booked)
    assert svc.member_status("M1").active_bookings == 2
