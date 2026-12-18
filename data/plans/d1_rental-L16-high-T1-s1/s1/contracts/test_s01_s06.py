"""Boundary tests s01_s06: return pipeline + item blocks (S01) -> damage and repair (S06)."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

import rental
from rental import DomainError
from rental import fees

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
    return Clock(dt(2031, 2, 4, 9, 0))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def code_of(fn, *a, **kw):
    with pytest.raises(DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_damage_fee_rounding():
    assert fees.damage_fee(Decimal("1000.00")) == Decimal("250.00")
    assert fees.damage_fee(Decimal("10.02")) == Decimal("2.50")


def test_damaged_return_blocks_item_until_repaired(svc, clock):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    b1 = svc.book("M1", "I1", dt(2031, 4, 5, 9), dt(2031, 4, 6, 9))
    b2 = svc.book("M1", "I1", dt(2031, 4, 10, 9), dt(2031, 4, 11, 9))
    clock.set(dt(2031, 4, 5, 9))
    svc.pick_up(b1)
    clock.set(dt(2031, 4, 6, 9))
    st = svc.return_item(b1, damaged=True)
    assert st.charges == {"damage_fee": Decimal("250.00")}
    assert svc.item_status("I1") == "REPAIR"
    assert code_of(svc.book, "M1", "I1", dt(2031, 6, 1, 9), dt(2031, 6, 2, 9)) == "ITEM_UNAVAILABLE"
    assert code_of(svc.quote, "M1", "I1", dt(2031, 6, 1, 9), dt(2031, 6, 2, 9)) == "ITEM_UNAVAILABLE"
    clock.set(dt(2031, 4, 10, 9))
    n = len(svc.events())
    assert code_of(svc.pick_up, b2) == "ITEM_UNAVAILABLE"
    assert len(svc.events()) == n
    assert svc.booking(b2).status == "BOOKED"
    svc.complete_repair("I1")
    ev = svc.events()[-1]
    assert ev.type == "REPAIR_COMPLETED"
    assert ev.data == {"item_id": "I1"}
    assert svc.item_status("I1") == "AVAILABLE"
    svc.pick_up(b2)
    assert svc.item_status("I1") == "RENTED"


def test_complete_repair_errors_record_nothing(svc):
    svc.add_item("I1", "camera", "1000.00")
    n = len(svc.events())
    assert code_of(svc.complete_repair, "I1") == "INVALID_STATE"
    assert code_of(svc.complete_repair, "NOPE") == "NOT_FOUND"
    assert len(svc.events()) == n
    assert svc.item_status("I1") == "AVAILABLE"
