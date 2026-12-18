"""Boundary tests R10 -> R16 (waitlist processing; members at the limit are skipped)."""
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
    for i in ("I1", "J1", "J2"):
        s.add_item(i, "camera", "100000.00")
    s.add_member("M1", "Holder", "GOLD")
    s.add_member("W1", "Waiter 1", "BRONZE")
    s.add_member("W2", "Waiter 2", "GOLD")
    s.add_member("W3", "Waiter 3", "GOLD")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def autos(svc):
    return [e for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]


HOLD = (T(2036, 2, 19, 9, 0), T(2036, 2, 22, 9, 0))
WANT = (T(2036, 2, 20, 9, 0), T(2036, 2, 21, 9, 0))


def test_cancel_auto_books_waiter(svc):
    b = svc.book("M1", "I1", *HOLD)
    assert svc.join_waitlist("W2", "I1", *WANT) == 1
    ev = [e for e in svc.events() if e.type == "WAITLIST_JOINED"][-1]
    assert ev.data == {"member_id": "W2", "item_id": "I1", "position": 1}
    svc.cancel(b)
    a = autos(svc)
    assert len(a) == 1 and a[0].data["member_id"] == "W2"
    nb = a[0].data["booking_id"]
    bk = svc.booking(nb)
    assert (bk.member_id, bk.item_id, bk.start, bk.end, bk.status, bk.price) == (
        "W2", "I1", WANT[0], WANT[1], "BOOKED", Decimal("15.31"))
    types = [e.type for e in svc.events()]
    i = types.index("CANCELLED")
    assert types[i + 1:i + 3] == ["BOOKED", "NOTIFICATION"]
    note = svc.events()[i + 2]
    assert note.data == {"member_id": "W2", "kind": "waitlist", "booking_id": nb}


def test_free_period_cannot_be_waitlisted(svc):
    assert err(svc.join_waitlist, "W2", "I1", *WANT) == "INVALID_STATE"
    assert err(svc.join_waitlist, "NOPE", "I1", *WANT) == "NOT_FOUND"
    svc.book("M1", "I1", *HOLD)
    assert err(svc.join_waitlist, "W2", "I1", WANT[1], WANT[0]) == "INVALID_PERIOD"


def test_member_at_limit_is_skipped_and_stays(svc):
    svc.book("W1", "J1", *HOLD)
    svc.book("W1", "J2", *HOLD)
    b = svc.book("M1", "I1", *HOLD)
    assert svc.join_waitlist("W1", "I1", *WANT) == 1
    assert svc.join_waitlist("W2", "I1", *WANT) == 2
    svc.cancel(b)
    a = autos(svc)
    assert [e.data["member_id"] for e in a] == ["W2"]
    assert svc.member_status("W1").active_bookings == 2
    # W1 is still queued (position 1), so the next joiner gets position 2
    assert svc.join_waitlist("W3", "I1", *WANT) == 2


def test_entries_in_the_past_are_dropped(svc, clock):
    b = svc.book("M1", "I1", *HOLD)
    svc.join_waitlist("W2", "I1", *WANT)
    clock.set(T(2036, 2, 20, 10, 0))
    svc.cancel(b)
    assert autos(svc) == []
    svc.book("M1", "I1", T(2036, 2, 21, 9, 0), T(2036, 2, 22, 9, 0))
    assert svc.join_waitlist("W3", "I1", T(2036, 2, 21, 10, 0), T(2036, 2, 22, 10, 0)) == 1


def test_return_processes_waitlist_after_returned(svc, clock):
    b = svc.book("M1", "I1", T(2036, 2, 18, 9, 0), T(2036, 2, 22, 9, 0))
    svc.join_waitlist("W2", "I1", *WANT)
    clock.set(T(2036, 2, 18, 9, 0))
    svc.pick_up(b)
    clock.set(T(2036, 2, 19, 9, 0))
    svc.return_item(b)
    types = [e.type for e in svc.events()]
    i = types.index("RETURNED")
    assert types[i + 1:i + 3] == ["BOOKED", "NOTIFICATION"]
    assert autos(svc)[0].data["member_id"] == "W2"
