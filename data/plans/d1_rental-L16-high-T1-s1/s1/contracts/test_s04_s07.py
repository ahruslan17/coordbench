"""Boundary tests s04_s07: late fee (S04) -> fee cap (S07)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import fees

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


def test_cap_fines_late_only():
    assert fees.cap_fines(D("1009.00"), D("0.00"), D("1000.00")) == (D("1000.00"), D("0.00"))
    assert fees.cap_fines(D("15.00"), D("0.00"), D("1000.00")) == (D("15.00"), D("0.00"))
    assert fees.cap_fines(D("1000.00"), D("0.00"), D("1000.00")) == (D("1000.00"), D("0.00"))


def test_uncapped_late_fee_exceeds_value():
    assert fees.late_fee(91) == D("1009.00")


def test_late_fee_capped_at_item_value(svc, clock):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "BRONZE")
    bid = svc.book("M1", "I1", dt(2031, 4, 15, 9), dt(2031, 4, 16, 9))
    clock.set(dt(2031, 4, 15, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 7, 15, 9, 1))
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": D("1000.00")}
    ev = [e for e in svc.events() if e.type == "RETURNED"][0]
    assert ev.data["charges"] == {"late_fee": D("1000.00")}
