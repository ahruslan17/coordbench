"""R12-R15: limits, tier recalculation, suspensions, debt limit (+ edges)."""
import itertools
from datetime import timedelta
from decimal import Decimal as D

import pytest

from conftest import C, SEL
from oracle import (CAT, DAY, PROMO_PCT, T, book_pick, cur_tier, grace, make_debt, price, q2, raises_code,
                    refund_pct, setup_basic)

MIN = timedelta(minutes=1)
_late_item_no = itertools.count(1)


# ---------------------------------------------------------------- R12 limits

@pytest.mark.reqs("R12")
@pytest.mark.parametrize("tier", ["BRONZE", "SILVER", "GOLD"])
def test_r12_limit_per_tier(svc, tier):
    lim = C["limits"][tier]
    setup_basic(svc, n_items=lim + 1, tier=tier)
    for i in range(lim):
        svc.book("M1", f"I{i+1}", T(1), T(2))
    with raises_code("LIMIT_EXCEEDED"):
        svc.book("M1", f"I{lim+1}", T(1), T(2))


@pytest.mark.reqs("R12")
def test_r12_cancel_and_return_free_slots(svc, clock):
    lim = C["limits"]["BRONZE"]
    setup_basic(svc, n_items=lim + 2)
    ids = [svc.book("M1", f"I{i+1}", T(1), T(2)) for i in range(lim)]
    svc.cancel(ids[0])
    survivor = svc.book("M1", f"I{lim+1}", T(1), T(2))
    clock.set(T(1)); svc.pick_up(survivor); svc.return_item(survivor)
    svc.book("M1", f"I{lim+2}", T(3), T(4))
    assert svc.member_status("M1").active_bookings == lim


@pytest.mark.reqs("R12")
def test_r12_picked_up_counts(svc, clock):
    lim = C["limits"]["BRONZE"]
    setup_basic(svc, n_items=lim + 1)
    ids = [svc.book("M1", f"I{i+1}", T(1), T(2)) for i in range(lim)]
    clock.set(T(1)); svc.pick_up(ids[0])
    with raises_code("LIMIT_EXCEEDED"):
        svc.book("M1", f"I{lim+1}", T(3), T(4))


@pytest.mark.reqs("R12")
def test_r12_limit_checked_before_availability(svc):
    lim = C["limits"]["BRONZE"]
    setup_basic(svc, n_items=lim, n_members=1)
    for i in range(lim):
        svc.book("M1", f"I{i+1}", T(1), T(2))
    with raises_code("LIMIT_EXCEEDED"):
        svc.book("M1", "I1", T(1), T(2))          # also unavailable, but the limit is checked first


# ---------------------------------------------------------------- R13 tier recalculation

def _spend(svc, clock, member, amount_at_least, start_day=31, base="BRONZE"):
    """One long booking whose price is >= amount (a single booking avoids concurrent-limit effects)."""
    n = 1
    s = T(start_day)
    while price(CAT, s, s + n * DAY, tier=base) < amount_at_least:
        n += 1
    item = f"S{member}"
    svc.add_item(item, CAT, "100000.00")
    bid = svc.book(member, item, s, s + n * DAY)
    p = svc.booking(bid).price
    assert p >= amount_at_least
    return [bid], p


@pytest.mark.reqs("R13")
def test_r13_upgrade_to_silver(svc, clock):
    svc.add_member("M1", "m")
    _spend(svc, clock, "M1", D(C["tier_thr"]["SILVER"]))
    assert svc.member_status("M1").tier in ("SILVER", "GOLD")


@pytest.mark.reqs("R13")
def test_r13_upgrade_to_gold(svc, clock):
    svc.add_member("M1", "m")
    _spend(svc, clock, "M1", D(C["tier_thr"]["GOLD"]))
    assert svc.member_status("M1").tier == "GOLD"


@pytest.mark.reqs("R13")
def test_r13_below_threshold_stays_base(svc):
    setup_basic(svc)
    svc.book("M1", "I1", T(1), T(2))
    if svc.booking("B1").price < D(C["tier_thr"]["SILVER"]):
        assert svc.member_status("M1").tier == "BRONZE"


@pytest.mark.reqs("R13")
def test_r13_window_rolls_and_tier_drops(svc, clock):
    svc.add_member("M1", "m")
    _spend(svc, clock, "M1", D(C["tier_thr"]["GOLD"]))
    clock.set(T(0) + timedelta(days=C["tier_window_days"]) - MIN)
    assert svc.member_status("M1").tier == "GOLD"       # payment at T(0) is still inside (now - w, now]
    clock.set(T(0) + timedelta(days=C["tier_window_days"]))
    assert svc.member_status("M1").tier == "BRONZE"     # exactly w days old: outside the window


