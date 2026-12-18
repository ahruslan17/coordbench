"""Boundary tests s01_s03: core booking/pricing -> promo codes."""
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
    for i in ("I1", "I2", "I3"):
        s.add_item(i, "tent", "1000.00")
    s.add_member("M1", "One")
    s.add_member("M2", "Two")
    return s


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_quote_does_not_consume_use(svc):
    for _ in range(3):
        assert svc.quote("M1", "I1", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20") == Decimal("13.90")
    svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20")
    svc.book("M1", "I2", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20")
    assert code_of(svc.book, "M1", "I3", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20") == "PROMO_INVALID"


def test_cancel_does_not_give_use_back(svc):
    b1 = svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20")
    svc.cancel(b1)
    b2 = svc.book("M1", "I2", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20")
    svc.cancel(b2)
    assert code_of(svc.quote, "M1", "I3", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20") == "PROMO_INVALID"


def test_failed_book_consumes_nothing(svc):
    assert svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20") == "B1"
    n = len(svc.events())
    assert code_of(svc.book, "M2", "I1", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20") == "ITEM_UNAVAILABLE"
    assert len(svc.events()) == n
    assert svc.book("M2", "I2", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20") == "B2"
    assert code_of(svc.book, "M2", "I3", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20") == "PROMO_INVALID"


def test_check_order_around_promo(svc):
    assert code_of(svc.book, "MX", "I1", T(2034, 9, 19), T(2034, 9, 20), promo_code="NOPE") == "NOT_FOUND"
    assert code_of(svc.book, "M1", "I1", T(2034, 9, 20), T(2034, 9, 19), promo_code="NOPE") == "INVALID_PERIOD"
    svc.book("M1", "I1", T(2034, 9, 19), T(2034, 9, 20))
    assert code_of(svc.book, "M2", "I1", T(2034, 9, 19), T(2034, 9, 20), promo_code="NOPE") == "PROMO_INVALID"
    assert code_of(svc.quote, "M2", "I2", T(2034, 9, 19), T(2034, 9, 20), promo_code="NOPE") == "PROMO_INVALID"


def test_validity_is_checked_at_now(svc, clock):
    assert code_of(svc.quote, "M1", "I1", T(2034, 9, 28), T(2034, 9, 29), promo_code="URYHT16") == "PROMO_INVALID"
    clock.set(T(2034, 9, 28))
    assert svc.quote("M1", "I1", T(2034, 9, 28), T(2034, 9, 29), promo_code="URYHT16") == Decimal("22.40")


def test_fixed_never_exceeds_gross(svc):
    svc.add_item("S1", "sleeping_bag", "1000.00")
    bid = svc.book("M1", "S1", T(2034, 9, 19), T(2034, 9, 20), promo_code="GDMEK20")
    p = svc.booking(bid).price
    assert p == Decimal("0.00")
    assert p.as_tuple().exponent == -2
    assert svc.events()[-1].data["price"] == Decimal("0.00")
