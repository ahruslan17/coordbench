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


def _scenario(kinds):
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("H", "Holder", "GOLD")
    svc.add_member("W", "Waiter", "GOLD")
    hold = svc.book("H", "I1", T(2036, 1, 15, 9), T(2036, 1, 17, 9))
    if kinds is not None:
        svc.set_notifications("W", kinds)
        assert svc.events()[-1].type == "NOTIFICATIONS_SET"
        assert svc.events()[-1].data == {"member_id": "W", "kinds": sorted(kinds)}
    svc.join_waitlist("W", "I1", T(2036, 1, 16, 9), T(2036, 1, 17, 9))
    svc.cancel(hold)
    return svc


def test_default_and_enabled_notify():
    for kinds in (None, {"waitlist"}):
        svc = _scenario(kinds)
        notes = [e for e in svc.events() if e.type == "NOTIFICATION"]
        assert len(notes) == 1 and notes[0].data["kind"] == "waitlist" and notes[0].data["member_id"] == "W"


def test_disabled_notification_still_books():
    svc = _scenario(set())
    assert [e.data["member_id"] for e in svc.events() if e.type == "BOOKED" and e.data["auto"]] == ["W"]
    assert not [e for e in svc.events() if e.type == "NOTIFICATION"]


def test_errors_record_nothing():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_member("M1", "One")
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.set_notifications("M1", {"carrier_pigeon"})
    assert ei.value.code == "INVALID_ARGUMENT"
    with pytest.raises(rental.DomainError) as ei:
        svc.set_notifications("X", set())
    assert ei.value.code == "NOT_FOUND"
    assert len(svc.events()) == n
