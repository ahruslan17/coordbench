"""Boundary tests R20 -> R21 (utilization report through the report dispatcher)."""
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
    s.add_item("I2", "camera", "100000.00")
    s.add_member("M1", "Member One", "GOLD")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


DAY = (T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))


def returned_half_day(svc, clock):
    bid = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(bid)
    clock.set(T(2036, 2, 18, 21, 0))
    svc.return_item(bid)


def test_returned_item_fraction(svc, clock):
    returned_half_day(svc, clock)
    rep = svc.report("utilization", DAY)
    assert rep == {"I1": Decimal("0.5000"), "I2": Decimal("0.0000")}
    assert rep["I2"].as_tuple().exponent == -4


def test_partial_window_overlap(svc, clock):
    returned_half_day(svc, clock)
    rep = svc.report("utilization", (T(2036, 2, 18, 15, 0), T(2036, 2, 19, 15, 0)))
    assert rep["I1"] == Decimal("0.2500")


@pytest.mark.parametrize("now,expected", [(T(2036, 2, 18, 17, 0), "0.3333"), (T(2036, 2, 19, 1, 0), "0.6667")])
def test_ongoing_rental_counts_to_now(svc, clock, now, expected):
    bid = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 22, 9, 0))
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(bid)
    clock.set(now)
    assert svc.report("utilization", DAY)["I1"] == Decimal(expected)


def test_invalid_windows(svc):
    assert err(svc.report, "utilization", (DAY[1], DAY[0])) == "INVALID_ARGUMENT"
    assert err(svc.report, "utilization", (DAY[0], DAY[0])) == "INVALID_ARGUMENT"
    assert err(svc.report, "utilization", (datetime(2036, 2, 18, 9, 0), DAY[1])) == "INVALID_ARGUMENT"
    assert err(svc.report, "utilization", None) == "INVALID_ARGUMENT"
