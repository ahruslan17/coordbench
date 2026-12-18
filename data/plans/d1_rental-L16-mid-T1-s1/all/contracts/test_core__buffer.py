"""Boundary tests core__buffer (s01-core-seasonal -> s09-buffer)."""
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
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    return svc, c


def _unavailable(svc, start, end):
    with pytest.raises(rental.DomainError) as ei:
        svc.quote("M2", "I1", start, end)
    assert ei.value.code == "ITEM_UNAVAILABLE"
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M2", "I1", start, end)
    assert ei.value.code == "ITEM_UNAVAILABLE"


def test_buffer_after_existing_booking(env):
    svc, clock = env
    svc.book("M1", "I1", U(2031, 3, 22), U(2031, 3, 23))
    _unavailable(svc, U(2031, 3, 23, 9, 0), U(2031, 3, 24))
    _unavailable(svc, U(2031, 3, 23, 9, 59), U(2031, 3, 24))
    assert svc.book("M2", "I1", U(2031, 3, 23, 10, 0), U(2031, 3, 24)) == "B2"


def test_buffer_before_existing_booking(env):
    svc, clock = env
    svc.book("M1", "I1", U(2031, 3, 25), U(2031, 3, 26))
    _unavailable(svc, U(2031, 3, 24), U(2031, 3, 25, 8, 1))
    svc.book("M2", "I1", U(2031, 3, 24), U(2031, 3, 25, 8, 0))


def test_cancelled_booking_frees_buffer(env):
    svc, clock = env
    b = svc.book("M1", "I1", U(2031, 3, 22), U(2031, 3, 23))
    svc.cancel(b)
    svc.book("M2", "I1", U(2031, 3, 23, 9, 0), U(2031, 3, 24))


def test_overdue_pickup_blocks_everything_until_return(env):
    svc, clock = env
    b = svc.book("M1", "I1", U(2031, 3, 21), U(2031, 3, 22))
    clock.set(U(2031, 3, 21))
    svc.pick_up(b)
    clock.set(U(2031, 3, 22))  # now >= end: overdue
    n = len(svc.events())
    _unavailable(svc, U(2031, 4, 10), U(2031, 4, 11))
    assert len(svc.events()) == n
    svc.return_item(b)
    svc.book("M2", "I1", U(2031, 4, 10), U(2031, 4, 11))
