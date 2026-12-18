"""Boundary tests s13_s14: report dispatcher (S13) -> top_members kind (S14)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import DomainError

UTC = timezone.utc
D = Decimal
T0 = datetime(2031, 2, 4, 9, 0, tzinfo=UTC)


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
    return Clock(T0)


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_both_kinds_read_only(svc):
    svc.add_item("I0", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.book("M1", "I0", dt(2031, 2, 6, 9), dt(2031, 2, 7, 9))
    n = len(svc.events())
    assert svc.report("top_members", (T0, T0 + timedelta(days=1))) == [("M1", D("44.39"))]
    assert svc.report("revenue", (2031, 2)) == {"camera": D("44.39")}
    assert len(svc.events()) == n


def test_dispatcher_errors(svc):
    n = len(svc.events())
    assert code_of(svc.report, "top", (T0, T0 + timedelta(days=1))) == "INVALID_ARGUMENT"
    assert code_of(svc.report, "top_members", (datetime(2031, 2, 4, 9), datetime(2031, 2, 5, 9))) == "INVALID_ARGUMENT"
    assert len(svc.events()) == n


def test_empty_interval(svc):
    svc.add_item("I0", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.book("M1", "I0", dt(2031, 2, 6, 9), dt(2031, 2, 7, 9))
    assert svc.report("top_members", (T0, T0)) == []
