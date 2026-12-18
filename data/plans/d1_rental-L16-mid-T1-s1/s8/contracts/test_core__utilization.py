"""Boundary tests core__utilization (s01-core-seasonal -> s15-utilization)."""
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
    for i in ("I1", "I2", "I3"):
        svc.add_item(i, "tent", "500.00")
    svc.add_member("M1", "One", "GOLD")
    b1 = svc.book("M1", "I1", U(2031, 3, 21), U(2031, 3, 22))
    b2 = svc.book("M1", "I2", U(2031, 3, 21), U(2031, 3, 23))
    svc.book("M1", "I3", U(2031, 3, 21), U(2031, 3, 22))  # never picked up
    c.set(U(2031, 3, 21))
    svc.pick_up(b1)
    svc.pick_up(b2)
    return svc, c, b1, b2


def test_ongoing_rentals_count_to_now(env):
    svc, clock, b1, b2 = env
    clock.set(U(2031, 3, 21, 17))
    n = len(svc.events())
    rep = svc.report("utilization", (U(2031, 3, 21), U(2031, 3, 21, 21)))
    assert rep == {"I1": Decimal("0.6667"), "I2": Decimal("0.6667"), "I3": Decimal("0.0000")}
    assert all(v.as_tuple().exponent == -4 for v in rep.values())
    assert len(svc.events()) == n


def test_returned_and_partial_windows(env):
    svc, clock, b1, b2 = env
    clock.set(U(2031, 3, 21, 21))
    svc.return_item(b1)
    clock.set(U(2031, 3, 22))
    rep = svc.report("utilization", (U(2031, 3, 21, 15), U(2031, 3, 22, 15)))
    assert rep["I1"] == Decimal("0.2500")
    assert rep["I2"] == Decimal("0.7500")
    assert rep["I3"] == Decimal("0.0000")
    rep = svc.report("utilization", (U(2031, 3, 21, 0), U(2031, 3, 21, 12)))
    assert rep["I1"] == Decimal("0.2500")


def test_unknown_report_kind(env):
    svc, clock, b1, b2 = env
    with pytest.raises(rental.DomainError) as ei:
        svc.report("nope", (U(2031, 3, 21), U(2031, 3, 22)))
    assert ei.value.code == "INVALID_ARGUMENT"
