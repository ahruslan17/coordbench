"""R06-R11, R22: deposits, late fees, grace, damage, fee cap, cancellation refunds, settlement with deposit."""
from datetime import timedelta
from decimal import Decimal as D

import pytest

from conftest import C, SEL
from oracle import (CAT, DAY, T, book_pick, cur_tier, damage_fee, deposit, expected_charges, grace, late_days,
                    late_fee_for_days, price, q2, raises_code, refund_pct, settle, setup_basic)

MIN = timedelta(minutes=1)


def _late_return(svc, clock, lateness, tier="BRONZE", value="100000.00", damaged=False, cat=CAT):
    svc.add_item("I1", cat, value)
    svc.add_member("M1", "m", tier)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    t = cur_tier(svc, "M1", tier)
    clock.set(T(2) + lateness)
    st = svc.return_item(bid, damaged=True) if damaged else svc.return_item(bid)
    return st, t


def _check(st, value, lateness, tier, damaged=False, cat=CAT):
    exp = expected_charges(value, lateness, tier, damaged)
    assert st.charges == exp
    ref, debt = settle(cat, exp)
    assert st.deposit_refund == ref
    assert st.debt_added == debt


# ---------------------------------------------------------------- R06 deposits

@pytest.mark.reqs("R06")
def test_r06_deposit_returned(svc, clock):
    st, t = _late_return(svc, clock, timedelta(hours=-3))
    assert st.deposit_refund == deposit(CAT)
    assert st.debt_added == D("0.00")


@pytest.mark.reqs("R06")
@pytest.mark.parametrize("ci", [1, 2])
def test_r06_deposit_per_category(svc, clock, ci):
    cat = C["categories"][ci]["name"]
    st, t = _late_return(svc, clock, timedelta(hours=-1), cat=cat)
    assert st.deposit_refund == deposit(cat)


@pytest.mark.reqs("R06")
def test_r06_cancel_has_no_deposit(svc):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(10), T(11))
    assert svc.cancel(bid) == q2(price(CAT, T(10), T(11)) * refund_pct(T(10) - T(0)) / 100)


# ---------------------------------------------------------------- R07 late fees

@pytest.mark.reqs("R07")
def test_r07_on_time_no_fee(svc, clock):
    st, t = _late_return(svc, clock, timedelta(0))           # exactly at end: not late
    assert "late_fee" not in st.charges


@pytest.mark.reqs("R07")
@pytest.mark.parametrize("extra_days", [0, 1])
def test_r07_first_late_day(svc, clock, extra_days):
    tier = "BRONZE"
    lateness = grace(tier) + extra_days * DAY + MIN
    st, t = _late_return(svc, clock, lateness, tier)
    assert late_days(lateness, t) == extra_days + 1
    _check(st, "100000.00", lateness, t)


@pytest.mark.reqs("R07")
def test_r07_brackets(svc, clock):
    b1, b2 = C["late_brackets"]
    n = b2 + 2
    lateness = grace("BRONZE") + (n - 1) * DAY + timedelta(hours=5)
    st, t = _late_return(svc, clock, lateness)
    p1, p2, p3 = (D(x) for x in C["late_prices"])
    assert late_fee_for_days(n) == b1 * p1 + (b2 - b1) * p2 + (n - b2) * p3
    _check(st, "100000.00", lateness, t)


@pytest.mark.reqs("R07")
def test_r07_fee_becomes_debt(svc, clock):
    lateness = grace("BRONZE") + 3 * DAY
    st, t = _late_return(svc, clock, lateness)
    assert svc.member_status("M1").debt == st.debt_added
    if st.debt_added > 0:
        rem = svc.pay_debt("M1", st.debt_added)
        assert rem == D("0.00") and svc.member_status("M1").debt == D("0.00")


@pytest.mark.reqs("R07")
def test_r07_partial_pay_debt(svc, clock):
    lateness = grace("BRONZE") + 40 * DAY
    st, t = _late_return(svc, clock, lateness)
    debt = svc.member_status("M1").debt
    assert debt == st.debt_added
    if debt >= D("2.00"):
        assert svc.pay_debt("M1", "1.00") == debt - D("1.00")
        with raises_code("INVALID_ARGUMENT"):
            svc.pay_debt("M1", str(debt))          # more than remaining


