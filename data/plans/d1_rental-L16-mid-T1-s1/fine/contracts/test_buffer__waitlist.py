"""Boundary tests buffer__waitlist (s09-buffer -> s12-waitlist)."""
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
    for m in ("M1", "M2", "W1", "W2"):
        svc.add_member(m, m, "GOLD")
    return svc, c


def _auto_members(svc):
    return [e.data["member_id"] for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]


def test_join_respects_buffer(env):
    svc, clock = env
    svc.book("M1", "I1", U(2031, 3, 22), U(2031, 3, 23))
    assert svc.join_waitlist("W1", "I1", U(2031, 3, 23, 9, 30), U(2031, 3, 24)) == 1
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.join_waitlist("W2", "I1", U(2031, 3, 23, 10, 0), U(2031, 3, 24))
    assert ei.value.code == "INVALID_STATE"
    assert len(svc.events()) == n
    assert svc.join_waitlist("W2", "I1", U(2031, 3, 22, 12), U(2031, 3, 22, 20)) == 2


def test_processing_respects_buffer_before_next_booking(env):
    svc, clock = env
    ba = svc.book("M1", "I1", U(2031, 3, 22), U(2031, 3, 23))
    assert svc.join_waitlist("W1", "I1", U(2031, 3, 23, 9, 30), U(2031, 3, 24)) == 1
    assert svc.join_waitlist("W2", "I1", U(2031, 3, 22, 12), U(2031, 3, 22, 20)) == 2
    m2 = svc.book("M2", "I1", U(2031, 3, 24, 9, 30), U(2031, 3, 25))
    svc.cancel(ba)
    # W1 ends 03-24 09:00, only 30 min before M2's booking: stays queued; W2 is served
    assert _auto_members(svc) == ["W2"]
    svc.cancel(m2)
    assert _auto_members(svc) == ["W2", "W1"]
