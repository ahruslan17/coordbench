"""Boundary tests R01 -> R14 (occupied intervals + 4 h buffer in the availability predicate)."""
import sys
from datetime import datetime, timezone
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
    s.add_member("M1", "Member One", "GOLD")
    s.add_member("M2", "Member Two", "GOLD")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_buffer_after_end(svc):
    svc.book("M1", "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0))
    assert err(svc.book, "M2", "I1", T(2036, 2, 20, 9, 0), T(2036, 2, 21, 9, 0)) == "ITEM_UNAVAILABLE"
    assert err(svc.quote, "M2", "I1", T(2036, 2, 20, 12, 59), T(2036, 2, 21, 9, 0)) == "ITEM_UNAVAILABLE"
    svc.book("M2", "I1", T(2036, 2, 20, 13, 0), T(2036, 2, 21, 9, 0))


def test_buffer_before_start(svc):
    svc.book("M1", "I1", T(2036, 2, 22, 9, 0), T(2036, 2, 23, 9, 0))
    assert err(svc.book, "M2", "I1", T(2036, 2, 21, 9, 0), T(2036, 2, 22, 5, 1)) == "ITEM_UNAVAILABLE"
    svc.book("M2", "I1", T(2036, 2, 21, 9, 0), T(2036, 2, 22, 5, 0))


def test_returned_or_cancelled_bookings_carry_no_buffer(svc, clock):
    b1 = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(b1)
    clock.set(T(2036, 2, 18, 12, 0))
    svc.return_item(b1)
    b2 = svc.book("M2", "I1", T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0))
    svc.cancel(b2)
    svc.book("M1", "I1", T(2036, 2, 18, 13, 0), T(2036, 2, 20, 9, 0))


def test_overdue_pickup_blocks_everything(svc, clock):
    b1 = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(b1)
    clock.set(T(2036, 2, 18, 20, 0))
    svc.quote("M2", "I1", T(2036, 3, 10, 9, 0), T(2036, 3, 11, 9, 0))
    clock.set(T(2036, 2, 19, 9, 0))
    assert err(svc.quote, "M2", "I1", T(2036, 3, 10, 9, 0), T(2036, 3, 11, 9, 0)) == "ITEM_UNAVAILABLE"