# ---------------------------------------------------------------- R08 grace

@pytest.mark.reqs("R08")
@pytest.mark.parametrize("tier", ["SILVER", "GOLD"])
def test_r08_within_grace(svc, clock, tier):
    lateness = timedelta(hours=C["grace_h"][tier])
    st, t = _late_return(svc, clock, lateness, tier)
    assert "late_fee" not in st.charges


@pytest.mark.reqs("R08")
@pytest.mark.parametrize("tier", ["BRONZE", "SILVER", "GOLD"])
def test_r08_one_minute_after_grace(svc, clock, tier):
    lateness = timedelta(hours=C["grace_h"][tier]) + MIN
    st, t = _late_return(svc, clock, lateness, tier)
    _check(st, "100000.00", lateness, t)


@pytest.mark.reqs("R08")
def test_r08_lateness_counted_from_end_plus_grace(svc, clock):
    tier = "GOLD"
    g = timedelta(hours=C["grace_h"][tier])
    lateness = g + DAY + MIN                           # 1 day + 1 min after grace -> 2 late days
    st, t = _late_return(svc, clock, lateness, tier)
    _check(st, "100000.00", lateness, t)


# ---------------------------------------------------------------- R09 damage

@pytest.mark.reqs("R09")
def test_r09_damage_fee_and_repair(svc, clock):
    st, t = _late_return(svc, clock, timedelta(hours=-2), value="840.00", damaged=True)
    assert st.charges.get("damage_fee") == expected_charges("840.00", timedelta(hours=-2), t, True).get("damage_fee")
    _check(st, "840.00", timedelta(hours=-2), t, damaged=True)
    assert svc.item_status("I1") == "REPAIR"


@pytest.mark.reqs("R09")
def test_r09_repair_blocks_booking_until_completed(svc, clock):
    _late_return(svc, clock, timedelta(hours=-2), value="840.00", damaged=True)
    svc.add_member("M2", "x")
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book("M2", "I1", T(30), T(31))
    svc.complete_repair("I1")
    assert svc.item_status("I1") == "AVAILABLE"
    svc.book("M2", "I1", T(30), T(31))
    with raises_code("INVALID_STATE"):
        svc.complete_repair("I1")
    with raises_code("NOT_FOUND"):
        svc.complete_repair("nope")


@pytest.mark.reqs("R09")
def test_r09_existing_booking_cannot_be_picked_up_during_repair(svc, clock):
    svc.add_item("I1", CAT, "500.00")
    svc.add_member("M1", "a"); svc.add_member("M2", "b")
    b1 = svc.book("M1", "I1", T(1), T(2))
    b2 = svc.book("M2", "I1", T(4), T(5))
    clock.set(T(1)); svc.pick_up(b1)
    clock.set(T(1, hours=20)); svc.return_item(b1, damaged=True)
    clock.set(T(4))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.pick_up(b2)
    assert svc.booking(b2).status == "BOOKED"
    svc.complete_repair("I1")
    svc.pick_up(b2)


@pytest.mark.reqs("R09")
def test_r09_undamaged_return_has_no_damage_fee(svc, clock):
    st, t = _late_return(svc, clock, timedelta(hours=-2), value="840.00")
    assert "damage_fee" not in st.charges
    assert svc.item_status("I1") == "AVAILABLE"


# ---------------------------------------------------------------- R10 fee cap

@pytest.mark.reqs("R10", "R07")
def test_r10_late_fee_capped_by_value(svc, clock):
    value = str(late_fee_for_days(2))                 # value smaller than a long late fee
    lateness = grace("BRONZE") + 9 * DAY
    st, t = _late_return(svc, clock, lateness, value=value)
    assert sum(st.charges.values(), D(0)) == D(value)
    _check(st, value, lateness, t)


@pytest.mark.reqs("R10", "R09")
def test_r10_damage_below_value_not_capped(svc, clock):
    st, t = _late_return(svc, clock, timedelta(hours=-1), value="300.00", damaged=True)
    assert st.charges["damage_fee"] == damage_fee(D("300.00"))


