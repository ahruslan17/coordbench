"""Boundary tests s01_s10: invoice built from the stored price lines."""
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


@pytest.fixture
def clock():
    return Clock(T(2034, 9, 18))


@pytest.fixture
def svc(clock):
    s = rental.RentalService(clock)
    s.add_item("I1", "tent", "1000.00")
    s.add_item("I2", "tent", "1000.00")
    s.add_member("S", "Silver", "SILVER")
    s.add_member("B", "Bronze")
    return s


def pairs(inv):
    return [(l.kind, l.amount) for l in inv.lines]


def test_lines_match_price_and_are_read_only(svc):
    bid = svc.book("S", "I1", T(2034, 9, 19), T(2034, 9, 27))
    n = len(svc.events())
    inv = svc.invoice(bid)
    assert len(svc.events()) == n
    assert pairs(inv) == [("rental", Decimal("395.20")), ("weekend_surcharge", Decimal("24.70")), ("tier_discount", Decimal("-12.60"))]
    assert inv.total == Decimal("407.30") == svc.booking(bid).price
    for l in inv.lines:
        assert l.amount.as_tuple().exponent == -2
    assert inv.total.as_tuple().exponent == -2


def test_promo_line_and_cancelled_booking(svc):
    bid = svc.book("B", "I2", T(2034, 9, 19), T(2034, 9, 21), promo_code="PXSCC76")
    assert pairs(svc.invoice(bid)) == [("rental", Decimal("98.80")), ("promo_discount", Decimal("-24.70"))]
    svc.cancel(bid)
    inv = svc.invoice(bid)
    assert inv.total == Decimal("74.10")


def test_on_time_return_adds_no_line(svc, clock):
    bid = svc.book("B", "I1", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    svc.pick_up(bid)
    clock.set(T(2034, 9, 20))
    svc.return_item(bid)
    inv = svc.invoice(bid)
    assert pairs(inv) == [("rental", Decimal("49.40"))]
    assert inv.total == Decimal("49.40")


def test_unknown_booking(svc):
    with pytest.raises(rental.DomainError) as ei:
        svc.invoice("B99")
    assert ei.value.code == "NOT_FOUND"
