"""Boundary tests R04 -> R15 (promo codes inside all-or-nothing bundle booking)."""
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
    s.add_member("G", "Gold", "GOLD")
    s.add_member("B", "Bronze", "BRONZE")
    s.add_bundle("K3", ["I1", "I2", "I3"])
    s.add_bundle("K2", ["I1", "I2"])
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


S, E = T(2036, 2, 19, 9, 0), T(2036, 2, 21, 9, 0)


def test_bundle_exhausts_code_and_rolls_back(svc):
    n_events = len(svc.events())
    assert err(svc.book_bundle, "G", "K3", S, E, promo_code="SELGU21") == "PROMO_INVALID"
    assert svc.member_status("G").active_bookings == 0
    assert len(svc.events()) == n_events
    # the failed bundle consumed neither uses nor booking ids
    ids = svc.book_bundle("G", "K2", S, E, promo_code="SELGU21")
    assert ids == ["B1", "B2"]
    # camera: 34.80 - 27.00 - 0.94 ; lens: 118.70 - 27.00 - 11.00
    assert svc.booking(ids[0]).price == Decimal("6.86")
    assert svc.booking(ids[1]).price == Decimal("80.70")
    assert err(svc.book, "B", "I4", S, E, promo_code="SELGU21") == "PROMO_INVALID"


def test_percent_code_per_item(svc):
    ids = svc.book_bundle("G", "K2", S, E, promo_code="SYFKV83")
    # camera: 34.80 - 10.44 - 2.92 ; lens: 118.70 - 35.61 - 9.97
    assert [svc.booking(b).price for b in ids] == [Decimal("21.44"), Decimal("73.12")]


def test_invalid_code_fails_first_item(svc):
    assert err(svc.book_bundle, "G", "K2", S, E, promo_code="NOPE") == "PROMO_INVALID"
    assert svc.member_status("G").active_bookings == 0
