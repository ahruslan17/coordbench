"""Boundary tests tiers__top_members (s06-tiers -> s16-top-members)."""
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


T0 = U(2031, 3, 20)


@pytest.fixture
def env():
    c = Clock(T0)
    svc = rental.RentalService(c)
    for i in ("I1", "I2", "I3"):
        svc.add_item(i, "tent", "500.00")
    for m in ("M1", "M2", "M3"):
        svc.add_member(m, m, "GOLD")
    svc.book("M1", "I1", U(2031, 3, 21), U(2031, 3, 22))          # +25.25 at T0
    b2 = svc.book("M2", "I2", U(2031, 3, 24), U(2031, 3, 26))     # +50.50 at T0
    assert svc.cancel(b2) == Decimal("50.50")                     # -50.50 at T0 -> net 0
    b3 = svc.book("M3", "I3", U(2031, 3, 21), U(2031, 3, 22))     # +25.25 at T0
    c.set(U(2031, 3, 21))
    svc.pick_up(b3)
    c.set(U(2031, 3, 22, 9, 1))
    svc.return_item(b3)                                           # late_fee 3.50 -> debt
    svc.pay_debt("M3", "3.50")                                    # +3.50 at 03-22 09:01
    return svc, c


def test_window_is_half_open_and_zero_net_excluded(env):
    svc, clock = env
    n = len(svc.events())
    rep = svc.report("top_members", (T0, T0 + timedelta(hours=1)))
    assert rep == [("M1", Decimal("25.25")), ("M3", Decimal("25.25"))]
    assert all(a.as_tuple().exponent == -2 for _, a in rep)
    assert svc.report("top_members", (U(2031, 3, 19), T0)) == []
    assert svc.report("top_members", (T0 + timedelta(minutes=1), U(2031, 3, 22))) == []
    assert len(svc.events()) == n


def test_debt_payments_count(env):
    svc, clock = env
    assert svc.report("top_members", (U(2031, 3, 22), U(2031, 3, 23))) == [("M3", Decimal("3.50"))]
    assert svc.report("top_members", (T0, U(2031, 3, 23))) == [("M3", Decimal("28.75")), ("M1", Decimal("25.25"))]
