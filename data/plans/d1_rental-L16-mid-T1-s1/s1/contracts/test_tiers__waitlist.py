"""Boundary tests tiers__waitlist (s06-tiers -> s12-waitlist)."""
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


def test_auto_booking_is_charged_and_counts_for_tier(env):
    svc, clock = env
    svc.add_item("I1", "tent", "500.00")
    svc.add_member("M1", "Holder", "GOLD")
    svc.add_member("W1", "Waiter", "BRONZE")
    b = svc.book("M1", "I1", U(2031, 3, 22), U(2031, 4, 10))
    assert svc.join_waitlist("W1", "I1", U(2031, 3, 24), U(2031, 4, 7)) == 1
    ev = svc.events()[-1]
    assert ev.type == "WAITLIST_JOINED"
    assert ev.data == {"member_id": "W1", "item_id": "I1", "position": 1}
    assert svc.member_status("W1").tier == "BRONZE"
    svc.cancel(b)
    autos = _autos(svc)
    assert len(autos) == 1
    nb = autos[0].data["booking_id"]
    assert autos[0].data["price"] == Decimal("353.50")
    assert svc.booking(nb).price == Decimal("353.50")
    assert svc.member_status("W1").tier == "SILVER"
    types = [e.type for e in svc.events()]
    assert types[-3:] == ["CANCELLED", "BOOKED", "NOTIFICATION"]
    note = svc.events()[-1]
    assert note.data == {"member_id": "W1", "kind": "waitlist", "booking_id": nb}


def test_member_at_limit_is_skipped_until_slot_frees(env):
    svc, clock = env
    for i in ("I1", "I2", "I3"):
        svc.add_item(i, "tent", "500.00")
    svc.add_member("M1", "Holder", "GOLD")
    svc.add_member("W1", "Waiter", "BRONZE")
    ba = svc.book("M1", "I1", U(2031, 3, 22), U(2031, 3, 25))
    bb = svc.book("M1", "I1", U(2031, 3, 26), U(2031, 3, 28))
    w2 = svc.book("W1", "I2", U(2031, 3, 22), U(2031, 3, 23))
    svc.book("W1", "I3", U(2031, 3, 22), U(2031, 3, 23))
    assert svc.join_waitlist("W1", "I1", U(2031, 3, 23), U(2031, 3, 24)) == 1
    svc.cancel(ba)
    assert _autos(svc) == []
    assert svc.member_status("W1").active_bookings == 2
    svc.cancel(w2)
    assert _autos(svc) == []
    svc.cancel(bb)
    autos = _autos(svc)
    assert len(autos) == 1 and autos[0].data["member_id"] == "W1"
    bk = svc.booking(autos[0].data["booking_id"])
    assert (bk.item_id, bk.start, bk.end, bk.status) == ("I1", U(2031, 3, 23), U(2031, 3, 24), "BOOKED")
