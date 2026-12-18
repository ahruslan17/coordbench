"""Boundary tests S08 -> S07 (grace -> marginal late fees)."""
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


@pytest.mark.parametrize("ret, fee", [
    (dt(2031, 3, 26, 10, 1), "11.50"),    # 1 late day
    (dt(2031, 3, 28, 10, 1), "34.50"),    # 3
    (dt(2031, 3, 29, 10, 1), "55.50"),    # 4
    (dt(2031, 4, 2, 10, 1), "150.50"),    # 8
])
def test_bronze_marginal_brackets(svc, clock, ret, fee):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 3, 25, 9), dt(2031, 3, 26, 9))
    clock.set(dt(2031, 3, 25, 9))
    svc.pick_up(bid)
    clock.set(ret)
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": Decimal(fee)}
    assert svc.events()[-1].data["charges"] == {"late_fee": Decimal(fee)}


def test_silver_one_minute_after_grace(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "SILVER")
    bid = svc.book("M1", "I1", dt(2031, 4, 4, 9), dt(2031, 4, 5, 9))
    clock.set(dt(2031, 4, 4, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 4, 5, 15, 1))
    assert svc.return_item(bid).charges == {"late_fee": Decimal("11.50")}


def test_gold_two_late_days(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 16, 9))
    clock.set(dt(2031, 2, 15, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 19, 9))
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": Decimal("23.00")}
