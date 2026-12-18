from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


@pytest.mark.parametrize("at,refund", [
    (T(2036, 3, 29, 9), "94.90"),
    (T(2036, 4, 1, 9), "23.72"),
    (T(2036, 4, 1, 10), "0.00"),
])
def test_refund_by_notice(at, refund):
    c = Clock(at)
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2036, 4, 2, 9), T(2036, 4, 4, 9))
    assert svc.booking(bid).price == Decimal("94.90")
    r = svc.cancel(bid)
    assert r == Decimal(refund) and r.as_tuple().exponent == -2
    e = svc.events()[-1]
    assert e.type == "CANCELLED"
    assert e.data == {"booking_id": bid, "refund": Decimal(refund), "reason": "member"}
    assert svc.booking(bid).status == "CANCELLED"


def test_cancel_twice_is_invalid_state():
    c = Clock(T(2036, 3, 1, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "I1", T(2036, 4, 2, 9), T(2036, 4, 4, 9))
    svc.cancel(bid)
    with pytest.raises(rental.DomainError) as ei:
        svc.cancel(bid)
    assert ei.value.code == "INVALID_STATE"
