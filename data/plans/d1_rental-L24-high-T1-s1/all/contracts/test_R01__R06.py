"""Boundary tests R01 -> R06 (late fee charges flow into settlement, debt and events)."""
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
    s.add_member("M1", "Member One", "BRONZE")
    return s


def is_money(x):
    return isinstance(x, Decimal) and x.as_tuple().exponent == -2


def rent_and_return(svc, clock, returned_at):
    bid = svc.book("M1", "I1", T(2036, 3, 28, 9, 0), T(2036, 3, 29, 9, 0))
    clock.set(T(2036, 3, 28, 9, 0))
    svc.pick_up(bid)
    clock.set(returned_at)
    return bid, svc.return_item(bid)


@pytest.mark.parametrize("returned_at,fee", [
    (T(2036, 3, 29, 9, 1), "9.00"),
    (T(2036, 3, 30, 9, 1), "18.00"),
    (T(2036, 3, 31, 9, 1), "31.50"),
    (T(2036, 4, 5, 9, 0), "85.50"),
    (T(2036, 4, 5, 9, 1), "107.00"),
])
def test_marginal_late_fee(svc, clock, returned_at, fee):
    bid, st = rent_and_return(svc, clock, returned_at)
    assert st.charges == {"late_fee": Decimal(fee)}
    assert is_money(st.charges["late_fee"])
    assert st.debt_added == Decimal(fee)
    assert svc.member_status("M1").debt == Decimal(fee)
    ev = [e for e in svc.events() if e.type == "RETURNED"][-1]
    assert ev.data["charges"] == {"late_fee": Decimal(fee)}
    assert ev.data["debt_added"] == Decimal(fee)


@pytest.mark.parametrize("returned_at", [T(2036, 3, 29, 9, 0), T(2036, 3, 28, 20, 0)])
def test_on_time_or_early_return_has_no_late_fee(svc, clock, returned_at):
    _, st = rent_and_return(svc, clock, returned_at)
    assert "late_fee" not in st.charges
    assert st.debt_added == Decimal("0.00")
