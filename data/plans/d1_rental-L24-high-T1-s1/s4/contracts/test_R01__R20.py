"""Boundary tests R01 -> R20 (revenue report aggregated from the money ledger)."""
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import rental  # noqa: E402


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


class FakeClock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def set(self, t):
        self.t = t


@pytest.fixture
def clock():
    return FakeClock(T(2036, 2, 17, 9, 0))


@pytest.fixture
def svc(clock):
    return rental.RentalService(clock)


def err(fn, *a, **kw):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a, **kw)
    return ei.value.code


def is_money(x):
    return isinstance(x, Decimal) and x.as_tuple().exponent == -2


def test_revenue_by_category_includes_idle_categories(svc):
    svc.add_item("A", "camera", "100000.00")
    svc.add_item("B", "lens", "100000.00")
    svc.add_item("D", "drone", "100000.00")
    svc.add_member("M1", "One")
    svc.add_member("M2", "Two")
    svc.book("M1", "A", T(2036, 2, 18, 9, 0), T(2036, 2, 20, 9, 0))
    svc.book("M2", "B", T(2036, 2, 18, 9, 0), T(2036, 2, 19, 9, 0))
    rep = svc.report("revenue", (2036, 2))
    assert rep == {"camera": Decimal("34.80"), "lens": Decimal("59.35"), "drone": Decimal("0.00")}
    assert all(is_money(v) for v in rep.values())


def test_refund_counts_in_refund_month(svc, clock):
    svc.add_item("A", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "A", T(2036, 5, 7, 9, 0), T(2036, 5, 8, 9, 0))
    clock.set(T(2036, 3, 12, 9, 0))
    assert svc.cancel(bid) == Decimal("21.75")
    assert svc.report("revenue", (2036, 2)) == {"camera": Decimal("21.75")}
    assert svc.report("revenue", (2036, 3)) == {"camera": Decimal("-21.75")}


def test_charges_at_return_time_deposit_excluded(svc, clock):
    svc.add_item("A", "camera", "100000.00")
    svc.add_member("M1", "One")
    bid = svc.book("M1", "A", T(2036, 2, 26, 9, 0), T(2036, 2, 27, 9, 0))
    clock.set(T(2036, 2, 26, 9, 0))
    svc.pick_up(bid)
    clock.set(T(2036, 3, 1, 9, 0))   # 3 late days (2036 is a leap year)
    st = svc.return_item(bid)
    assert st.charges == {"late_fee": Decimal("31.50")}
    assert svc.report("revenue", (2036, 2)) == {"camera": Decimal("17.40")}
    assert svc.report("revenue", (2036, 3)) == {"camera": Decimal("31.50")}


def test_reschedule_differences(svc, clock):
    svc.add_item("A", "camera", "100000.00")
    svc.add_member("G", "Gold", "GOLD")
    bid = svc.book("G", "A", T(2036, 2, 19, 9, 0), T(2036, 2, 20, 9, 0))
    svc.reschedule(bid, T(2036, 2, 22, 9, 0), T(2036, 2, 26, 9, 0))   # +52.06
    assert svc.report("revenue", (2036, 2)) == {"camera": Decimal("67.37")}
    clock.set(T(2036, 3, 3, 9, 0))
    assert svc.reschedule(bid, T(2036, 3, 10, 9, 0), T(2036, 3, 11, 9, 0)) == Decimal("-52.06")
    assert svc.report("revenue", (2036, 3)) == {"camera": Decimal("-52.06")}


def test_invalid_arguments(svc):
    svc.add_item("A", "camera", "100000.00")
    assert svc.report("revenue", (2036, 1)) == {"camera": Decimal("0.00")}
    assert err(svc.report, "revenue", (2036, 13)) == "INVALID_ARGUMENT"
    assert err(svc.report, "revenue", (2036,)) == "INVALID_ARGUMENT"
    assert err(svc.report, "revenue", "2036-02") == "INVALID_ARGUMENT"
    assert err(svc.report, "nope", None) == "INVALID_ARGUMENT"
    assert err(svc.report, 5, None) == "INVALID_ARGUMENT"
