"""Boundary tests S01 -> S09 (damage and repair)."""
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


def test_damage_repair_blocks_and_complete(svc, clock):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    svc.add_member("M2", "Two", "GOLD")
    b1 = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    b2 = svc.book("M2", "I1", dt(2031, 2, 20, 9), dt(2031, 2, 21, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(b1)
    clock.set(dt(2031, 2, 15, 9))
    st = svc.return_item(b1, damaged=True)
    assert st.charges == {"damage_fee": Decimal("150.00")}
    assert svc.item_status("I1") == "REPAIR"
    assert code_of(svc.book, "M2", "I1", dt(2031, 3, 1, 9), dt(2031, 3, 2, 9)) == "ITEM_UNAVAILABLE"
    assert code_of(svc.quote, "M2", "I1", dt(2031, 6, 1, 9), dt(2031, 6, 2, 9)) == "ITEM_UNAVAILABLE"
    assert svc.booking(b2).status == "BOOKED"
    clock.set(dt(2031, 2, 20, 9))
    assert code_of(svc.pick_up, b2) == "ITEM_UNAVAILABLE"
    assert svc.booking(b2).status == "BOOKED"
    svc.complete_repair("I1")
    ev = svc.events()[-1]
    assert ev.type == "REPAIR_COMPLETED" and ev.data == {"item_id": "I1"}
    assert svc.item_status("I1") == "AVAILABLE"
    svc.pick_up(b2)
    assert svc.item_status("I1") == "RENTED"


def test_damage_fee_from_unrounded_value(svc, clock):
    svc.add_item("I1", "camera", "9733.33")
    svc.add_member("M1", "One", "GOLD")
    bid = svc.book("M1", "I1", dt(2031, 2, 14, 9), dt(2031, 2, 15, 9))
    clock.set(dt(2031, 2, 14, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 2, 15, 9))
    assert svc.return_item(bid, damaged=True).charges == {"damage_fee": Decimal("1460.00")}


def test_complete_repair_errors(svc):
    svc.add_item("I1", "camera", "1000.00")
    n = len(svc.events())
    assert code_of(svc.complete_repair, "IX") == "NOT_FOUND"
    assert code_of(svc.complete_repair, "I1") == "INVALID_STATE"
    assert len(svc.events()) == n
