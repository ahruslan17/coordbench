"""Boundary R22 -> R24: returning to another branch changes item_branch for later bookings."""
from datetime import datetime, timezone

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


def test_return_to_other_branch():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "100000.00")
    s.add_member("M1", "One", "GOLD")
    s.add_member("M2", "Two", "GOLD", branch_id="station")
    b1 = s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    b3 = s.book("M1", "I1", U(2033, 2, 20, 9), U(2033, 2, 21, 9))
    c.t = U(2033, 2, 12, 9)
    s.pick_up(b1)
    c.t = U(2033, 2, 13, 5)
    assert code_of(lambda: s.return_item(b1, branch_id="nowhere")) == "NOT_FOUND"
    assert s.booking(b1).status == "PICKED_UP"
    assert s.item_branch("I1") == "university"
    st = s.return_item(b1, branch_id="station")
    assert "branch_fee" in st.charges
    assert s.item_branch("I1") == "station"
    assert s.booking(b3).status == "BOOKED"
    assert code_of(lambda: s.book("M1", "I1", U(2033, 3, 1, 9), U(2033, 3, 2, 9))) == "WRONG_BRANCH"
    s.book("M2", "I1", U(2033, 3, 1, 9), U(2033, 3, 2, 9))


def test_default_branch_no_fee():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "100000.00")
    s.add_member("M1", "One", "GOLD")
    b1 = s.book("M1", "I1", U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    c.t = U(2033, 2, 12, 9)
    s.pick_up(b1)
    c.t = U(2033, 2, 13, 5)
    st = s.return_item(b1)
    assert "branch_fee" not in st.charges
    assert s.item_branch("I1") == "university"
