"""Boundary tests s05_s10: return charges appear at the end of the invoice."""
from datetime import datetime, timedelta, timezone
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


def setup(value, tier):
    clock = Clock(T(2034, 9, 18))
    svc = rental.RentalService(clock)
    svc.add_item("I1", "tent", value)
    svc.add_member("M1", "One", tier)
    bid = svc.book("M1", "I1", T(2034, 9, 20), T(2034, 9, 21))
    clock.set(T(2034, 9, 20))
    svc.pick_up(bid)
    return svc, clock, bid


def test_late_fee_line_appended_after_return():
    svc, clock, bid = setup("100000.00", "GOLD")
    clock.set(T(2034, 9, 23))
    assert [l.kind for l in svc.invoice(bid).lines] == ["rental", "tier_discount"]
    st = svc.return_item(bid)
    inv = svc.invoice(bid)
    assert inv.lines[-1].kind == "late_fee"
    assert inv.lines[-1].amount == st.charges["late_fee"] == Decimal("9.00")
    assert inv.total == Decimal("54.45")


def test_capped_fee_in_invoice():
    svc, clock, bid = setup("50.00", "BRONZE")
    clock.set(T(2034, 9, 21) + timedelta(days=6))
    svc.return_item(bid)
    inv = svc.invoice(bid)
    assert [(l.kind, l.amount) for l in inv.lines] == [("rental", Decimal("49.40")), ("late_fee", Decimal("50.00"))]
    assert inv.total == Decimal("99.40")
    assert inv.total.as_tuple().exponent == -2
