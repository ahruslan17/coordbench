from datetime import datetime, timezone

import pytest

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def _late_cycle(svc, c, item, day, late_minute):
    svc.add_item(item, "camera", "1000.00")
    bid = svc.book("M1", item, T(2036, 1, day, 9), T(2036, 1, day + 1, 9))
    c.t = T(2036, 1, day, 9)
    svc.pick_up(bid)
    c.t = T(2036, 1, day + 1, 17, late_minute)
    svc.return_item(bid)


def test_three_late_returns_suspend_for_14_days():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_member("M1", "One", "GOLD")
    svc.add_item("X", "camera", "1000.00")
    _late_cycle(svc, c, "L1", 14, 1)
    _late_cycle(svc, c, "L2", 17, 1)
    _late_cycle(svc, c, "L3", 20, 1)
    types = [e.type for e in svc.events()]
    assert types[-2:] == ["RETURNED", "SUSPENDED"]
    assert svc.events()[-1].data == {"member_id": "M1", "until": T(2036, 2, 4, 17, 1)}
    assert svc.member_status("M1").suspended_until == T(2036, 2, 4, 17, 1)
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", "X", T(2036, 1, 25, 9), T(2036, 1, 26, 9))
    assert ei.value.code == "MEMBER_SUSPENDED"
    c.t = T(2036, 2, 4, 17, 1)
    assert svc.member_status("M1").suspended_until is None


def test_returns_within_grace_do_not_count():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_member("M1", "One", "GOLD")
    _late_cycle(svc, c, "L1", 14, 0)
    _late_cycle(svc, c, "L2", 17, 0)
    _late_cycle(svc, c, "L3", 20, 0)
    assert "SUSPENDED" not in [e.type for e in svc.events()]
    assert svc.member_status("M1").suspended_until is None
