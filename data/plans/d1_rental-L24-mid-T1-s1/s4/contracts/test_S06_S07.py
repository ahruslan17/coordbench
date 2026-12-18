from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental
from rental import pricing


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


@pytest.mark.parametrize("days,fee", [(0, "0.00"), (1, "10.50"), (2, "21.00"), (3, "39.50"), (7, "113.50"), (8, "136.00"), (9, "158.50")])
def test_marginal_brackets(days, fee):
    assert pricing.late_fee(days) == Decimal(fee)


@pytest.mark.parametrize("ret,fee", [(T(2036, 3, 4, 13, 0), None), (T(2036, 3, 4, 13, 1), "10.50")])
def test_return_charges_use_late_days(ret, fee):
    c = Clock(T(2036, 3, 1, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "SILVER")
    bid = svc.book("M1", "I1", T(2036, 3, 3, 9), T(2036, 3, 4, 9))
    c.t = T(2036, 3, 3, 9)
    svc.pick_up(bid)
    c.t = ret
    st = svc.return_item(bid)
    if fee is None:
        assert "late_fee" not in st.charges
    else:
        assert st.charges["late_fee"] == Decimal(fee)
