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


def _code(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def test_branch_check_order_and_item_branch():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00", branch_id="central")
    svc.add_member("M1", "One", "GOLD", branch_id="central")
    svc.add_member("M2", "Two", "GOLD", branch_id="university")
    assert _code(svc.book, "M2", "I1", T(2036, 1, 15, 9), T(2036, 1, 15, 9)) == "INVALID_PERIOD"
    assert _code(svc.book, "M2", "I1", T(2036, 1, 15, 9), T(2036, 1, 16, 9)) == "WRONG_BRANCH"
    assert _code(svc.quote, "M2", "I1", T(2036, 1, 15, 9), T(2036, 1, 16, 9)) == "WRONG_BRANCH"
    svc.book("M1", "I1", T(2036, 1, 15, 9), T(2036, 1, 16, 9))
    n = len(svc.events())
    assert svc.item_branch("I1") == "central"
    assert len(svc.events()) == n
    assert _code(svc.item_branch, "NOPE") == "NOT_FOUND"


def test_unknown_branch_rejected_without_events():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    assert _code(svc.add_item, "I1", "camera", "1000.00", branch_id="nowhere") == "NOT_FOUND"
    assert _code(svc.add_member, "M1", "One", branch_id="nowhere") == "NOT_FOUND"
    assert svc.events() == []
    svc.add_item("I1", "camera", "1000.00")
    assert svc.item_branch("I1") == "airport"