@pytest.mark.reqs("R13")
def test_r13_base_tier_is_floor(svc, clock):
    svc.add_member("M1", "m", "SILVER")
    assert svc.member_status("M1").tier == "SILVER"
    _spend(svc, clock, "M1", D(C["tier_thr"]["GOLD"]), base="SILVER")
    assert svc.member_status("M1").tier == "GOLD"
    clock.set(T(0) + timedelta(days=C["tier_window_days"] + 1))
    assert svc.member_status("M1").tier == "SILVER"


@pytest.mark.reqs("R13")
def test_r13_refunds_reduce_payments(svc, clock):
    svc.add_member("M1", "m")
    ids, total = _spend(svc, clock, "M1", D(C["tier_thr"]["SILVER"]))
    for b in ids:
        svc.cancel(b)                                     # notice >= 30 days: full refund (or the R11 level)
    if "R11" not in SEL or C["cancel"][0][1] == 100:
        assert svc.member_status("M1").tier == "BRONZE"


@pytest.mark.reqs("R13")
def test_r13_debt_payments_count(svc, clock):
    if not ({"R07", "R09"} & SEL):
        pytest.skip("no source of debt in this task")
    svc.add_item("D1", CAT, "100000.00")
    svc.add_member("M1", "m")
    make_debt(svc, clock, "M1", "D1", D(C["tier_thr"]["SILVER"]) + 1, T(1))
    now_debt = svc.member_status("M1").debt
    svc.pay_debt("M1", now_debt)
    assert svc.member_status("M1").tier in ("SILVER", "GOLD")


@pytest.mark.reqs("R04", "R13")
def test_edge_r04_r13_discount_uses_current_tier(svc, clock):
    svc.add_member("M1", "m")
    _spend(svc, clock, "M1", D(C["tier_thr"]["GOLD"]))
    svc.add_item("Q", CAT, "1000.00")
    assert svc.quote("M1", "Q", T(2), T(4)) == price(CAT, T(2), T(4), tier="GOLD")


@pytest.mark.reqs("R13", "R11")
def test_edge_r11_r13_partial_refund_counts(svc, clock):
    svc.add_member("M1", "m")
    ids, total = _spend(svc, clock, "M1", D(C["tier_thr"]["SILVER"]))
    # cancel the last booking with partial notice: only the refunded part is subtracted
    (h1, p1), (h2, p2) = C["cancel"]
    b = svc.booking(ids[-1])
    clock.set(b.start - timedelta(hours=h2))
    refund = svc.cancel(ids[-1])
    assert refund == q2(b.price * D(p2) / 100)
    paid = total - refund
    exp = "GOLD" if paid >= D(C["tier_thr"]["GOLD"]) else ("SILVER" if paid >= D(C["tier_thr"]["SILVER"]) else "BRONZE")
    # payments are dated T(0) and the cancel later; both inside the window if the window is long enough
    if (clock.t - T(0)) < timedelta(days=C["tier_window_days"]):
        assert svc.member_status("M1").tier == exp


# ---------------------------------------------------------------- R14 suspensions

def _late_returns(svc, clock, member, n, first_day=1, lateness_extra=DAY, base="BRONZE"):
    """n late returns of different items, each 3 days apart; returns time of the last return.
    `base` is the member's base tier, used for grace when R13 is not selected."""
    last = None
    for k in range(n):
        item = f"LATE{next(_late_item_no)}"
        svc.add_item(item, CAT, "100000.00")
        s = T(first_day + 3 * k)
        bid = book_pick(svc, clock, member, item, s, s + DAY)
        last = s + DAY + grace(cur_tier(svc, member, base)) + lateness_extra
        clock.set(last)
        svc.return_item(bid)
        debt = svc.member_status(member).debt
        if debt > 0:
            svc.pay_debt(member, debt)        # keep the debt limit out of the way
    return last


@pytest.mark.reqs("R14")
def test_r14_suspended_after_n_late_returns(svc, clock):
    svc.add_member("M1", "m")
    svc.add_item("X", CAT, "100.00")
    last = _late_returns(svc, clock, "M1", C["susp"]["n"])
    st = svc.member_status("M1")
    assert st.suspended_until == last + timedelta(days=C["susp"]["days"])
    with raises_code("MEMBER_SUSPENDED"):
        svc.book("M1", "X", last + DAY, last + 2 * DAY)
    assert "SUSPENDED" in [e.type for e in svc.events()]


@pytest.mark.reqs("R14")
def test_r14_suspension_ends(svc, clock):
    svc.add_member("M1", "m")
    svc.add_item("X", CAT, "100.00")
    last = _late_returns(svc, clock, "M1", C["susp"]["n"])
    clock.set(last + timedelta(days=C["susp"]["days"]))
    assert svc.member_status("M1").suspended_until is None
    svc.book("M1", "X", clock.t + DAY, clock.t + 2 * DAY)


