"""Boundary tests S01 -> S03 (pricing engine -> duration discount; core validation)."""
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


@pytest.mark.parametrize("end, price", [
    (dt(2031, 3, 8, 9), "103.35"),
    (dt(2031, 3, 9, 9), "130.65"),
    (dt(2031, 3, 12, 9), "210.83"),
    (dt(2031, 3, 19, 9), "372.06"),
])
def test_duration_steps(svc, end, price):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    assert svc.quote("M1", "I1", dt(2031, 3, 5, 9), end) == Decimal(price)


def test_partial_day_counts_as_full_day(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    assert svc.quote("M1", "I1", dt(2031, 3, 5, 9), dt(2031, 3, 8, 9, 1)) == Decimal("130.65")


def test_core_validation_codes(svc):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    n = len(svc.events())
    assert code_of(svc.add_item, "I1", "camera", "10.00") == "DUPLICATE_ID"
    assert code_of(svc.add_item, "I2", "tripod", "10.00") == "INVALID_ARGUMENT"
    assert code_of(svc.add_item, "I2", "camera", "0") == "INVALID_ARGUMENT"
    assert code_of(svc.add_item, "I2", "camera", 12.5) == "INVALID_ARGUMENT"
    assert code_of(svc.add_member, "M1", "Again") == "DUPLICATE_ID"
    assert code_of(svc.add_member, "M2", "Two", "PLATINUM") == "INVALID_ARGUMENT"
    naive = datetime(2031, 3, 5, 9)
    assert code_of(svc.quote, "M1", "I1", naive, dt(2031, 3, 6, 9)) == "INVALID_ARGUMENT"
    assert code_of(svc.quote, "MX", "I1", dt(2031, 3, 5, 9), dt(2031, 3, 6, 9)) == "NOT_FOUND"
    assert code_of(svc.quote, "M1", "IX", dt(2031, 3, 5, 9), dt(2031, 3, 6, 9)) == "NOT_FOUND"
    assert code_of(svc.quote, "M1", "I1", dt(2031, 3, 5, 9), dt(2031, 3, 5, 9)) == "INVALID_PERIOD"
    assert code_of(svc.book, "M1", "I1", dt(2031, 2, 13, 8), dt(2031, 2, 14, 9)) == "INVALID_PERIOD"
    assert len(svc.events()) == n
    # start == now is allowed
    assert svc.quote("M1", "I1", dt(2031, 2, 13, 9), dt(2031, 2, 14, 9)) == Decimal("34.45")
