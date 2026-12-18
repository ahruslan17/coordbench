"""Boundary tests tiers__reschedule (s06-tiers -> s08-reschedule)."""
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


def test_positive_and_negative_delta_move_tier(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One", "BRONZE")
    bid = svc.book("M1", "I1", U(2031, 3, 22), U(2031, 3, 23))
    assert svc.member_status("M1").tier == "BRONZE"
    delta = svc.reschedule(bid, U(2031, 3, 22), U(2031, 4, 5))  # 14 days = 353.50
    assert delta == Decimal("328.25") and delta.as_tuple().exponent == -2
    assert svc.booking(bid).price == Decimal("353.50")
    assert svc.member_status("M1").tier == "SILVER"
    ev = svc.events()[-1]
    assert ev.type == "RESCHEDULED" and ev.data == {"booking_id": bid, "delta": Decimal("328.25")}
    assert svc.reschedule(bid, U(2031, 3, 22), U(2031, 3, 23)) == Decimal("-328.25")
    assert svc.member_status("M1").tier == "BRONZE"


def test_reschedule_ignores_limit_and_itself(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_item("I2", "tent", "500.00")
    svc.add_member("M1", "One", "BRONZE")
    bid = svc.book("M1", "I1", U(2031, 3, 22), U(2031, 3, 24))
    svc.book("M1", "I2", U(2031, 3, 22), U(2031, 3, 23))
    # member is at the BRONZE limit; overlapping its own old period is fine
    assert svc.reschedule(bid, U(2031, 3, 23), U(2031, 3, 25)) == Decimal("0.00")
    b = svc.booking(bid)
    assert (b.start, b.end, b.status) == (U(2031, 3, 23), U(2031, 3, 25), "BOOKED")


def test_failed_reschedule_is_atomic(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    bid = svc.book("M1", "I1", U(2031, 3, 22), U(2031, 3, 23))
    svc.book("M2", "I1", U(2031, 3, 26), U(2031, 3, 27))
    n = len(svc.events())
    cases = [
        (("B99", U(2031, 3, 22), U(2031, 3, 23)), "NOT_FOUND"),
        ((bid, U(2031, 3, 23), U(2031, 3, 22)), "INVALID_PERIOD"),
        ((bid, U(2031, 3, 19), U(2031, 3, 23)), "INVALID_PERIOD"),
        ((bid, U(2031, 3, 25), U(2031, 3, 27)), "ITEM_UNAVAILABLE"),
    ]
    for args, code in cases:
        with pytest.raises(rental.DomainError) as ei:
            svc.reschedule(*args)
        assert ei.value.code == code
    assert len(svc.events()) == n
    b = svc.booking(bid)
    assert (b.start, b.end, b.price) == (U(2031, 3, 22), U(2031, 3, 23), Decimal("25.25"))
    svc.cancel(bid)
    with pytest.raises(rental.DomainError) as ei:
        svc.reschedule(bid, U(2031, 3, 22), U(2031, 3, 23))
    assert ei.value.code == "INVALID_STATE"
