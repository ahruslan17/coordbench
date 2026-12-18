from datetime import datetime, timezone

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_other_branch_member_skipped():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00", branch_id="central")
    svc.add_member("H", "Holder", "GOLD", branch_id="central")
    svc.add_member("A", "Airport", "GOLD")
    svc.add_member("C", "Central", "GOLD", branch_id="central")
    hold = svc.book("H", "I1", T(2036, 1, 15, 9), T(2036, 1, 18, 9))
    assert svc.join_waitlist("A", "I1", T(2036, 1, 16, 9), T(2036, 1, 17, 9)) == 1
    assert svc.join_waitlist("C", "I1", T(2036, 1, 16, 9), T(2036, 1, 17, 9)) == 2
    svc.cancel(hold)
    autos = [e.data["member_id"] for e in svc.events() if e.type == "BOOKED" and e.data["auto"]]
    assert autos == ["C"]


def test_waitlist_uses_branch_after_return_move():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("H", "Holder", "GOLD")
    svc.add_member("U", "Uni", "GOLD", branch_id="university")
    hold = svc.book("H", "I1", T(2036, 1, 14, 9), T(2036, 1, 16, 9))
    assert svc.join_waitlist("U", "I1", T(2036, 1, 16, 10), T(2036, 1, 17, 10)) == 1
    c.t = T(2036, 1, 14, 9)
    svc.pick_up(hold)
    c.t = T(2036, 1, 15, 9)
    svc.return_item(hold, branch_id="university")
    autos = [e.data["member_id"] for e in svc.events() if e.type == "BOOKED" and e.data["auto"]]
    assert autos == ["U"]
