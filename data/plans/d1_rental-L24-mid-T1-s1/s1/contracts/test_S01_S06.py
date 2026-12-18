from datetime import datetime, timedelta, timezone

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def _setup(tier):
    c = Clock(T(2036, 3, 1, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", tier)
    bid = svc.book("M1", "I1", T(2036, 3, 3, 9), T(2036, 3, 4, 9))
    return svc, c, bid


def test_grace_by_tier():
    for tier, hours in (("BRONZE", 1), ("SILVER", 4), ("GOLD", 8)):
        svc, c, _ = _setup(tier)
        assert svc._grace("M1", c.t) == timedelta(hours=hours)


def test_late_days_boundaries():
    svc, c, bid = _setup("SILVER")
    b = svc.booking(bid)
    assert svc._late_days(b, T(2036, 3, 4, 13, 0)) == 0
    assert svc._late_days(b, T(2036, 3, 4, 13, 1)) == 1
    assert svc._late_days(b, T(2036, 3, 5, 13, 0)) == 1
    assert svc._late_days(b, T(2036, 3, 5, 13, 1)) == 2


def test_overdue_is_strict_after_grace():
    svc, c, bid = _setup("SILVER")
    c.t = T(2036, 3, 3, 9)
    svc.pick_up(bid)
    b = svc.booking(bid)
    assert not svc._is_overdue(b, T(2036, 3, 4, 13, 0))
    assert svc._is_overdue(b, T(2036, 3, 4, 13, 1))
