from datetime import datetime, timezone

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_member_at_limit_is_skipped_and_stays_queued():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_item("I2", "camera", "1000.00")
    svc.add_member("H", "Holder", "GOLD")
    svc.add_member("W", "Waiter")
    svc.add_member("V", "Second", "GOLD")
    hold = svc.book("H", "I1", T(2036, 1, 15, 9), T(2036, 1, 18, 9))
    svc.book("W", "I2", T(2036, 1, 20, 9), T(2036, 1, 21, 9))
    assert svc.join_waitlist("W", "I1", T(2036, 1, 16, 9), T(2036, 1, 17, 9)) == 1
    assert svc.join_waitlist("V", "I1", T(2036, 1, 16, 9), T(2036, 1, 17, 9)) == 2
    svc.cancel(hold)
    autos = [e for e in svc.events() if e.type == "BOOKED" and e.data["auto"]]
    assert [e.data["member_id"] for e in autos] == ["V"]
    types = [e.type for e in svc.events()]
    assert types[-3:] == ["CANCELLED", "BOOKED", "NOTIFICATION"]
