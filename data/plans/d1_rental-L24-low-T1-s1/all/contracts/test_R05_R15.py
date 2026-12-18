"""Boundary R05 -> R15: a bundle uses the promo code item by item and rolls back on failure."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental


def U(*a):
    return datetime(*a, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


@pytest.fixture
def svc():
    s = rental.RentalService(Clock(U(2033, 2, 11, 9)))
    for i in ("I1", "I2", "I3"):
        s.add_item(i, "city_bike", "100000.00")
    s.add_member("G", "Gold", "GOLD")
    s.add_bundle("K3", ["I1", "I2", "I3"])
    s.add_bundle("K2", ["I2", "I1"])
    return s


def test_bundle_exhausts_code_and_rolls_back(svc):
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.book_bundle("G", "K3", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")
    assert ei.value.code == "PROMO_INVALID"
    assert svc.member_status("G").active_bookings == 0
    assert len(svc.events()) == n
    ids = svc.book_bundle("G", "K2", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")
    assert ids == ["B1", "B2"]
    assert [svc.booking(b).item_id for b in ids] == ["I2", "I1"]
    assert all(svc.booking(b).price == Decimal("5.76") for b in ids)
    booked = [e for e in svc.events() if e.type == "BOOKED"]
    assert [e.data["booking_id"] for e in booked] == ["B1", "B2"]
    assert all(e.data["auto"] is False for e in booked)


def test_add_bundle_validation(svc):
    for args, code in [
        (("K9", ["I1"]), "INVALID_ARGUMENT"),
        (("K9", ["I1", "I1"]), "INVALID_ARGUMENT"),
        (("K9", ["I1", "NOPE"]), "NOT_FOUND"),
        (("K2", ["I1", "I3"]), "DUPLICATE_ID"),
    ]:
        with pytest.raises(rental.DomainError) as ei:
            svc.add_bundle(*args)
        assert ei.value.code == code
    with pytest.raises(rental.DomainError) as ei:
        svc.book_bundle("G", "NOPE", U(2033, 2, 12, 9), U(2033, 2, 14, 9))
    assert ei.value.code == "NOT_FOUND"
