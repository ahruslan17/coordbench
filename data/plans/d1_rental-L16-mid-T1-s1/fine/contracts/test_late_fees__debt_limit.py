"""Boundary tests late_fees__debt_limit (s03-late-fees -> s07-debt-limit)."""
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


def _debt_after_late_return(svc, clock, ret_at):
    svc.add_item("I1", "tent", "500.00")
    svc.add_item("X", "tent", "500.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", U(2031, 3, 21), U(2031, 3, 22))
    clock.set(U(2031, 3, 21))
    svc.pick_up(bid)
    clock.set(ret_at)
    return svc.return_item(bid)


def test_debt_above_limit_blocks_book_and_quote(env):
    svc, clock = env
    st = _debt_after_late_return(svc, clock, U(2031, 3, 28))  # 6 late days
    assert st.debt_added == Decimal("51.00")
    n = len(svc.events())
    for call in (svc.book, svc.quote):
        with pytest.raises(rental.DomainError) as ei:
            call("M1", "X", U(2031, 3, 29), U(2031, 3, 30))
        assert ei.value.code == "DEBT_LIMIT"
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", "X", U(2031, 3, 30), U(2031, 3, 29))
    assert ei.value.code == "INVALID_PERIOD"
    assert len(svc.events()) == n
    assert svc.member_status("M1").debt == Decimal("51.00")


def test_paying_down_to_exactly_limit_unblocks(env):
    svc, clock = env
    _debt_after_late_return(svc, clock, U(2031, 3, 28))
    assert svc.pay_debt("M1", "0.99") == Decimal("50.01")
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", "X", U(2031, 3, 29), U(2031, 3, 30))
    assert ei.value.code == "DEBT_LIMIT"
    assert svc.pay_debt("M1", Decimal("0.01")) == Decimal("50.00")
    ev = svc.events()[-1]
    assert ev.type == "DEBT_PAID" and ev.data == {"member_id": "M1", "amount": Decimal("0.01")}
    svc.book("M1", "X", U(2031, 3, 29), U(2031, 3, 30))


def test_small_late_fee_does_not_block(env):
    svc, clock = env
    st = _debt_after_late_return(svc, clock, U(2031, 3, 22, 10))
    assert st.debt_added == Decimal("3.50")
    svc.book("M1", "X", U(2031, 3, 29), U(2031, 3, 30))


def test_overpaying_is_rejected_atomically(env):
    svc, clock = env
    _debt_after_late_return(svc, clock, U(2031, 3, 28))
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.pay_debt("M1", "51.01")
    assert ei.value.code == "INVALID_ARGUMENT"
    with pytest.raises(rental.DomainError) as ei:
        svc.pay_debt("M1", "0")
    assert ei.value.code == "INVALID_ARGUMENT"
    assert len(svc.events()) == n
    assert svc.member_status("M1").debt == Decimal("51.00")
