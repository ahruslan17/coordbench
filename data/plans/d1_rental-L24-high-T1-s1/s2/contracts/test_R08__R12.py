"""Boundary tests R08 -> R12 (damage debt blocks booking until paid)."""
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
    s.add_item("I1", "camera", "8100.00")
    s.add_item("X", "camera", "100000.00")
    s.add_member("M1", "Member One", "GOLD")
    s.add_member("M2", "Member Two", "GOLD")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def is_money(x):
    return isinstance(x, Decimal) and x.as_tuple().exponent == -2


def damage(svc, clock):
    bid = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    assert svc.member_status("M1").debt == Decimal("0.00")   # the price is not debt
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(bid)
    clock.set(T(2036, 2, 19, 9, 0))
    st = svc.return_item(bid, damaged=True)
    assert st.debt_added == Decimal("1215.00")


P = (T(2036, 2, 20, 9, 0), T(2036, 2, 21, 9, 0))


def test_debt_blocks_until_paid_to_zero(svc, clock):
    damage(svc, clock)
    assert err(svc.book, "M1", "X", *P) == "DEBT_LIMIT"
    assert err(svc.quote, "M1", "X", *P) == "DEBT_LIMIT"
    rest = svc.pay_debt("M1", Decimal("1214.99"))
    assert rest == Decimal("0.01") and is_money(rest)
    assert err(svc.book, "M1", "X", *P) == "DEBT_LIMIT"
    assert svc.pay_debt("M1", "0.01") == Decimal("0.00")
    svc.book("M1", "X", *P)
    paid = [e for e in svc.events() if e.type == "DEBT_PAID"]
    assert [e.data["amount"] for e in paid] == [Decimal("1214.99"), Decimal("0.01")]
    assert paid[0].data["member_id"] == "M1"


def test_debt_checked_before_availability(svc, clock):
    damage(svc, clock)
    svc.book("M2", "X", *P)
    assert err(svc.book, "M1", "X", *P) == "DEBT_LIMIT"


def test_pay_debt_errors(svc, clock):
    damage(svc, clock)
    assert err(svc.pay_debt, "M1", "1215.01") == "INVALID_ARGUMENT"
    assert err(svc.pay_debt, "M1", "0") == "INVALID_ARGUMENT"
    assert err(svc.pay_debt, "M1", "-1.00") == "INVALID_ARGUMENT"
    assert err(svc.pay_debt, "M1", 1.0) == "INVALID_ARGUMENT"
    assert err(svc.pay_debt, "NOPE", "1.00") == "NOT_FOUND"
    assert svc.member_status("M1").debt == Decimal("1215.00")
