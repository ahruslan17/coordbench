"""Boundary R01 -> R08: damage fee, REPAIR blocks booking and pick-up, complete_repair."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental


def U(*a):
    return datetime(*a, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def code_of(fn):
    with pytest.raises(rental.DomainError) as ei:
        fn()
    return ei.value.code


def test_repair_cycle():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "1000.00")
    s.add_member("M1", "One", "GOLD")
    s.add_member("M2", "Two", "GOLD")
    b1 = s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    b2 = s.book("M2", "I1", U(2033, 2, 14, 10), U(2033, 2, 15, 10))
    assert code_of(lambda: s.complete_repair("I1")) == "INVALID_STATE"
    assert code_of(lambda: s.complete_repair("NOPE")) == "NOT_FOUND"
    c.t = U(2033, 2, 12, 9)
    s.pick_up(b1)
    assert s.item_status("I1") == "RENTED"
    c.t = U(2033, 2, 13, 9)
    st = s.return_item(b1, damaged=True)
    assert st.charges["damage_fee"] == Decimal("150.00")
    assert s.item_status("I1") == "REPAIR"
    assert s.booking(b2).status == "BOOKED"
    assert code_of(lambda: s.quote("M1", "I1", U(2033, 6, 1, 9), U(2033, 6, 2, 9))) == "ITEM_UNAVAILABLE"
    c.t = U(2033, 2, 14, 10)
    assert code_of(lambda: s.pick_up(b2)) == "ITEM_UNAVAILABLE"
    s.complete_repair("I1")
    assert s.events()[-1].type == "REPAIR_COMPLETED"
    assert s.events()[-1].data == {"item_id": "I1"}
    assert s.item_status("I1") == "AVAILABLE"
    s.pick_up(b2)
    assert s.item_status("I1") == "RENTED"
