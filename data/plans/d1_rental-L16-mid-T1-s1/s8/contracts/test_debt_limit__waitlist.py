"""Boundary tests debt_limit__waitlist (s07-debt-limit -> s12-waitlist)."""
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
    return rental.RentalService(c), c


def _autos(svc):
    return [e for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]


def test_indebted_member_skipped_then_served(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_item("I2", "tent", "500.00")
    svc.add_member("M1", "Holder", "GOLD")
    svc.add_member("W1", "Waiter", "GOLD")
    bx = svc.book("M1", "I1", U(2031, 3, 29), U(2031, 4, 5))
    by = svc.book("M1", "I1", U(2031, 4, 10), U(2031, 4, 11))
    w = svc.book("W1", "I2", U(2031, 3, 21), U(2031, 3, 22))
    clock.set(U(2031, 3, 21))
    svc.pick_up(w)
    clock.set(U(2031, 3, 28))
    assert svc.return_item(w).debt_added == Decimal("51.00")
    assert svc.join_waitlist("W1", "I1", U(2031, 3, 30), U(2031, 3, 31)) == 1
    n = len(svc.events())
    svc.cancel(bx)
    assert [e.type for e in svc.events()[n:]] == ["CANCELLED"]
    assert _autos(svc) == []
    svc.pay_debt("W1", "1.00")
    assert _autos(svc) == []
    svc.cancel(by)
    autos = _autos(svc)
    assert len(autos) == 1 and autos[0].data["member_id"] == "W1"
    bk = svc.booking(autos[0].data["booking_id"])
    assert (bk.start, bk.end) == (U(2031, 3, 30), U(2031, 3, 31))
