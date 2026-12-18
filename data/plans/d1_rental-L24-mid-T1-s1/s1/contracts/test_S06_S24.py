from datetime import datetime, timezone

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_overdue_after_grace_sorted_by_end_then_numeric_id():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    for i in range(1, 12):
        svc.add_item(f"I{i}", "camera", "1000.00")
    svc.add_member("M", "Many", "GOLD")
    svc.add_member("B", "Bronze")
    out = [svc.book("M", "I1", T(2036, 1, 14, 9), T(2036, 1, 16, 9))]
    for k in range(2, 9):
        svc.add_member(f"X{k}", "filler", "GOLD")
        svc.book(f"X{k}", f"I{k}", T(2036, 3, 1, 9), T(2036, 3, 2, 9))
    out.append(svc.book("M", "I9", T(2036, 1, 14, 9), T(2036, 1, 15, 9)))
    out.append(svc.book("M", "I10", T(2036, 1, 14, 9), T(2036, 1, 15, 9)))
    out.append(svc.book("B", "I11", T(2036, 1, 14, 9), T(2036, 1, 15, 9)))
    assert out == ["B1", "B9", "B10", "B11"]
    c.t = T(2036, 1, 14, 9)
    for b in out:
        svc.pick_up(b)
    c.t = T(2036, 1, 15, 17)
    n = len(svc.events())
    assert svc.report("overdue", None) == ["B11"]
    c.t = T(2036, 1, 15, 17, 1)
    assert svc.report("overdue", None) == ["B9", "B10", "B11"]
    c.t = T(2036, 1, 16, 17, 1)
    assert svc.report("overdue", None) == ["B9", "B10", "B11", "B1"]
    assert len(svc.events()) == n
