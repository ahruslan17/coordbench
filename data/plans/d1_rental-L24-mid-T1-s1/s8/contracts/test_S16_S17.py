from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def _picked(svc, c):
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("U1", "Uni", "GOLD", branch_id="university")
    bid = svc.book("M1", "I1", T(2036, 1, 14, 9), T(2036, 1, 15, 9))
    c.t = T(2036, 1, 14, 9)
    svc.pick_up(bid)
    c.t = T(2036, 1, 15, 5)
    return bid


def test_return_elsewhere_moves_item_and_changes_who_can_book():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    bid = _picked(svc, c)
    st = svc.return_item(bid, branch_id="university")
    assert st.charges == {"branch_fee": Decimal("12.50")}
    assert st.deposit_refund == Decimal("67.50")
    assert svc.item_branch("I1") == "university"
    with pytest.raises(rental.DomainError) as ei:
        svc.book("M1", "I1", T(2036, 1, 20, 9), T(2036, 1, 21, 9))
    assert ei.value.code == "WRONG_BRANCH"
    svc.book("U1", "I1", T(2036, 1, 20, 9), T(2036, 1, 21, 9))


def test_unknown_return_branch_not_found_and_no_events():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    bid = _picked(svc, c)
    n = len(svc.events())
    with pytest.raises(rental.DomainError) as ei:
        svc.return_item(bid, branch_id="nowhere")
    assert ei.value.code == "NOT_FOUND"
    assert len(svc.events()) == n
    st = svc.return_item(bid)
    assert "branch_fee" not in st.charges
    assert svc.item_branch("I1") == "airport"
