"""Boundary R11 -> R19: top_members sums the payments ledger in [from_, to)."""
from datetime import datetime, timezone
from decimal import Decimal

import rental


def U(*a):
    return datetime(*a, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


WIN = (U(2033, 2, 11, 9), U(2033, 2, 12, 9))


def test_ranking_and_ties():
    s = rental.RentalService(Clock(U(2033, 2, 11, 9)))
    ends = {0: 14, 1: 15, 2: 16, 3: 14, 4: 15}
    for i, end_day in ends.items():
        s.add_item(f"I{i}", "city_bike", "100000.00")
        s.add_member(f"M{i}", f"Member {i}", "GOLD")
        s.book(f"M{i}", f"I{i}", U(2033, 2, 13, 9), U(2033, 2, end_day, 9))
    rep = s.report("top_members", WIN)
    assert rep == [("M2", Decimal("29.88")), ("M1", Decimal("20.55")), ("M4", Decimal("20.55"))]
    assert all(a.as_tuple().exponent == -2 for _, a in rep)


def test_refund_subtracted_and_half_open_window():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_item("I0", "city_bike", "100000.00")
    s.add_member("M0", "Zero", "GOLD")
    s.add_member("M1", "One", "GOLD")
    bid = s.book("M1", "I0", U(2033, 2, 13, 9), U(2033, 2, 14, 9))  # 11.22
    assert s.report("top_members", WIN) == [("M1", Decimal("11.22"))]
    assert s.cancel(bid) == Decimal("5.61")  # notice 48h -> 50%
    assert s.report("top_members", WIN) == [("M1", Decimal("5.61"))]
    assert s.report("top_members", (U(2033, 2, 11, 8), U(2033, 2, 11, 9))) == []
