"""Boundary tests s01_s16: item blocks + atomic/emit (S01) -> transfers (S16)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import DomainError

UTC = timezone.utc
D = Decimal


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
    return Clock(dt(2031, 2, 4, 9, 0))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_transfer_blocks_for_24h(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD", branch_id="airport")
    svc.transfer_item("I1", "airport")
    ev = svc.events()[-1]
    assert ev.type == "TRANSFER_STARTED"
    assert ev.data == {"item_id": "I1", "to_branch": "airport", "until": dt(2031, 2, 5, 9)}
    assert svc.item_status("I1") == "IN_TRANSIT"
    assert code_of(svc.book, "M1", "I1", dt(2031, 2, 5, 8, 59), dt(2031, 2, 6, 9)) == "ITEM_UNAVAILABLE"
    assert code_of(svc.quote, "M1", "I1", dt(2031, 2, 4, 10), dt(2031, 2, 5, 9)) == "ITEM_UNAVAILABLE"
    svc.book("M1", "I1", dt(2031, 2, 5, 9), dt(2031, 2, 6, 9))
    clock.set(dt(2031, 2, 5, 8, 59))
    assert svc.item_status("I1") == "IN_TRANSIT"
    clock.set(dt(2031, 2, 5, 9))
    assert svc.item_status("I1") == "AVAILABLE"


def test_rejected_transfers_change_nothing(svc):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    n = len(svc.events())
    assert code_of(svc.transfer_item, "IX", "airport") == "NOT_FOUND"
    assert code_of(svc.transfer_item, "I1", "harbor") == "INVALID_ARGUMENT"
    assert code_of(svc.transfer_item, "I1", "nowhere") == "NOT_FOUND"
    svc.book("M1", "I1", dt(2031, 2, 7, 9), dt(2031, 2, 8, 9))
    n = len(svc.events())
    assert code_of(svc.transfer_item, "I1", "airport") == "INVALID_STATE"
    assert len(svc.events()) == n
    assert svc.item_branch("I1") == "harbor"
    assert svc.item_status("I1") == "AVAILABLE"


def test_finished_bookings_do_not_block_transfer(svc, clock):
    svc.add_item("I1", "camera", "100000.00")
    svc.add_member("M1", "One", "GOLD")
    b1 = svc.book("M1", "I1", dt(2031, 2, 5, 9), dt(2031, 2, 6, 9))
    b2 = svc.book("M1", "I1", dt(2031, 2, 7, 9), dt(2031, 2, 8, 9))
    svc.cancel(b2)
    clock.set(dt(2031, 2, 5, 9))
    svc.pick_up(b1)
    clock.set(dt(2031, 2, 6, 9))
    svc.return_item(b1)
    svc.transfer_item("I1", "university")
    assert svc.item_branch("I1") == "university"
