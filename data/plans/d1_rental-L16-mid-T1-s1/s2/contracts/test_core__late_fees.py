"""Boundary tests core__late_fees (s01-core-seasonal -> s03-late-fees)."""
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import rental  # noqa: E402


def U(y, mo, d, h=9, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def env():
    c = Clock(U(2031, 3, 20))
    return rental.RentalService(c), c


END = U(2031, 4, 30)


def _late_return(svc, clock, ret_at):
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", U(2031, 4, 29), END)
    clock.set(U(2031, 4, 29))
    svc.pick_up(bid)
    clock.set(ret_at)
    return bid, svc.return_item(bid)


@pytest.mark.parametrize("ret_at,fee", [
    (END + timedelta(minutes=1), "3.50"),
    (END + timedelta(hours=24), "3.50"),
    (END + timedelta(hours=24, minutes=1), "7.00"),
    (END + timedelta(days=2, minutes=1), "14.50"),
    (END + timedelta(days=5), "29.50"),
    (END + timedelta(days=5, minutes=1), "51.00"),
    (END + timedelta(days=10), "137.00"),
])
def test_marginal_late_fee_goes_to_debt(env, ret_at, fee):
    svc, clock = env
    _, st = _late_return(svc, clock, ret_at)
    assert st.charges == {"late_fee": Decimal(fee)}
    assert st.charges["late_fee"].as_tuple().exponent == -2
    assert st.debt_added == Decimal(fee)
    assert svc.member_status("M1").debt == Decimal(fee)
    assert st.deposit_refund == Decimal("305.00")


def test_on_time_return_has_no_charge(env):
    svc, clock = env
    _, st = _late_return(svc, clock, END)
    assert st.charges == {}
    assert st.debt_added == Decimal("0.00")


def test_returned_event_matches_settlement(env):
    svc, clock = env
    bid, st = _late_return(svc, clock, END + timedelta(days=3))
    ev = [e for e in svc.events() if e.type == "RETURNED"][-1]
    assert ev.data["charges"] == st.charges == {"late_fee": Decimal("14.50")}
    assert ev.data["debt_added"] == Decimal("14.50")


def test_failed_second_return_changes_nothing(env):
    svc, clock = env
    bid, _ = _late_return(svc, clock, END + timedelta(days=3))
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.return_item(bid)
    assert ei.value.code == "INVALID_STATE"
    assert len(svc.events()) == n
    assert svc.member_status("M1").debt == Decimal("14.50")
