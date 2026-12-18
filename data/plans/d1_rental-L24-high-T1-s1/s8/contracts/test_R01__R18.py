"""Boundary tests R01 -> R18 (invoices built from price lines and return charges)."""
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
    s.add_item("I1", "camera", "1000.00")
    s.add_item("I2", "camera", "100000.00")
    s.add_member("B", "Bronze", "BRONZE")
    s.add_member("S", "Silver", "SILVER")
    s.add_member("G", "Gold", "GOLD")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def pairs(inv):
    return [(l.kind, l.amount) for l in inv.lines]


def is_money(x):
    return isinstance(x, Decimal) and x.as_tuple().exponent == -2


def test_price_lines_in_order(svc):
    bid = svc.book("S", "I2", T(2036, 2, 18, 9, 0), T(2036, 2, 26, 9, 0))
    inv = svc.invoice(bid)
    assert pairs(inv) == [("rental", Decimal("139.20")), ("weekend_surcharge", Decimal("6.96")),
                          ("tier_discount", Decimal("-4.38"))]
    assert inv.total == Decimal("141.78") and is_money(inv.total)
    assert all(is_money(l.amount) for l in inv.lines)


def test_promo_line_before_tier_line(svc):
    bid = svc.book("G", "I2", T(2036, 2, 18, 9, 0), T(2036, 2, 20, 9, 0), promo_code="SYFKV83")
    inv = svc.invoice(bid)
    assert pairs(inv) == [("rental", Decimal("34.80")), ("promo_discount", Decimal("-10.44")),
                          ("tier_discount", Decimal("-2.92"))]
    assert inv.total == Decimal("21.44") == svc.booking(bid).price


def test_charges_appended_after_return_in_fixed_order(svc, clock):
    bid = svc.book("B", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(bid)
    assert pairs(svc.invoice(bid)) == [("rental", Decimal("17.40"))]
    clock.set(T(2036, 2, 19, 9, 1))
    svc.return_item(bid, damaged=True, branch_id="central")
    inv = svc.invoice(bid)
    assert pairs(inv) == [("rental", Decimal("17.40")), ("late_fee", Decimal("9.00")),
                          ("damage_fee", Decimal("150.00")), ("branch_fee", Decimal("30.00"))]
    assert inv.total == Decimal("206.40")


def test_cancelled_booking_keeps_price_lines(svc):
    bid = svc.book("B", "I2", T(2036, 2, 19, 9, 0), T(2036, 2, 21, 9, 0))
    svc.cancel(bid)
    assert svc.invoice(bid).total == Decimal("34.80")


def test_unknown_invoice(svc):
    assert err(svc.invoice, "B99") == "NOT_FOUND"
