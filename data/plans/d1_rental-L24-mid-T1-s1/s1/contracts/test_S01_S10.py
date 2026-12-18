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


def test_bronze_limit_one_no_events_no_id_consumed():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    for i in ("I1", "I2", "I3"):
        svc.add_item(i, "camera", "1000.00")
    svc.add_member("M1", "One")
    svc.add_member("M2", "Two")
    assert svc.book("M1", "I1", T(2036, 1, 15, 9), T(2036, 1, 16, 9)) == "B1"
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", "I2", T(2036, 1, 15, 9), T(2036, 1, 16, 9))
    assert ei.value.code == "LIMIT_EXCEEDED"
    with pytest.raises(rental.DomainError) as ei:
        svc.quote("M1", "I2", T(2036, 1, 15, 9), T(2036, 1, 16, 9))
    assert ei.value.code == "LIMIT_EXCEEDED"
    assert len(svc.events()) == n
    assert svc.book("M2", "I3", T(2036, 1, 15, 9), T(2036, 1, 16, 9)) == "B2"
    assert svc.member_status("M1").active_bookings == 1


def test_limit_checked_before_availability():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    svc.book("M1", "I1", T(2036, 1, 15, 9), T(2036, 1, 16, 9))
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", "I1", T(2036, 1, 15, 9), T(2036, 1, 16, 9))
    assert ei.value.code == "LIMIT_EXCEEDED"
