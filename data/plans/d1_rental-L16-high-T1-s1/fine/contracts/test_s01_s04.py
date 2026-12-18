"""Boundary tests s01_s04: return pipeline (S01) -> late fees (S04)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import DomainError
from rental import fees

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
    return Clock(dt(2031, 2, 4, 9, 0))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


@pytest.mark.parametrize("days,fee", [(0, "0.00"), (1, "5.00"), (3, "15.00"), (4, "22.00"),
                                      (7, "43.00"), (8, "54.50"), (10, "77.50")])
def test_late_fee_brackets(days, fee):
    assert fees.late_fee(days) == Decimal(fee)


def test_late_days_half_open():
    end = dt(2031, 3, 17, 9)
    z = timedelta(0)
    assert fees.late_days(end, end, z) == 0
    assert fees.late_days(end, end - timedelta(hours=1), z) == 0
    assert fees.late_days(end, end + timedelta(minutes=1), z) == 1
    assert fees.late_days(end, end + timedelta(hours=24), z) == 1
    assert fees.late_days(end, end + timedelta(hours=24, minutes=1), z) == 2
    assert fees.late_days(end, end + timedelta(hours=3), timedelta(hours=2)) == 1


def _rent(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "BRONZE")
    bid = svc.book("M1", "I1", dt(2031, 3, 16, 9), dt(2031, 3, 17, 9))
    clock.set(dt(2031, 3, 16, 9))
    svc.pick_up(bid)
    return bid


@pytest.mark.parametrize("ret,fee", [((2031, 3, 19, 9, 1), "15.00"),
                                     ((2031, 3, 20, 9, 1), "22.00"),
                                     ((2031, 3, 24, 9, 1), "54.50")])
def test_return_late_fee(svc, clock, ret, fee):
    bid = _rent(svc, clock)
    clock.set(dt(*ret))
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": Decimal(fee)}
    ev = [e for e in svc.events() if e.type == "RETURNED"][0]
    assert ev.data["charges"] == {"late_fee": Decimal(fee)}


def test_on_time_return_has_no_charges(svc, clock):
    bid = _rent(svc, clock)
    clock.set(dt(2031, 3, 17, 9))
    assert svc.return_item(bid).charges == {}


def test_return_errors_record_nothing(svc, clock):
    bid = _rent(svc, clock)
    assert code_of(svc.return_item, "B999") == "NOT_FOUND"
    clock.set(dt(2031, 3, 17, 9))
    svc.return_item(bid)
    n = len(svc.events())
    assert code_of(svc.return_item, bid) == "INVALID_STATE"
    assert len(svc.events()) == n
    assert svc.booking(bid).status == "RETURNED"