@pytest.mark.reqs("R07", "R09", "R10")
def test_edge_r07_r09_r10_late_reduced_first(svc, clock):
    value = "120.00"
    lateness = grace("BRONZE") + 30 * DAY
    st, t = _late_return(svc, clock, lateness, value=value, damaged=True)
    assert sum(st.charges.values(), D(0)) == D(value)
    assert st.charges["damage_fee"] == damage_fee(D(value))       # damage kept, late fee reduced
    _check(st, value, lateness, t, damaged=True)


@pytest.mark.reqs("R07", "R08", "R10")
def test_edge_r07_r08_r10(svc, clock):
    value = str(late_fee_for_days(1))
    lateness = timedelta(hours=C["grace_h"]["SILVER"]) + 5 * DAY
    st, t = _late_return(svc, clock, lateness, tier="SILVER", value=value)
    _check(st, value, lateness, t)


# ---------------------------------------------------------------- R11 cancellation refunds

def _cancel_with_notice(svc, clock, notice, n_days=2):
    setup_basic(svc)
    start = T(10)
    bid = svc.book("M1", "I1", start, start + n_days * DAY)
    p = svc.booking(bid).price
    clock.set(start - notice)
    return svc.cancel(bid), p


@pytest.mark.reqs("R11")
@pytest.mark.parametrize("which", ["full", "partial", "none"])
def test_r11_refund_levels(svc, clock, which):
    (h1, p1), (h2, p2) = C["cancel"]
    notice = {"full": timedelta(hours=h1 + 5), "partial": timedelta(hours=h2 + 1), "none": timedelta(hours=h2 - 1)}[which]
    refund, p = _cancel_with_notice(svc, clock, notice)
    assert refund == q2(p * refund_pct(notice) / 100)


@pytest.mark.reqs("R11")
@pytest.mark.parametrize("i", [0, 1])
def test_r11_threshold_is_inclusive(svc, clock, i):
    h, pct = C["cancel"][i]
    refund, p = _cancel_with_notice(svc, clock, timedelta(hours=h))
    assert refund == q2(p * D(pct) / 100)


@pytest.mark.reqs("R11")
def test_r11_rounding_half_even(svc, clock):
    refund, p = _cancel_with_notice(svc, clock, timedelta(hours=C["cancel"][1][0]), n_days=3)
    assert refund == q2(p * D(C["cancel"][1][1]) / 100)


# ---------------------------------------------------------------- R22 settlement with deposit

@pytest.mark.reqs("R22", "R07")
def test_r22_deposit_covers_small_fee(svc, clock):
    lateness = grace("BRONZE") + MIN
    st, t = _late_return(svc, clock, lateness)
    fee = st.charges.get("late_fee", D(0))
    dep = deposit(CAT)
    assert st.deposit_refund == q2(max(D(0), dep - fee))
    assert st.debt_added == q2(max(D(0), fee - dep))


@pytest.mark.reqs("R22", "R07")
def test_r22_shortfall_becomes_debt(svc, clock):
    from oracle import days_for_late_fee_over
    n = days_for_late_fee_over(deposit(CAT) + 10)
    lateness = grace("BRONZE") + (n - 1) * DAY + MIN
    st, t = _late_return(svc, clock, lateness)
    _check(st, "100000.00", lateness, t)
    assert st.deposit_refund == D("0.00")
    assert svc.member_status("M1").debt == st.debt_added > 0


@pytest.mark.reqs("R22", "R09")
def test_edge_r06_r09_r22_damage_against_deposit(svc, clock):
    st, t = _late_return(svc, clock, timedelta(hours=-1), value="5000.00", damaged=True)
    _check(st, "5000.00", timedelta(hours=-1), t, damaged=True)


@pytest.mark.reqs("R07", "R14")
def test_edge_r07_r14_fee_and_lateness_on_same_return(svc, clock):
    # the return that is late both charges a fee and counts as a late return
    st, t = _late_return(svc, clock, grace("BRONZE") + DAY)
    assert "late_fee" in st.charges