@pytest.mark.reqs("R14")
def test_r14_fewer_late_returns_no_suspension(svc, clock):
    svc.add_member("M1", "m")
    svc.add_item("X", CAT, "100.00")
    last = _late_returns(svc, clock, "M1", C["susp"]["n"] - 1)
    assert svc.member_status("M1").suspended_until is None
    svc.book("M1", "X", last + DAY, last + 2 * DAY)


@pytest.mark.reqs("R14")
def test_r14_late_returns_outside_window(svc, clock):
    n, w = C["susp"]["n"], C["susp"]["window_days"]
    svc.add_member("M1", "m")
    _late_returns(svc, clock, "M1", n - 1, first_day=1)
    _late_returns(svc, clock, "M1", 1, first_day=1 + w + 10)   # far outside the window of the first ones
    assert svc.member_status("M1").suspended_until is None


@pytest.mark.reqs("R14")
def test_r14_on_time_returns_do_not_count(svc, clock):
    svc.add_member("M1", "m")
    _late_returns(svc, clock, "M1", C["susp"]["n"] + 1, lateness_extra=-timedelta(hours=1) - grace("BRONZE"))
    assert svc.member_status("M1").suspended_until is None


@pytest.mark.reqs("R14")
def test_r14_existing_bookings_not_affected(svc, clock):
    svc.add_member("M1", "m", "GOLD")
    svc.add_item("F", CAT, "100.00")
    future = svc.book("M1", "F", T(200), T(201))
    last = _late_returns(svc, clock, "M1", C["susp"]["n"], base="GOLD")
    assert svc.member_status("M1").suspended_until is not None
    assert svc.booking(future).status == "BOOKED"


@pytest.mark.reqs("R14")
def test_r14_returns_before_previous_suspension_end_do_not_count_again(svc, clock):
    n = C["susp"]["n"]
    svc.add_member("M1", "m", "GOLD")
    last = _late_returns(svc, clock, "M1", n, base="GOLD")
    until = svc.member_status("M1").suspended_until
    clock.set(until)
    # one more late return right after the suspension: the old ones must not be reused
    svc.add_item("Z", CAT, "100000.00")
    bid = book_pick(svc, clock, "M1", "Z", until + DAY, until + 2 * DAY)
    clock.set(until + 2 * DAY + grace(cur_tier(svc, "M1", "GOLD")) + DAY)
    svc.return_item(bid)
    if n > 1:
        assert svc.member_status("M1").suspended_until is None


@pytest.mark.reqs("R08", "R14")
def test_edge_r08_r14_return_within_grace_not_late(svc, clock):
    svc.add_member("M1", "m", "GOLD")
    g = timedelta(hours=C["grace_h"]["GOLD"])
    _late_returns(svc, clock, "M1", C["susp"]["n"] + 1, lateness_extra=timedelta(0), base="GOLD")   # exactly end + grace
    assert svc.member_status("M1").suspended_until is None


# ---------------------------------------------------------------- R15 debt limit

@pytest.mark.reqs("R15")
def test_r15_debt_above_limit_blocks(svc, clock):
    svc.add_member("M1", "m", "GOLD")
    svc.add_item("D1", CAT, "100000.00"); svc.add_item("X", CAT, "100.00")
    t = make_debt(svc, clock, "M1", "D1", D(C["debt_limit"]), T(1), base="GOLD")
    with raises_code("DEBT_LIMIT"):
        svc.book("M1", "X", t + DAY, t + 2 * DAY)


@pytest.mark.reqs("R15")
def test_r15_paying_down_unblocks(svc, clock):
    svc.add_member("M1", "m", "GOLD")
    svc.add_item("D1", CAT, "100000.00"); svc.add_item("X", CAT, "100.00")
    t = make_debt(svc, clock, "M1", "D1", D(C["debt_limit"]), T(1), base="GOLD")
    debt = svc.member_status("M1").debt
    svc.pay_debt("M1", debt - D(C["debt_limit"]))      # exactly at the limit: allowed
    svc.book("M1", "X", t + DAY, t + 2 * DAY)


@pytest.mark.reqs("R15", "R22")
def test_edge_r15_r22_shortfall_debt_blocks(svc, clock):
    svc.add_member("M1", "m", "GOLD")
    svc.add_item("D1", CAT, "100000.00"); svc.add_item("X", CAT, "100.00")
    t = make_debt(svc, clock, "M1", "D1", D(C["debt_limit"]), T(1), base="GOLD")
    st_debt = svc.member_status("M1").debt
    assert st_debt > D(C["debt_limit"])
    with raises_code("DEBT_LIMIT"):
        svc.quote("M1", "X", t + DAY, t + 2 * DAY)
