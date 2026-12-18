"""Boundary tests R13 -> R19 (credit notes for reschedule and cancellation refunds)."""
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
    s.add_member("G", "Gold", "GOLD")
    s.add_member("B", "Bronze", "BRONZE")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def notes(svc, bid):
    return [(n.booking_id, n.amount, n.reason) for n in svc.credit_notes(bid)]


def test_negative_reschedule_then_cancel(svc):
    bid = svc.book("G", "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 23, 9, 0))
    assert svc.credit_notes(bid) == []
    svc.reschedule(bid, T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0))
    assert notes(svc, bid) == [(bid, Decimal("-45.94"), "reschedule")]
    assert svc.invoice(bid).total == Decimal("15.31")
    assert svc.cancel(bid) == Decimal("15.31")
    assert notes(svc, bid) == [(bid, Decimal("-45.94"), "reschedule"),
                               (bid, Decimal("-15.31"), "cancellation")]
    assert all(n.amount.as_tuple().exponent == -2 for n in svc.credit_notes(bid))


def test_positive_reschedule_issues_no_note(svc):
    bid = svc.book("G", "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0))
    svc.reschedule(bid, T(2036, 2, 22, 9, 0), T(2036, 2, 26, 9, 0))
    assert svc.credit_notes(bid) == []


def test_zero_refund_issues_no_note(svc, clock):
    clock.set(T(2036, 2, 27, 9, 0))
    bid = svc.book("B", "I1", T(2036, 2, 28, 9, 0), T(2036, 2, 29, 9, 0), promo_code="YGMEC60")
    assert svc.booking(bid).price == Decimal("0.00")
    assert svc.cancel(bid) == Decimal("0.00")
    assert svc.credit_notes(bid) == []


def test_unknown_booking(svc):
    assert err(svc.credit_notes, "B42") == "NOT_FOUND"
