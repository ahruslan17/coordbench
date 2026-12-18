"""Boundary tests R07 -> R11 (late returns after grace drive suspensions)."""
import sys
from datetime import datetime, timedelta, timezone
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
    for i in range(1, 9):
        s.add_item(f"I{i}", "camera", "100000.00")
    s.add_item("X", "camera", "100000.00")
    s.add_item("Y", "camera", "100000.00")
    return s


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def cycle(svc, clock, member, item, day, after_end=timedelta(minutes=1), pay=True):
    """Book [day, day+1d), pick up at day, return at end + after_end."""
    bid = svc.book(member, item, day, day + timedelta(days=1))
    clock.set(day)
    svc.pick_up(bid)
    clock.set(day + timedelta(days=1) + after_end)
    svc.return_item(bid)
    debt = svc.member_status(member).debt
    if pay and debt > Decimal("0.00"):
        svc.pay_debt(member, debt)
    return clock.t


def test_two_late_returns_suspend(svc, clock):
    svc.add_member("M1", "Member One", "BRONZE")
    cycle(svc, clock, "M1", "I1", T(2036, 2, 18, 9, 0))
    assert svc.member_status("M1").suspended_until is None
    t2 = cycle(svc, clock, "M1", "I2", T(2036, 2, 20, 9, 0))
    until = T(2036, 3, 6, 9, 1)
    assert t2 + timedelta(days=14) == until
    assert svc.member_status("M1").suspended_until == until
    types = [e.type for e in svc.events()]
    last_returned = len(types) - 1 - types[::-1].index("RETURNED")
    assert types[last_returned + 1] == "SUSPENDED"
    ev = [e for e in svc.events() if e.type == "SUSPENDED"][-1]
    assert ev.data["member_id"] == "M1" and ev.data["until"] == until
    assert err(svc.book, "M1", "X", T(2036, 2, 25, 9, 0), T(2036, 2, 26, 9, 0)) == "MEMBER_SUSPENDED"
    assert err(svc.quote, "M1", "X", T(2036, 2, 25, 9, 0), T(2036, 2, 26, 9, 0)) == "MEMBER_SUSPENDED"
    clock.set(T(2036, 3, 6, 9, 0))
    assert err(svc.book, "M1", "X", T(2036, 3, 7, 9, 0), T(2036, 3, 8, 9, 0)) == "MEMBER_SUSPENDED"
    clock.set(until)
    assert svc.member_status("M1").suspended_until is None
    svc.book("M1", "X", T(2036, 3, 7, 9, 0), T(2036, 3, 8, 9, 0))


def test_returns_within_grace_do_not_count(svc, clock):
    svc.add_member("S1", "Silver", "SILVER")
    cycle(svc, clock, "S1", "I1", T(2036, 2, 18, 9, 0), after_end=timedelta(hours=2))
    cycle(svc, clock, "S1", "I2", T(2036, 2, 20, 9, 0), after_end=timedelta(hours=2))
    assert svc.member_status("S1").suspended_until is None
    assert "SUSPENDED" not in [e.type for e in svc.events()]


def test_ninety_day_window(svc, clock):
    svc.add_member("M1", "Member One", "BRONZE")
    cycle(svc, clock, "M1", "I1", T(2036, 2, 18, 9, 0))   # late return 2036-02-19 09:01
    cycle(svc, clock, "M1", "I2", T(2036, 5, 20, 9, 0))   # late return 2036-05-21 09:01 (92 days later)
    assert svc.member_status("M1").suspended_until is None
    t3 = cycle(svc, clock, "M1", "I3", T(2036, 5, 22, 9, 0))
    assert svc.member_status("M1").suspended_until == t3 + timedelta(days=14)


def test_returns_before_previous_suspension_end_do_not_count_again(svc, clock):
    svc.add_member("M1", "Member One", "BRONZE")
    cycle(svc, clock, "M1", "I1", T(2036, 2, 18, 9, 0))
    cycle(svc, clock, "M1", "I2", T(2036, 2, 20, 9, 0))   # suspended until 2036-03-06 09:01
    clock.set(T(2036, 3, 6, 9, 1))
    cycle(svc, clock, "M1", "I3", T(2036, 3, 7, 9, 0))
    assert svc.member_status("M1").suspended_until is None
    t4 = cycle(svc, clock, "M1", "I4", T(2036, 3, 9, 9, 0))
    assert svc.member_status("M1").suspended_until == t4 + timedelta(days=14)


def test_suspension_checked_before_debt_and_existing_bookings_kept(svc, clock):
    svc.add_member("M1", "Member One", "BRONZE")
    future = svc.book("M1", "Y", T(2036, 4, 1, 9, 0), T(2036, 4, 2, 9, 0))
    cycle(svc, clock, "M1", "I1", T(2036, 2, 18, 9, 0))
    cycle(svc, clock, "M1", "I2", T(2036, 2, 20, 9, 0), pay=False)
    assert svc.member_status("M1").debt > Decimal("0.00")
    assert err(svc.book, "M1", "X", T(2036, 2, 25, 9, 0), T(2036, 2, 26, 9, 0)) == "MEMBER_SUSPENDED"
    assert svc.booking(future).status == "BOOKED"
