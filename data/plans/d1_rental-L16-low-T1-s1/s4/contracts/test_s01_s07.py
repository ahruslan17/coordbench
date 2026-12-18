"""Boundary tests s01_s07: debt limit inside the booking check order."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental


def T(y, mo, d, h=9, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


@pytest.fixture
def indebted():
    """M1 owes 4.50 after a late return of I1 (booking B1)."""
    clock = Clock(T(2034, 9, 18))
    svc = rental.RentalService(clock)
    for i in ("I1", "I2", "I3"):
        svc.add_item(i, "tent", "1000.00")
    svc.add_member("M1", "One")
    svc.add_member("M2", "Two")
    bid = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    clock.set(T(2034, 9, 20, 9, 1))
    svc.return_item(bid)
    assert svc.member_status("M1").debt == Decimal("4.50")
    return svc, clock


def test_debt_blocks_book_and_quote_atomically(indebted):
    svc, _ = indebted
    n = len(svc.events())
    assert code_of(svc.book, "M1", "I3", T(2034, 9, 22), T(2034, 9, 23)) == "DEBT_LIMIT"
    assert code_of(svc.quote, "M1", "I3", T(2034, 9, 22), T(2034, 9, 23)) == "DEBT_LIMIT"
    assert len(svc.events()) == n
    assert svc.member_status("M1").active_bookings == 0
    svc.pay_debt("M1", Decimal("4.50"))
    assert svc.book("M1", "I3", T(2034, 9, 22), T(2034, 9, 23)) == "B2"


def test_check_order_around_debt(indebted):
    svc, _ = indebted
    assert svc.book("M2", "I2", T(2034, 9, 22), T(2034, 9, 23)) == "B2"
    assert code_of(svc.book, "M1", "I2", T(2034, 9, 22), T(2034, 9, 23)) == "DEBT_LIMIT"
    assert code_of(svc.book, "M1", "I3", T(2034, 9, 23), T(2034, 9, 22)) == "INVALID_PERIOD"
    assert code_of(svc.book, "M1", "I3", T(2034, 9, 22), T(2034, 9, 23), promo_code="NOPE") == "PROMO_INVALID"
    assert code_of(svc.book, "MX", "I3", T(2034, 9, 22), T(2034, 9, 23)) == "NOT_FOUND"


def test_pay_debt_errors_and_event(indebted):
    svc, _ = indebted
    n = len(svc.events())
    assert code_of(svc.pay_debt, "M1", Decimal("0")) == "INVALID_ARGUMENT"
    assert code_of(svc.pay_debt, "M1", Decimal("-1.00")) == "INVALID_ARGUMENT"
    assert code_of(svc.pay_debt, "M1", Decimal("4.51")) == "INVALID_ARGUMENT"
    assert code_of(svc.pay_debt, "MX", Decimal("1.00")) == "NOT_FOUND"
    assert len(svc.events()) == n
    rest = svc.pay_debt("M1", "1.50")
    assert rest == Decimal("3.00")
    assert rest.as_tuple().exponent == -2
    ev = svc.events()[-1]
    assert ev.type == "DEBT_PAID"
    assert ev.data == {"member_id": "M1", "amount": Decimal("1.50")}
