"""Boundary tests S05 -> S18 (bundles check and use promo codes per item)."""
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


def test_bundle_prices_and_events(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_item("I2", "lens", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_bundle("K", ["I2", "I1"])
    assert svc.events()[-1].type == "BUNDLE_ADDED" and svc.events()[-1].data == {"bundle_id": "K"}
    ids = svc.book_bundle("M1", "K", dt(2031, 2, 15, 9), dt(2031, 2, 17, 9))
    assert ids == ["B1", "B2"]
    assert [svc.booking(b).item_id for b in ids] == ["I2", "I1"]
    assert [svc.booking(b).price for b in ids] == [Decimal("113.85"), Decimal("69.73")]
    booked = [e for e in svc.events() if e.type == "BOOKED"]
    assert [e.data["item_id"] for e in booked] == ["I2", "I1"]
    assert all(e.data["auto"] is False for e in booked)


def test_bundle_exhausts_promo_and_rolls_back(svc):
    for i in range(1, 4):
        svc.add_item(f"I{i}", "camera", "100000.00")
    svc.add_item("I9", "camera", "100000.00")
    svc.add_member("M0", "Zero", "GOLD")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    svc.book("M0", "I9", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9), promo_code="GQVYB50")  # use 1 of 2
    svc.add_bundle("K", ["I1", "I2"])
    n = len(svc.events())
    assert code_of(svc.book_bundle, "M1", "K", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9), promo_code="GQVYB50") == "PROMO_INVALID"
    assert len(svc.events()) == n
    assert svc.member_status("M1").active_bookings == 0
    # the use taken by the first bundle item was rolled back
    bid = svc.book("M2", "I3", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9), promo_code="GQVYB50")
    assert bid == "B2"


def test_bundle_validation(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_item("I2", "lens", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    assert code_of(svc.add_bundle, "K", ["I1"]) == "INVALID_ARGUMENT"
    assert code_of(svc.add_bundle, "K", ["I1", "I1"]) == "INVALID_ARGUMENT"
    assert code_of(svc.add_bundle, "K", ["I1", "IX"]) == "NOT_FOUND"
    svc.add_bundle("K", ("I1", "I2"))
    assert code_of(svc.add_bundle, "K", ["I1", "I2"]) == "DUPLICATE_ID"
    assert code_of(svc.book_bundle, "M1", "NOPE", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9)) == "NOT_FOUND"
    assert code_of(svc.book_bundle, "MX", "K", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9)) == "NOT_FOUND"


def test_bundle_all_or_nothing_on_unavailable(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_item("I2", "lens", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    svc.add_bundle("K", ["I1", "I2"])
    svc.book("M2", "I2", dt(2031, 2, 15, 9), dt(2031, 2, 17, 9))
    assert code_of(svc.book_bundle, "M1", "K", dt(2031, 2, 15, 9), dt(2031, 2, 17, 9)) == "ITEM_UNAVAILABLE"
    assert svc.member_status("M1").active_bookings == 0
    assert svc.item_status("I1") == "AVAILABLE"
