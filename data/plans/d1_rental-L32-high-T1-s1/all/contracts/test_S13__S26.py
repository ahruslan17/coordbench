"""Boundary tests S13 -> S26 (top members by payments)."""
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


WINDOW = (dt(2031, 2, 13, 9), dt(2031, 2, 14, 9))


def test_ranking_top_three(svc):
    days = [1, 2, 3, 1, 2]
    for i, d in enumerate(days):
        svc.add_item(f"I{i}", "camera", "100000.00")
        svc.add_member(f"M{i}", f"Member {i}", "GOLD")
        svc.book(f"M{i}", f"I{i}", dt(2031, 2, 15, 9), dt(2031, 2, 15 + d, 9))
    assert svc.report("top_members", WINDOW) == [
        ("M2", Decimal("101.42")), ("M1", Decimal("69.73")), ("M4", Decimal("69.73"))]


def test_zero_payments_not_listed_and_half_open(svc):
    svc.add_item("I0", "camera", "100000.00")
    svc.add_member("M0", "Zero", "GOLD")
    svc.add_member("M1", "One", "GOLD")
    svc.book("M1", "I0", dt(2031, 2, 15, 9), dt(2031, 2, 16, 9))
    assert svc.report("top_members", WINDOW) == [("M1", Decimal("34.86"))]
    # a payment exactly at `to` is outside [from_, to)
    assert svc.report("top_members", (dt(2031, 2, 12, 9), dt(2031, 2, 13, 9))) == []


def test_refunds_reduce_payments(svc):
    svc.add_item("I0", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I0", dt(2031, 2, 15, 9), dt(2031, 2, 16, 9))
    assert svc.cancel(bid) == Decimal("17.43")   # 48 h notice -> 50 %
    assert svc.report("top_members", WINDOW) == [("M1", Decimal("17.43"))]


def test_invalid_argument(svc):
    assert code_of(svc.report, "top_members", (dt(2031, 2, 14, 9), dt(2031, 2, 13, 9))) == "INVALID_ARGUMENT"
    assert code_of(svc.report, "top_members", "2031-02") == "INVALID_ARGUMENT"
