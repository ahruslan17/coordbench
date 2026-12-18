"""Boundary tests S01 -> S21 (invoice lines from stored price lines and charges)."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental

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
    return Clock(dt(2031, 2, 13, 9))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_price_lines_in_order(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "SILVER")
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 22, 9))
    n = len(svc.events())
    inv = svc.invoice(bid)
    assert [(l.kind, l.amount) for l in inv.lines] == [
        ("rental", Decimal("275.60")), ("weekend_surcharge", Decimal("6.89")),
        ("duration_discount", Decimal("-42.37")), ("tier_discount", Decimal("-12.01"))]
    assert inv.total == Decimal("228.11") == svc.booking(bid).price
    assert len(svc.events()) == n


def test_zero_lines_omitted(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 2, 18, 9), dt(2031, 2, 19, 9))
    inv = svc.invoice(bid)
    assert [(l.kind, l.amount) for l in inv.lines] == [("rental", Decimal("34.45"))]
    assert inv.total == Decimal("34.45")


def test_charges_appended_after_return(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 16, 9))
    assert [l.kind for l in svc.invoice(bid).lines] == ["rental", "weekend_surcharge", "tier_discount"]
    clock.set(dt(2031, 2, 15, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 19, 9))
    st = svc.return_item(bid)
    inv = svc.invoice(bid)
    assert [(l.kind, l.amount) for l in inv.lines][-len(st.charges):] == list(st.charges.items())
    assert inv.lines[-1].kind == "late_fee" and inv.lines[-1].amount == Decimal("23.00")
    assert inv.total == Decimal("57.86")


def test_unknown_and_cancelled(svc):
    assert code_of(svc.invoice, "B99") == "NOT_FOUND"
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", dt(2031, 2, 23, 9), dt(2031, 2, 25, 9))
    svc.cancel(bid)
    assert svc.invoice(bid).total == Decimal("72.34")
