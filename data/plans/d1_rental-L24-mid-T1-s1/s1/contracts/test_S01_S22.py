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


def test_utilization_closed_and_ongoing():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_item("I2", "camera", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    b1 = svc.book("M1", "I1", T(2036, 1, 14, 9), T(2036, 1, 15, 9))
    b2 = svc.book("M1", "I2", T(2036, 1, 14, 9), T(2036, 1, 18, 9))
    c.t = T(2036, 1, 14, 9)
    svc.pick_up(b1)
    svc.pick_up(b2)
    c.t = T(2036, 1, 14, 17)
    assert svc.report("utilization", (T(2036, 1, 14, 9), T(2036, 1, 15, 9))) == {"I1": Decimal("0.3333"), "I2": Decimal("0.3333")}
    c.t = T(2036, 1, 14, 21)
    svc.return_item(b1)
    n = len(svc.events())
    rep = svc.report("utilization", (T(2036, 1, 14, 9), T(2036, 1, 15, 9)))
    assert rep["I1"] == Decimal("0.5000")
    assert rep["I1"].as_tuple().exponent == -4
    assert len(svc.events()) == n


def test_unknown_report_kind():
    svc = rental.RentalService(Clock(T(2036, 1, 13, 9)))
    with pytest.raises(rental.DomainError) as ei:
        svc.report("nope", None)
    assert ei.value.code == "INVALID_ARGUMENT"
