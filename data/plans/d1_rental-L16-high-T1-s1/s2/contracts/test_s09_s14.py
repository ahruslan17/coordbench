"""Boundary tests s09_s14: payment totals (S09) -> top members report (S14)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental.ledger import LedgerEntry
from rental.reports import top_members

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


def test_top_members_function_kinds_and_limit():
    led = [LedgerEntry(T0, f"M{i}", f"B{i}", "camera", "price", D(str(10 * (i + 1)))) for i in range(7)]
    led.append(LedgerEntry(T0, "M0", None, None, "debt_payment", D("100.00")))   # M0 -> 110
    led.append(LedgerEntry(T0, "M6", "B6", "camera", "refund", D("-70.00")))     # M6 -> 0
    led.append(LedgerEntry(T0, "M5", "B5", "camera", "charge", D("500.00")))     # not a payment
    assert top_members(led, T0, T0 + timedelta(days=1)) == [
        ("M0", D("110.00")), ("M5", D("60.00")), ("M4", D("50.00")), ("M3", D("40.00")), ("M2", D("30.00")),
    ]


def test_spec_ranking(svc):
    for i in range(7):
        svc.add_item(f"I{i}", "camera", "100000.00")
        svc.add_member(f"M{i}", f"Member {i}", "GOLD")
    days = [1, 2, 3, 1, 2, 3, 1]
    for i, n in enumerate(days):
        svc.book(f"M{i}", f"I{i}", dt(2031, 2, 6, 9), dt(2031, 2, 6 + n, 9))
    assert svc.report("top_members", (T0, T0 + timedelta(days=1))) == [
        ("M2", D("123.18")), ("M5", D("123.18")), ("M1", D("88.78")), ("M4", D("88.78")), ("M0", D("44.39")),
    ]


def test_net_zero_member_not_listed(svc):
    svc.add_item("I0", "camera", "100000.00")
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    bid = svc.book("M1", "I0", dt(2031, 2, 6, 9), dt(2031, 2, 8, 9))
    svc.cancel(bid)
    svc.book("M2", "I1", dt(2031, 2, 6, 9), dt(2031, 2, 7, 9))
    assert svc.report("top_members", (T0, T0 + timedelta(days=1))) == [("M2", D("44.39"))]


def test_interval_half_open(svc, clock):
    svc.add_item("I0", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    clock.set(T0 + timedelta(hours=1))
    svc.book("M1", "I0", dt(2031, 2, 6, 9), dt(2031, 2, 7, 9))
    assert svc.report("top_members", (T0, T0 + timedelta(hours=1))) == []
    assert svc.report("top_members", (T0 + timedelta(hours=1), T0 + timedelta(hours=2))) == [("M1", D("44.39"))]
