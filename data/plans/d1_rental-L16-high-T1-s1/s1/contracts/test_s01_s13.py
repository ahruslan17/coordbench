"""Boundary tests s01_s13: ledger (S01) -> revenue report (S13)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import DomainError

UTC = timezone.utc
D = Decimal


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
    return Clock(dt(2031, 2, 4, 9, 0))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_revenue_by_category_with_zero_categories(svc):
    svc.add_item("A", "camera", "100000.00")
    svc.add_item("B", "lens", "100000.00")
    svc.add_item("C", "drone", "100000.00")
    svc.add_member("M1", "One")
    svc.add_member("M2", "Two")
    svc.book("M1", "A", dt(2031, 2, 5, 9), dt(2031, 2, 7, 9))
    svc.book("M2", "B", dt(2031, 2, 5, 9), dt(2031, 2, 6, 9))
    n = len(svc.events())
    rep = svc.report("revenue", (2031, 2))
    assert len(svc.events()) == n
    assert rep == {"camera": D("96.50"), "lens": D("54.00"), "drone": D("0.00")}
    assert svc.report("revenue", (2031, 5)) == {"camera": D("0.00"), "lens": D("0.00"), "drone": D("0.00")}


def test_refund_counts_in_refund_month(svc, clock):
    svc.add_item("A", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "A", dt(2031, 4, 25, 9), dt(2031, 4, 26, 9))
    clock.set(dt(2031, 3, 13, 9))
    assert svc.cancel(bid) == D("48.25")
    assert svc.report("revenue", (2031, 2))["camera"] == D("48.25")
    assert svc.report("revenue", (2031, 3))["camera"] == D("-48.25")


def test_deposit_is_not_revenue(svc, clock):
    svc.add_item("A", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "A", dt(2031, 2, 5, 9), dt(2031, 2, 6, 9))
    clock.set(dt(2031, 2, 5, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 6, 9))
    svc.return_item(bid)
    assert svc.report("revenue", (2031, 2)) == {"camera": D("48.25")}


def test_report_errors(svc):
    svc.add_item("A", "camera", "100000.00")
    n = len(svc.events())
    assert code_of(svc.report, "nope", (2031, 2)) == "INVALID_ARGUMENT"
    assert code_of(svc.report, "revenue", (2031, 13)) == "INVALID_ARGUMENT"
    assert len(svc.events()) == n
