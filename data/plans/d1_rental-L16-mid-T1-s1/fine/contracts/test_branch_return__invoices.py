"""Boundary tests branch_return__invoices (s11-branch-return -> s14-invoices)."""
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
    svc = rental.RentalService(c)
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", U(2031, 3, 21), U(2031, 3, 22))
    c.set(U(2031, 3, 21))
    svc.pick_up(bid)
    return svc, c, bid


def _lines(inv):
    return [(l.kind, l.amount) for l in inv.lines]


def test_invoice_before_and_after_return_with_both_charges(env):
    svc, clock, bid = env
    inv = svc.invoice(bid)
    assert _lines(inv) == [("rental", Decimal("25.25"))]
    assert inv.total == Decimal("25.25")
    clock.set(U(2031, 3, 22, 9, 1))
    svc.return_item(bid, branch_id="station")
    n = len(svc.events())
    inv = svc.invoice(bid)
    assert _lines(inv) == [("rental", Decimal("25.25")), ("late_fee", Decimal("3.50")),
                           ("branch_fee", Decimal("10.00"))]
    assert inv.total == Decimal("38.75") and inv.total.as_tuple().exponent == -2
    assert len(svc.events()) == n


def test_invoice_branch_fee_only(env):
    svc, clock, bid = env
    clock.set(U(2031, 3, 22))
    svc.return_item(bid, branch_id="university")
    inv = svc.invoice(bid)
    assert _lines(inv) == [("rental", Decimal("25.25")), ("branch_fee", Decimal("10.00"))]
    assert inv.total == Decimal("35.25")


def test_invoice_unknown(env):
    svc, clock, bid = env
    with pytest.raises(rental.DomainError) as ei:
        svc.invoice("B99")
    assert ei.value.code == "NOT_FOUND"
