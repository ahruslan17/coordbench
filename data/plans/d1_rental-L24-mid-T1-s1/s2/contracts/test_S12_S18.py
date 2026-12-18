from datetime import datetime, timezone

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_suspended_member_is_skipped_via_hook():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("H", "Holder", "GOLD")
    svc.add_member("S", "Suspended", "GOLD")
    svc.add_member("V", "Valid", "GOLD")
    hold = svc.book("H", "I1", T(2036, 1, 15, 9), T(2036, 1, 18, 9))
    svc.join_waitlist("S", "I1", T(2036, 1, 16, 9), T(2036, 1, 17, 9))
    svc.join_waitlist("V", "I1", T(2036, 1, 16, 9), T(2036, 1, 17, 9))
    original = svc._is_suspended
    svc._is_suspended = lambda member_id, now: member_id == "S" or original(member_id, now)
    svc.cancel(hold)
    autos = [e.data["member_id"] for e in svc.events() if e.type == "BOOKED" and e.data["auto"]]
    assert autos == ["V"]
