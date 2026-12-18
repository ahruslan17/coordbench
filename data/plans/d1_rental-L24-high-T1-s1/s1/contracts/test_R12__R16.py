"""Boundary tests R12 -> R16 (members with debt are skipped by the waitlist until paid)."""
import sys
from datetime import datetime, timezone
from decimal import Decimal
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
    s.add_item("J1", "camera", "1000.00")
    s.add_member("M1", "Holder 1", "GOLD")
    s.add_member("M2", "Holder 2", "GOLD")
    s.add_member("W1", "Waiter", "BRONZE")
    return s


def autos(svc):
    return [e for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]


def test_debtor_skipped_then_served_after_payment(svc, clock):
    j = svc.book("W1", "J1", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(j)
    clock.set(T(2036, 2, 19, 9, 0))
    svc.return_item(j, damaged=True)
    assert svc.member_status("W1").debt == Decimal("150.00")
    b1 = svc.book("M1", "I1", T(2036, 2, 25, 9, 0), T(2036, 2, 27, 9, 0))
    b2 = svc.book("M2", "I1", T(2036, 3, 5, 9, 0), T(2036, 3, 6, 9, 0))
    assert svc.join_waitlist("W1", "I1", T(2036, 2, 25, 9, 0), T(2036, 2, 26, 9, 0)) == 1
    svc.cancel(b1)
    assert autos(svc) == []
    svc.pay_debt("W1", "150.00")
    assert autos(svc) == []
    svc.cancel(b2)
    a = autos(svc)
    assert len(a) == 1 and a[0].data["member_id"] == "W1"
    bk = svc.booking(a[0].data["booking_id"])
    assert (bk.start, bk.end, bk.price) == (T(2036, 2, 25, 9, 0), T(2036, 2, 26, 9, 0), Decimal("17.40"))
