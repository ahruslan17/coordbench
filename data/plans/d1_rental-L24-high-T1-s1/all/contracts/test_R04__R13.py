"""Boundary tests R04 -> R13 (reschedule re-prices with the stored promo code)."""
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
    for i in range(1, 4):
        s.add_item(f"I{i}", "camera", "100000.00")
        s.add_member(f"M{i}", f"Member {i}", "BRONZE")
    s.add_member("G", "Gold", "GOLD")
    s.add_member("G2", "Gold Two", "GOLD")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def is_money(x):
    return isinstance(x, Decimal) and x.as_tuple().exponent == -2


def test_positive_delta(svc):
    bid = svc.book("G", "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0))
    d = svc.reschedule(bid, T(2036, 2, 22, 9, 0), T(2036, 2, 26, 9, 0))
    assert d == Decimal("52.06") and is_money(d)
    b = svc.booking(bid)
    assert (b.start, b.end, b.status, b.price) == (T(2036, 2, 22, 9, 0), T(2036, 2, 26, 9, 0), "BOOKED", Decimal("67.37"))
    ev = [e for e in svc.events() if e.type == "RESCHEDULED"][-1]
    assert ev.data == {"booking_id": bid, "delta": Decimal("52.06")}


def test_negative_delta(svc):
    bid = svc.book("G", "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 23, 9, 0))
    assert svc.reschedule(bid, T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0)) == Decimal("-45.94")
    assert svc.booking(bid).price == Decimal("15.31")


def test_promo_reapplied_after_expiry(svc, clock):
    bid = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 20, 9, 0), promo_code="SYFKV83")
    assert svc.booking(bid).price == Decimal("24.36")
    clock.set(T(2036, 4, 17, 9, 0))   # SYFKV83 no longer valid
    # Mon-Wed in high season: 43.50 - 13.05 = 30.45
    assert svc.reschedule(bid, T(2036, 4, 21, 9, 0), T(2036, 4, 23, 9, 0)) == Decimal("6.09")
    assert svc.booking(bid).price == Decimal("30.45")


def test_reschedule_does_not_consume_promo_use(svc):
    bid = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 20, 9, 0), promo_code="SELGU21")
    # Fri-Sun: 34.80 + 3.48 - 27.00 = 11.28
    assert svc.reschedule(bid, T(2036, 2, 22, 9, 0), T(2036, 2, 24, 9, 0)) == Decimal("3.48")
    svc.reschedule(bid, T(2036, 2, 18, 9, 0), T(2036, 2, 20, 9, 0))
    svc.book("M2", "I2", T(2036, 2, 18, 9, 0), T(2036, 2, 20, 9, 0), promo_code="SELGU21")
    assert err(svc.book, "M3", "I3", T(2036, 2, 18, 9, 0), T(2036, 2, 20, 9, 0), promo_code="SELGU21") == "PROMO_INVALID"


def test_errors_and_self_overlap(svc, clock):
    bid = svc.book("G", "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0))
    svc.book("G2", "I1", T(2036, 2, 25, 9, 0), T(2036, 2, 26, 9, 0))
    assert err(svc.reschedule, "B99", T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0)) == "NOT_FOUND"
    assert err(svc.reschedule, bid, T(2036, 2, 20, 9, 0), T(2036, 2, 19, 9, 0)) == "INVALID_PERIOD"
    assert err(svc.reschedule, bid, T(2036, 2, 16, 9, 0), T(2036, 2, 18, 9, 0)) == "INVALID_PERIOD"
    assert err(svc.reschedule, bid, datetime(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0)) == "INVALID_ARGUMENT"
    assert err(svc.reschedule, bid, T(2036, 2, 25, 9, 0), T(2036, 2, 26, 9, 0)) == "ITEM_UNAVAILABLE"
    b = svc.booking(bid)
    assert (b.start, b.end, b.price) == (T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0), Decimal("15.31"))
    assert svc.reschedule(bid, T(2036, 2, 19, 10, 0), T(2036, 2, 20, 10, 0)) == Decimal("0.00")
    svc.cancel(bid)
    assert err(svc.reschedule, bid, T(2036, 2, 21, 9, 0), T(2036, 2, 22, 9, 0)) == "INVALID_STATE"


def test_picked_up_cannot_be_rescheduled(svc, clock):
    bid = svc.book("G", "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0))
    clock.set(T(2036, 2, 19, 9, 0))
    svc.pick_up(bid)
    assert err(svc.reschedule, bid, T(2036, 2, 21, 9, 0), T(2036, 2, 22, 9, 0)) == "INVALID_STATE"
