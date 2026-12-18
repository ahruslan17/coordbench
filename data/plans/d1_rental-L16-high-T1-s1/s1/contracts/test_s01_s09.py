"""Boundary tests s01_s09: ledger + _tier hook (S01) -> tier recalculation (S09)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import tiers
from rental.ledger import LedgerEntry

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


def test_tier_functions():
    assert tiers.earned_tier(D("399.99")) == "BRONZE"
    assert tiers.earned_tier(D("400.00")) == "SILVER"
    assert tiers.earned_tier(D("849.99")) == "SILVER"
    assert tiers.earned_tier(D("850.00")) == "GOLD"
    assert tiers.effective_tier("SILVER", D("0")) == "SILVER"
    assert tiers.effective_tier("BRONZE", D("850.00")) == "GOLD"
    assert tiers.effective_tier("GOLD", D("400.00")) == "GOLD"


def test_payment_total_kinds_and_windows():
    t = dt(2031, 2, 4, 9)
    led = [
        LedgerEntry(t, "M1", "B1", "camera", "price", D("100.00")),
        LedgerEntry(t + timedelta(hours=1), "M1", "B1", "camera", "refund", D("-40.00")),
        LedgerEntry(t, "M1", None, None, "debt_payment", D("5.00")),
        LedgerEntry(t, "M1", "B1", "camera", "charge", D("7.00")),
        LedgerEntry(t, "M2", "B2", "camera", "price", D("1.00")),
    ]
    assert tiers.payment_total(led, "M1", t - timedelta(days=1), t, "(]") == D("105.00")
    assert tiers.payment_total(led, "M1", t, t + timedelta(days=1), "(]") == D("-40.00")
    assert tiers.payment_total(led, "M1", t, t + timedelta(hours=1), "[)") == D("105.00")
    assert tiers.payment_total(led, "M1", t, t + timedelta(hours=2), "[)") == D("65.00")


def test_price_payment_upgrades_until_window_expires(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "BRONZE")
    bid = svc.book("M1", "I1", dt(2031, 2, 5, 9), dt(2031, 3, 1, 9))
    assert svc.booking(bid).price == D("868.50")
    assert svc.member_status("M1").tier == "GOLD"
    clock.set(dt(2031, 4, 5, 8, 59))
    assert svc.member_status("M1").tier == "GOLD"
    clock.set(dt(2031, 4, 5, 9, 0))
    assert svc.member_status("M1").tier == "BRONZE"


def test_refund_lowers_tier(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "BRONZE")
    bid = svc.book("M1", "I1", dt(2031, 2, 5, 9), dt(2031, 3, 1, 9))
    assert svc.member_status("M1").tier == "GOLD"
    svc.cancel(bid)
    assert svc.member_status("M1").tier == "BRONZE"


def test_base_tier_is_floor(svc):
    svc.add_member("M1", "One", "SILVER")
    assert svc.member_status("M1").tier == "SILVER"
