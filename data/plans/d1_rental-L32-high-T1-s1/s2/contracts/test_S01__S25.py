"""Boundary tests S01 -> S25 (utilization report)."""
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
    svc = rental.RentalService(clock)
    svc.add_item("I1", "camera", "100000.00")
    svc.add_item("I2", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    return svc


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


WINDOW = (dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))


def test_returned_half_day(svc, clock):
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 14, 21))
    svc.return_item(bid)
    rep = svc.report("utilization", WINDOW)
    assert rep == {"I1": Decimal("0.5000"), "I2": Decimal("0.0000")}
    assert rep["I2"].as_tuple().exponent == -4


def test_open_rental_counts_to_now(svc, clock):
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 18, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 14, 17))
    assert svc.report("utilization", WINDOW)["I1"] == Decimal("0.3333")


def test_window_clipping_and_booked_only(svc, clock):
    b1 = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    svc.book("M1", "I2", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))   # never picked up
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(b1)
    clock.set(dt(2031, 2, 15, 3))
    svc.return_item(b1)
    rep = svc.report("utilization", (dt(2031, 2, 14, 21), dt(2031, 2, 15, 9)))
    assert rep == {"I1": Decimal("0.5000"), "I2": Decimal("0.0000")}


def test_invalid_window(svc):
    assert code_of(svc.report, "utilization", (dt(2031, 2, 15, 9), dt(2031, 2, 14, 9))) == "INVALID_ARGUMENT"
    assert code_of(svc.report, "utilization", (datetime(2031, 2, 14, 9), dt(2031, 2, 15, 9))) == "INVALID_ARGUMENT"
    assert code_of(svc.report, "utilization", None) == "INVALID_ARGUMENT"
