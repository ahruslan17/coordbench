"""Boundary tests s05_s10: late determination after grace (S05) -> suspensions (S10)."""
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


STARTS = [dt(2031, 2, 5, 9), dt(2031, 2, 8, 9), dt(2031, 2, 11, 9)]


def _series(svc, clock, starts=STARTS, minute=1):
    """GOLD member returns one booking per item at end + 12 h + `minute`."""
    svc.add_member("M1", "One", "GOLD")
    bids = []
    for i, s in enumerate(starts):
        svc.add_item(f"L{i}", "camera", "100000.00")
        bids.append(svc.book("M1", f"L{i}", s, s + timedelta(days=1)))
    for bid, s in zip(bids, starts):
        clock.set(s)
        svc.pick_up(bid)
        clock.set(s + timedelta(days=1, hours=12, minutes=minute))
        svc.return_item(bid)
    return bids


def test_three_late_returns_suspend(svc, clock):
    _series(svc, clock)
    until = dt(2031, 3, 14, 21, 1)
    assert svc.member_status("M1").suspended_until == until
    evs = svc.events()
    assert [e.type for e in evs[-2:]] == ["RETURNED", "SUSPENDED"]
    assert evs[-1].data == {"member_id": "M1", "until": until}
    svc.add_item("X", "camera", "100000.00")
    n = len(svc.events())
    assert code_of(svc.book, "M1", "X", dt(2031, 2, 13, 21, 1), dt(2031, 2, 14, 21, 1)) == "MEMBER_SUSPENDED"
    assert code_of(svc.quote, "M1", "X", dt(2031, 2, 13, 21, 1), dt(2031, 2, 14, 21, 1)) == "MEMBER_SUSPENDED"
    assert len(svc.events()) == n


def test_suspension_ends_exactly_at_until(svc, clock):
    _series(svc, clock)
    svc.add_item("X", "camera", "100000.00")
    clock.set(dt(2031, 3, 14, 21, 0))
    assert svc.member_status("M1").suspended_until is not None
    clock.set(dt(2031, 3, 14, 21, 1))
    assert svc.member_status("M1").suspended_until is None
    svc.book("M1", "X", dt(2031, 3, 15, 21, 1), dt(2031, 3, 16, 21, 1))


def test_returns_within_grace_do_not_count(svc, clock):
    _series(svc, clock, minute=0)
    assert svc.member_status("M1").suspended_until is None
    assert "SUSPENDED" not in [e.type for e in svc.events()]


def test_series_longer_than_180_days_does_not_suspend(svc, clock):
    _series(svc, clock, starts=[dt(2031, 2, 5, 9), dt(2031, 6, 1, 9), dt(2031, 8, 10, 9)])
    assert svc.member_status("M1").suspended_until is None


def test_returns_before_previous_suspension_end_do_not_count_again(svc, clock):
    svc.add_item("K", "camera", "100000.00")
    _series(svc, clock)
    assert svc.member_status("M1").suspended_until == dt(2031, 3, 14, 21, 1)
    clock.set(dt(2031, 3, 14, 21, 1))
    bid = svc.book("M1", "K", dt(2031, 3, 16, 9), dt(2031, 3, 17, 9))
    clock.set(dt(2031, 3, 16, 9))
    svc.pick_up(bid)
    clock.set(dt(2031, 3, 17, 21, 1))  # late again, but earlier returns must not count again
    svc.return_item(bid)
    assert svc.member_status("M1").suspended_until is None
    assert [e.type for e in svc.events()].count("SUSPENDED") == 1


def test_booking_made_before_suspension_can_be_picked_up(svc, clock):
    svc.add_member("M1", "One", "GOLD")
    svc.add_item("K", "camera", "100000.00")
    pre = svc.book("M1", "K", dt(2031, 2, 20, 9), dt(2031, 2, 21, 9))
    bids = []
    for i, s in enumerate(STARTS):
        svc.add_item(f"L{i}", "camera", "100000.00")
        bids.append(svc.book("M1", f"L{i}", s, s + timedelta(days=1)))
    for bid, s in zip(bids, STARTS):
        clock.set(s)
        svc.pick_up(bid)
        clock.set(s + timedelta(days=1, hours=12, minutes=1))
        svc.return_item(bid)
    assert svc.member_status("M1").suspended_until is not None
    clock.set(dt(2031, 2, 20, 9))
    svc.pick_up(pre)
    assert svc.booking(pre).status == "PICKED_UP"
