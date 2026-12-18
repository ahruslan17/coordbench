"""Boundary tests S01 -> S24 (revenue report from the ledger)."""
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


def test_revenue_by_category(svc):
    svc.add_item("A", "camera", "100000.00")
    svc.add_item("B", "lens", "100000.00")
    svc.add_item("C", "drone", "100000.00")
    svc.add_member("M1", "One")
    svc.add_member("M2", "Two")
    svc.book("M1", "A", dt(2031, 2, 14, 9), dt(2031, 2, 16, 9))
    svc.book("M2", "B", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    n = len(svc.events())
    rep = svc.report("revenue", (2031, 2))
    assert rep == {"camera": Decimal("72.34"), "lens": Decimal("56.25"), "drone": Decimal("0.00")}
    assert all(v.as_tuple().exponent == -2 for v in rep.values())
    assert svc.report("revenue", (2031, 3)) == {"camera": Decimal("0.00"), "lens": Decimal("0.00"), "drone": Decimal("0.00")}
    assert len(svc.events()) == n


def test_refund_in_refund_month(svc, clock):
    svc.add_item("A", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "A", dt(2031, 5, 4, 9), dt(2031, 5, 5, 9))
    clock.set(dt(2031, 3, 13, 9))
    assert svc.cancel(bid) == Decimal("37.89")
    assert svc.report("revenue", (2031, 2)) == {"camera": Decimal("37.89")}
    assert svc.report("revenue", (2031, 3)) == {"camera": Decimal("-37.89")}


def test_fees_at_return_time_deposit_excluded(svc, clock):
    svc.add_item("A", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "A", dt(2031, 5, 14, 9), dt(2031, 5, 15, 9))
    clock.set(dt(2031, 5, 14, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 5, 15, 10, 1))
    st = svc.return_item(bid)
    assert svc.report("revenue", (2031, 2)) == {"camera": Decimal("34.45")}
    assert svc.report("revenue", (2031, 5)) == {"camera": sum(st.charges.values(), Decimal("0.00"))}
    assert svc.report("revenue", (2031, 5))["camera"] == Decimal("11.50")


def test_invalid_arguments(svc):
    svc.add_item("A", "camera", "100000.00")
    assert code_of(svc.report, "revenue", (2031, 13)) == "INVALID_ARGUMENT"
    assert code_of(svc.report, "revenue", ("2031", 2)) == "INVALID_ARGUMENT"
    assert code_of(svc.report, "revenue", None) == "INVALID_ARGUMENT"
    assert code_of(svc.report, "profit", (2031, 2)) == "INVALID_ARGUMENT"
