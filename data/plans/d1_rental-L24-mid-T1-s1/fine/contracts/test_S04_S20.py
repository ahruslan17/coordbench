from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental
from rental import pricing


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_invoice_lines_equal_price_lines():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "SILVER")
    bid = svc.book("M1", "I1", T(2036, 1, 14, 9), T(2036, 1, 22, 9))
    inv = svc.invoice(bid)
    expected = pricing.price_lines("camera", T(2036, 1, 14, 9), T(2036, 1, 22, 9), "SILVER")
    assert [(l.kind, l.amount) for l in inv.lines] == expected
    assert expected == [
        ("rental", Decimal("493.48")),
        ("weekend_surcharge", Decimal("30.84")),
        ("duration_discount", Decimal("-78.65")),
        ("tier_discount", Decimal("-22.28")),
    ]
    assert inv.total == Decimal("423.39") == svc.booking(bid).price
    n = len(svc.events())
    svc.invoice(bid)
    assert len(svc.events()) == n


def test_invoice_unknown():
    svc = rental.RentalService(Clock(T(2036, 1, 13, 9)))
    with pytest.raises(rental.DomainError) as ei:
        svc.invoice("B99")
    assert ei.value.code == "NOT_FOUND"
