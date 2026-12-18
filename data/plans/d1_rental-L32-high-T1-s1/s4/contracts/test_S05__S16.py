"""Boundary tests S05 -> S16 (rescheduling with promo re-application)."""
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


def test_positive_and_negative_delta(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_item("I2", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    b1 = svc.book("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 16, 9))
    assert svc.reschedule(b1, dt(2031, 2, 18, 9), dt(2031, 2, 22, 9)) == Decimal("82.40")
    b = svc.booking(b1)
    assert (b.start, b.end, b.status, b.price) == (dt(2031, 2, 18, 9), dt(2031, 2, 22, 9), "BOOKED", Decimal("117.26"))
    assert svc.events()[-1].type == "RESCHEDULED"
    assert svc.events()[-1].data == {"booking_id": b1, "delta": Decimal("82.40")}
    b2 = svc.book("M1", "I2", dt(2031, 2, 15, 9), dt(2031, 2, 19, 9))
    assert svc.booking(b2).price == Decimal("123.13")
    d = svc.reschedule(b2, dt(2031, 2, 15, 9), dt(2031, 2, 16, 9))
    assert d == Decimal("-88.27") and d.as_tuple().exponent == -2
    assert svc.booking(b2).price == Decimal("34.86")


def test_promo_reapplied_without_validity_check(svc, clock):
    clock.set(dt(2031, 2, 1, 9))
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9), promo_code="GXZQB55")
    assert svc.booking(bid).price == Decimal("17.23")
    clock.set(dt(2031, 2, 13, 9))   # code expired on 2031-02-12 09:00
    assert svc.reschedule(bid, dt(2031, 2, 25, 9), dt(2031, 2, 27, 9)) == Decimal("17.22")
    assert svc.booking(bid).price == Decimal("34.45")


def test_reschedule_does_not_count_promo_use(svc):
    for i in range(1, 4):
        svc.add_item(f"I{i}", "camera", "100000.00")
        svc.add_member(f"M{i}", f"Member {i}", "GOLD")
    bid = svc.book("M1", "I1", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9), promo_code="GQVYB50")
    svc.reschedule(bid, dt(2031, 2, 20, 9), dt(2031, 2, 21, 9))
    svc.book("M2", "I2", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9), promo_code="GQVYB50")
    assert code_of(svc.book, "M3", "I3", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9), promo_code="GQVYB50") == "PROMO_INVALID"


def test_reschedule_errors_and_self_overlap(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    b1 = svc.book("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 16, 9))
    svc.book("M2", "I1", dt(2031, 2, 20, 9), dt(2031, 2, 21, 9))
    n = len(svc.events())
    assert code_of(svc.reschedule, "B99", dt(2031, 2, 15, 9), dt(2031, 2, 16, 9)) == "NOT_FOUND"
    assert code_of(svc.reschedule, b1, dt(2031, 2, 16, 9), dt(2031, 2, 16, 9)) == "INVALID_PERIOD"
    assert code_of(svc.reschedule, b1, dt(2031, 2, 13, 8), dt(2031, 2, 16, 9)) == "INVALID_PERIOD"
    assert code_of(svc.reschedule, b1, dt(2031, 2, 19, 9), dt(2031, 2, 20, 9)) == "ITEM_UNAVAILABLE"
    assert code_of(svc.reschedule, b1, datetime(2031, 2, 15, 9), dt(2031, 2, 16, 9)) == "INVALID_ARGUMENT"
    assert len(svc.events()) == n
    assert svc.booking(b1).price == Decimal("34.86")
    # overlapping its own old period is fine
    svc.reschedule(b1, dt(2031, 2, 15, 9), dt(2031, 2, 17, 9))
    assert svc.booking(b1).end == dt(2031, 2, 17, 9)
    svc.cancel(b1)
    assert code_of(svc.reschedule, b1, dt(2031, 2, 15, 9), dt(2031, 2, 16, 9)) == "INVALID_STATE"
