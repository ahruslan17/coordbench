"""Boundary tests s01_s12: overdue report over the core booking state."""
from datetime import datetime, timezone

import pytest

import rental


def T(y, mo, d, h=9, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return Clock(T(2034, 9, 18))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def test_strict_end_and_sorting(svc, clock):
    for i in (3, 4, 5):
        svc.add_item(f"I{i}", "tent", "1000.00")
        svc.add_member(f"M{i}", f"M{i}")
    b3 = svc.book("M3", "I3", T(2034, 9, 19), T(2034, 9, 21))
    b4 = svc.book("M4", "I4", T(2034, 9, 19), T(2034, 9, 20))
    b5 = svc.book("M5", "I5", T(2034, 9, 19), T(2034, 9, 20))
    clock.set(T(2034, 9, 19))
    for b in (b5, b3, b4):
        svc.pick_up(b)
    clock.set(T(2034, 9, 20))
    assert svc.report("overdue", None) == []
    clock.set(T(2034, 9, 21, 9, 1))
    n = len(svc.events())
    assert svc.report("overdue", None) == [b4, b5, b3]
    assert len(svc.events()) == n
    svc.return_item(b4)
    assert svc.report("overdue", None) == [b5, b3]


def test_numeric_id_order_and_only_picked_up(svc, clock):
    svc.add_member("M1", "One")
    ids = []
    for i in range(1, 11):
        svc.add_item(f"I{i}", "kayak", "1000.00")
        ids.append(svc.book("M1", f"I{i}", T(2034, 9, 19), T(2034, 9, 20)))
    assert ids[1] == "B2" and ids[9] == "B10"
    svc.cancel(ids[0])
    clock.set(T(2034, 9, 19))
    svc.pick_up("B10")
    svc.pick_up("B2")
    clock.set(T(2034, 9, 20, 9, 1))
    assert svc.report("overdue", None) == ["B2", "B10"]


def test_unknown_report_kind(svc):
    with pytest.raises(rental.DomainError) as ei:
        svc.report("nonsense", None)
    assert ei.value.code == "INVALID_ARGUMENT"
