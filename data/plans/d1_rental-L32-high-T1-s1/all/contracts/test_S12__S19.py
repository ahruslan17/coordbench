"""Boundary tests S12 -> S19 (waitlist; members at their limit are skipped)."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental

UTC = timezone.utc


def dt(*a):
    return datetime(*a, tzinfo=UTC)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return Clock(dt(2031, 2, 13, 9))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_auto_booking_on_cancel(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("H", "Holder", "GOLD")
    svc.add_member("W1", "Waiter", "GOLD")
    b = svc.book("H", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 18, 9))
    assert svc.join_waitlist("W1", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == 1
    ev = svc.events()[-1]
    assert ev.type == "WAITLIST_JOINED" and ev.data == {"member_id": "W1", "item_id": "I1", "position": 1}
    n = len(svc.events())
    svc.cancel(b)
    new = svc.events(n)
    assert [e.type for e in new] == ["CANCELLED", "BOOKED", "NOTIFICATION"]
    assert new[1].data == {"booking_id": "B2", "member_id": "W1", "item_id": "I1",
                           "price": Decimal("34.86"), "auto": True}
    assert new[2].data == {"member_id": "W1", "kind": "waitlist", "booking_id": "B2"}
    bk = svc.booking("B2")
    assert (bk.start, bk.end, bk.status) == (dt(2031, 2, 16, 9), dt(2031, 2, 17, 9), "BOOKED")


def test_join_errors(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("W1", "Waiter", "GOLD")
    n = len(svc.events())
    assert code_of(svc.join_waitlist, "W1", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == "INVALID_STATE"
    assert code_of(svc.join_waitlist, "WX", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == "NOT_FOUND"
    assert code_of(svc.join_waitlist, "W1", "I1", dt(2031, 2, 17, 9), dt(2031, 2, 16, 9)) == "INVALID_PERIOD"
    assert len(svc.events()) == n


def test_member_at_limit_skipped_and_kept(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_item("I2", "camera", "100000.00")
    svc.add_member("H", "Holder", "GOLD")
    svc.add_member("W1", "Bronze waiter")
    svc.add_member("W2", "Gold waiter", "GOLD")
    hb = svc.book("H", "I1", dt(2031, 2, 15, 9), dt(2031, 2, 18, 9))
    w1_other = svc.book("W1", "I2", dt(2031, 2, 20, 9), dt(2031, 2, 21, 9))
    assert svc.join_waitlist("W1", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == 1
    assert svc.join_waitlist("W2", "I1", dt(2031, 2, 16, 9), dt(2031, 2, 17, 9)) == 2
    svc.cancel(hb)
    autos = [e for e in svc.events() if e.type == "BOOKED" and e.data["auto"]]
    assert [e.data["member_id"] for e in autos] == ["W2"]
    w2b = autos[0].data["booking_id"]
    # W1 stays in the queue and is served on the next trigger for I1
    svc.cancel(w1_other)
    svc.cancel(w2b)
    autos = [e for e in svc.events() if e.type == "BOOKED" and e.data["auto"]]
    assert [e.data["member_id"] for e in autos] == ["W2", "W1"]
    assert svc.member_status("W1").active_bookings == 1
