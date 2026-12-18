"""Boundary tests R10 -> R15 (bundle items count against the concurrent limit)."""
import sys
from datetime import datetime, timezone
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
    s.add_item("I2", "lens", "100000.00")
    s.add_item("I3", "drone", "100000.00")
    s.add_item("I4", "camera", "100000.00")
    s.add_member("B", "Bronze", "BRONZE")
    s.add_member("G", "Gold", "GOLD")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


S, E = T(2036, 2, 19, 9, 0), T(2036, 2, 21, 9, 0)


def test_bronze_three_item_bundle_exceeds_limit(svc):
    svc.add_bundle("K3", ["I1", "I2", "I3"])
    n = len(svc.events())
    assert err(svc.book_bundle, "B", "K3", S, E) == "LIMIT_EXCEEDED"
    assert svc.member_status("B").active_bookings == 0
    assert len(svc.events()) == n


def test_existing_booking_plus_bundle_exceeds_limit(svc):
    svc.add_bundle("K2", ["I1", "I2"])
    svc.book("B", "I4", S, E)
    assert err(svc.book_bundle, "B", "K2", S, E) == "LIMIT_EXCEEDED"
    assert svc.member_status("B").active_bookings == 1
    assert svc.book("B", "I1", S, E) == "B2"


def test_gold_bundle_books_in_order(svc):
    svc.add_bundle("K", ["I2", "I1"])
    ids = svc.book_bundle("G", "K", S, E)
    assert [svc.booking(b).item_id for b in ids] == ["I2", "I1"]
    assert [svc.booking(b).price for b in ids] == [Decimal("104.46"), Decimal("30.62")]
    assert svc.member_status("G").active_bookings == 2
    booked = [e for e in svc.events() if e.type == "BOOKED"]
    assert [e.data["booking_id"] for e in booked] == ids
    assert all(e.data["auto"] is False for e in booked)


def test_add_bundle_validation(svc):
    svc.add_bundle("K", ["I1", "I2"])
    assert [e for e in svc.events() if e.type == "BUNDLE_ADDED"][-1].data == {"bundle_id": "K"}
    assert err(svc.add_bundle, "K", ["I3", "I4"]) == "DUPLICATE_ID"
    assert err(svc.add_bundle, "K1", ["I1"]) == "INVALID_ARGUMENT"
    assert err(svc.add_bundle, "K2", ["I1", "I1"]) == "INVALID_ARGUMENT"
    assert err(svc.add_bundle, "K3", ["I1", "NOPE"]) == "NOT_FOUND"
    assert err(svc.book_bundle, "G", "NOPE", S, E) == "NOT_FOUND"
