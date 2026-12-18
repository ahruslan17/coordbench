"""R21, R23-R32: invoices, credit notes, reports, reminders, notification settings, branches (+ edges)."""
from datetime import timedelta
from decimal import Decimal as D

import pytest

from conftest import C, SEL
from oracle import (BRANCH0, CAT, CAT2, DAY, H, PROMO_PCT, T, book_pick, cur_tier, deposit, expected_charges, grace,
                    price, price_lines, q2, raises_code, refund_pct, settle, setup_basic)

MIN = timedelta(minutes=1)
ORDER = ["rental", "weekend_surcharge", "duration_discount", "promo_discount", "tier_discount"]


# ---------------------------------------------------------------- R21 invoices

@pytest.mark.reqs("R21")
def test_r21_invoice_lines_match_price(svc):
    setup_basic(svc, tier="SILVER")
    bid = svc.book("M1", "I1", T(1), T(9))
    inv = svc.invoice(bid)
    exp = price_lines(CAT, T(1), T(9), tier="SILVER")
    assert [(l.kind, l.amount) for l in inv.lines] == [(k, exp[k]) for k in ORDER if k in exp]
    assert inv.total == svc.booking(bid).price == sum(exp.values(), D(0))


@pytest.mark.reqs("R21")
def test_r21_unknown(svc):
    with raises_code("NOT_FOUND"):
        svc.invoice("B1")


@pytest.mark.reqs("R21", "R07")
def test_edge_r07_r21_late_fee_on_invoice(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    lateness = grace(cur_tier(svc, "M1")) + 2 * DAY
    clock.set(T(2) + lateness)
    st = svc.return_item(bid)
    inv = svc.invoice(bid)
    assert inv.lines[-1].kind == "late_fee" and inv.lines[-1].amount == st.charges["late_fee"]
    assert inv.total == svc.booking(bid).price + st.charges["late_fee"]


@pytest.mark.reqs("R21", "R09")
def test_edge_r09_r21_damage_on_invoice(svc, clock):
    svc.add_item("I1", CAT, "640.00"); svc.add_member("M1", "m")
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(1, hours=20))
    st = svc.return_item(bid, damaged=True)
    kinds = [l.kind for l in svc.invoice(bid).lines]
    assert kinds[-1] == "damage_fee"


@pytest.mark.reqs("R21", "R05")
def test_edge_r05_r21_promo_line(svc):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(1), T(2), promo_code=PROMO_PCT)
    kinds = [l.kind for l in svc.invoice(bid).lines]
    assert "promo_discount" in kinds


@pytest.mark.reqs("R21", "R06")
def test_r21_deposit_not_a_line(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(1, hours=12)); svc.return_item(bid)
    assert all("deposit" not in l.kind for l in svc.invoice(bid).lines)


# ---------------------------------------------------------------- R23 credit notes

@pytest.mark.reqs("R23")
def test_r23_cancellation_credit_note(svc):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(10), T(12))
    refund = svc.cancel(bid)
    notes = svc.credit_notes(bid)
    if refund > 0:
        assert len(notes) == 1
        n = notes[0]
        assert (n.booking_id, n.amount, n.reason) == (bid, -refund, "cancellation")


@pytest.mark.reqs("R23")
def test_r23_no_notes_without_refund(svc):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(10), T(12))
    assert svc.credit_notes(bid) == []


@pytest.mark.reqs("R23", "R11")
def test_edge_r11_r23_zero_refund_no_note(svc, clock):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(10), T(12))
    clock.set(T(10) - timedelta(hours=C["cancel"][1][0]) + MIN)
    assert svc.cancel(bid) == D("0.00")
    assert svc.credit_notes(bid) == []


@pytest.mark.reqs("R23", "R11")
def test_edge_r11_r23_partial(svc, clock):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(10), T(12))
    clock.set(T(10) - timedelta(hours=C["cancel"][1][0]))
    r = svc.cancel(bid)
    assert svc.credit_notes(bid)[0].amount == -r


@pytest.mark.reqs("R23", "R21")
def test_r23_invoice_total_excludes_notes(svc):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(10), T(12))
    p = svc.booking(bid).price
    svc.cancel(bid)
    assert svc.invoice(bid).total == p


# ---------------------------------------------------------------- R24 revenue

def _month(t):
    return (t.year, t.month)


@pytest.mark.reqs("R24")
def test_r24_booking_prices_by_category(svc):
    svc.add_item("A", CAT, "1000.00"); svc.add_item("B", CAT2, "1000.00")
    svc.add_member("M1", "a"); svc.add_member("M2", "b")
    p1 = svc.booking(svc.book("M1", "A", T(1), T(3))).price
    p2 = svc.booking(svc.book("M2", "B", T(1), T(2))).price
    rep = svc.report("revenue", _month(T(0)))
    assert rep[CAT] == p1 and rep[CAT2] == p2
    assert set(rep) == {CAT, CAT2}


@pytest.mark.reqs("R24")
def test_r24_other_month_empty(svc, clock):
    setup_basic(svc)
    svc.book("M1", "I1", T(1), T(2))
    nm = T(0).replace(day=1) + timedelta(days=40)
    assert svc.report("revenue", _month(nm)) == {CAT: D("0.00")}


@pytest.mark.reqs("R24")
def test_r24_refund_in_refund_month(svc, clock):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(80), T(81))
    p = svc.booking(bid).price
    nm = T(0).replace(day=1) + timedelta(days=40)
    clock.set(nm)
    r = svc.cancel(bid)
    assert svc.report("revenue", _month(T(0)))[CAT] == p
    assert svc.report("revenue", _month(nm))[CAT] == -r


@pytest.mark.reqs("R24", "R07")
def test_edge_r07_r24_late_fee_is_revenue(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(2) + grace(cur_tier(svc, "M1")) + DAY)
    st = svc.return_item(bid)
    total = sum((v for m in {_month(T(0)), _month(clock.t)} for v in [svc.report("revenue", m)[CAT]]), D(0))
    assert total == svc.booking(bid).price + st.charges["late_fee"]


@pytest.mark.reqs("R24", "R06")
def test_r24_deposit_not_revenue(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(1, hours=10)); svc.return_item(bid)
    months = {_month(T(0)), _month(T(1, hours=10))}
    assert sum((svc.report("revenue", m)[CAT] for m in months), D(0)) == svc.booking(bid).price


# ---------------------------------------------------------------- R25 utilization

@pytest.mark.reqs("R25")
def test_r25_half_day(svc, clock):
    setup_basic(svc, n_items=2, tier="GOLD")
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(1, hours=12)); svc.return_item(bid)
    rep = svc.report("utilization", (T(1), T(2)))
    assert rep["I1"] == D("0.5000") and rep["I2"] == D("0.0000")


@pytest.mark.reqs("R25")
def test_r25_ongoing_until_now(svc, clock):
    setup_basic(svc)
    book_pick(svc, clock, "M1", "I1", T(1), T(5))
    clock.set(T(1, hours=8))
    assert svc.report("utilization", (T(1), T(2)))["I1"] == D("0.3333")


@pytest.mark.reqs("R25")
def test_r25_clipped_to_period(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(4))
    clock.set(T(3)); svc.return_item(bid)
    assert svc.report("utilization", (T(2), T(6)))["I1"] == D("0.2500")


# ---------------------------------------------------------------- R26 top members

@pytest.mark.reqs("R26")
def test_r26_ranking_and_ties(svc):
    n = C["top_n"]
    for i in range(n + 2):
        svc.add_item(f"I{i}", CAT, "1000.00")
        svc.add_member(f"M{i}", "x", "GOLD")
    # member i books (i % 3) + 1 days -> ties among members with the same length
    pays = {}
    for i in range(n + 2):
        b = svc.book(f"M{i}", f"I{i}", T(2), T(2 + (i % 3) + 1))
        pays[f"M{i}"] = svc.booking(b).price
    exp = sorted(pays.items(), key=lambda kv: (-kv[1], kv[0]))[:n]
    assert svc.report("top_members", (T(0), T(1))) == [tuple(x) for x in exp]


@pytest.mark.reqs("R26")
def test_r26_window_and_refunds(svc, clock):
    setup_basic(svc, n_items=2, n_members=2, tier="GOLD")
    b1 = svc.book("M1", "I1", T(5), T(7))
    svc.book("M2", "I2", T(5), T(6))
    clock.set(T(1)); svc.cancel(b1)
    rep = svc.report("top_members", (T(0), T(2)))
    ids = [m for m, _ in rep]
    assert "M2" in ids
    if refund_pct(T(5) - T(1)) == 100:
        assert "M1" not in ids            # paid and fully refunded inside the interval -> zero, not listed
    assert svc.report("top_members", (T(3), T(4))) == []


# ---------------------------------------------------------------- R27 overdue

@pytest.mark.reqs("R27")
def test_r27_overdue_list_sorted(svc, clock):
    setup_basic(svc, n_items=3, n_members=3, tier="GOLD")
    a = svc.book("M1", "I1", T(1), T(3))
    b = svc.book("M2", "I2", T(1), T(2))
    c = svc.book("M3", "I3", T(1), T(2))
    clock.set(T(1)); [svc.pick_up(x) for x in (a, b, c)]
    clock.set(T(2))
    assert svc.report("overdue", None) == []                       # end == now is not overdue yet
    clock.set(T(3) + timedelta(hours=max(C["grace_h"].values())) + H)
    assert svc.report("overdue", None) == [b, c, a]
    svc.return_item(b)
    assert svc.report("overdue", None) == [c, a]


@pytest.mark.reqs("R27", "R08")
def test_edge_r08_r27_grace_hides_overdue(svc, clock):
    setup_basic(svc, tier="GOLD")
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    g = timedelta(hours=C["grace_h"]["GOLD"])
    clock.set(T(2) + g)
    assert svc.report("overdue", None) == []
    clock.advance(minutes=1)
    assert svc.report("overdue", None) == [bid]


# ---------------------------------------------------------------- R28 reminders

@pytest.mark.reqs("R28")
def test_r28_reminder_once(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(3))
    rh = timedelta(hours=C["remind_h"])
    clock.set(T(3) - rh - MIN); svc.tick()
    assert not [e for e in svc.events() if e.type == "NOTIFICATION"]
    clock.set(T(3) - rh); svc.tick(); svc.tick()
    notes = [e for e in svc.events() if e.type == "NOTIFICATION"]
    assert len(notes) == 1 and notes[0].data == {"member_id": "M1", "kind": "reminder", "booking_id": bid}


@pytest.mark.reqs("R28")
def test_r28_only_picked_up(svc, clock):
    setup_basic(svc, n_items=2, n_members=2)
    svc.book("M1", "I1", T(1), T(2))
    b2 = book_pick(svc, clock, "M2", "I2", T(1), T(2))
    clock.set(T(2) - MIN); svc.tick()
    notes = [e.data["booking_id"] for e in svc.events() if e.type == "NOTIFICATION"]
    assert notes == [b2]


@pytest.mark.reqs("R28")
def test_r28_returned_not_reminded(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(1, hours=1)); svc.return_item(bid)
    clock.set(T(2)); svc.tick()
    assert not [e for e in svc.events() if e.type == "NOTIFICATION"]


# ---------------------------------------------------------------- R29 notification settings

@pytest.mark.reqs("R29", "R28")
def test_edge_r28_r29_disabled_reminder(svc, clock):
    setup_basic(svc)
    svc.set_notifications("M1", set())
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(2) - MIN); svc.tick()
    assert not [e for e in svc.events() if e.type == "NOTIFICATION"]


@pytest.mark.reqs("R29", "R19")
def test_edge_r19_r29_disabled_waitlist_still_books(svc):
    svc.add_item("I1", CAT, "1000.00")
    svc.add_member("H", "h", "GOLD"); svc.add_member("W", "w", "GOLD")
    b = svc.book("H", "I1", T(2), T(4))
    svc.set_notifications("W", {"reminder"} if "R28" in SEL else set())
    svc.join_waitlist("W", "I1", T(2), T(3))
    svc.cancel(b)
    assert [e.data["member_id"] for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")] == ["W"]
    assert not [e for e in svc.events() if e.type == "NOTIFICATION"]


@pytest.mark.reqs("R29")
def test_r29_event_and_validation(svc):
    setup_basic(svc)
    kinds = {"reminder"} if "R28" in SEL else {"waitlist"}
    svc.set_notifications("M1", kinds)
    e = svc.events()[-1]
    assert e.type == "NOTIFICATIONS_SET" and e.data["kinds"] == sorted(kinds)
    with raises_code("INVALID_ARGUMENT"):
        svc.set_notifications("M1", {"carrier_pigeon"})
    with raises_code("NOT_FOUND"):
        svc.set_notifications("X", set())


# ---------------------------------------------------------------- R30 branches

B1, B2 = C["branches"][1], C["branches"][2]


@pytest.mark.reqs("R30")
def test_r30_same_branch_only(svc):
    svc.add_item("I1", CAT, "100.00", branch_id=B1)
    svc.add_member("M1", "m", branch_id=B1)
    svc.add_member("M2", "m2", branch_id=B2)
    svc.add_member("M3", "m3")
    svc.book("M1", "I1", T(1), T(2))
    with raises_code("WRONG_BRANCH"):
        svc.book("M2", "I1", T(5), T(6))
    with raises_code("WRONG_BRANCH"):
        svc.book("M3", "I1", T(5), T(6))
    assert svc.item_branch("I1") == B1


@pytest.mark.reqs("R30")
def test_r30_default_and_unknown(svc):
    svc.add_item("I1", CAT, "100.00")
    assert svc.item_branch("I1") == BRANCH0
    with raises_code("NOT_FOUND"):
        svc.add_item("I2", CAT, "100.00", branch_id="nowhere")
    with raises_code("NOT_FOUND"):
        svc.add_member("M9", "x", branch_id="nowhere")


@pytest.mark.reqs("R30")
def test_r30_branch_checked_before_availability(svc):
    svc.add_item("I1", CAT, "100.00")
    svc.add_member("M1", "a"); svc.add_member("M2", "b", branch_id=B2)
    svc.book("M1", "I1", T(1), T(2))
    with raises_code("WRONG_BRANCH"):
        svc.book("M2", "I1", T(1), T(2))


@pytest.mark.reqs("R30", "R19")
def test_edge_r19_r30_other_branch_skipped(svc):
    svc.add_item("I1", CAT, "1000.00")
    svc.add_member("H", "h", "GOLD"); svc.add_member("W", "w", "GOLD")
    svc.add_member("X", "x", "GOLD", branch_id=B2)
    b = svc.book("H", "I1", T(2), T(4))
    svc.join_waitlist("X", "I1", T(2), T(3))
    svc.join_waitlist("W", "I1", T(2), T(3))
    svc.cancel(b)
    assert [e.data["member_id"] for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")] == ["W"]


# ---------------------------------------------------------------- R31 transfers

@pytest.mark.reqs("R31")
def test_r31_transfer(svc, clock):
    svc.add_item("I1", CAT, "100.00")
    svc.add_member("M1", "m", branch_id=B1)
    svc.transfer_item("I1", B1)
    assert svc.item_branch("I1") == B1
    assert svc.item_status("I1") == "IN_TRANSIT"
    th = timedelta(hours=C["transfer_h"])
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book("M1", "I1", T(0) + th - MIN, T(0) + th + DAY)
    svc.book("M1", "I1", T(0) + th, T(0) + th + DAY)
    clock.set(T(0) + th)
    assert svc.item_status("I1") == "AVAILABLE"
    e = [x for x in svc.events() if x.type == "TRANSFER_STARTED"][0]
    assert e.data == {"item_id": "I1", "to_branch": B1, "until": T(0) + th}


@pytest.mark.reqs("R31")
def test_r31_rules(svc):
    svc.add_item("I1", CAT, "100.00")
    svc.add_member("M1", "m")
    with raises_code("INVALID_ARGUMENT"):
        svc.transfer_item("I1", BRANCH0)
    with raises_code("NOT_FOUND"):
        svc.transfer_item("I1", "nowhere")
    svc.book("M1", "I1", T(3), T(4))
    with raises_code("INVALID_STATE"):
        svc.transfer_item("I1", B1)


# ---------------------------------------------------------------- R32 returns to another branch

@pytest.mark.reqs("R32")
def test_r32_branch_fee_and_move(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(1, hours=20))
    st = svc.return_item(bid, branch_id=B2)
    assert st.charges.get("branch_fee") == q2(D(C["branch_fee"]))
    assert svc.item_branch("I1") == B2
    ref, debt = settle(CAT, st.charges)
    assert (st.deposit_refund, st.debt_added) == (ref, debt)


@pytest.mark.reqs("R32")
def test_r32_same_branch_no_fee(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(1, hours=20))
    st = svc.return_item(bid, branch_id=BRANCH0)
    assert "branch_fee" not in st.charges


@pytest.mark.reqs("R32", "R10")
def test_edge_r10_r32_branch_fee_not_capped(svc, clock):
    svc.add_item("I1", CAT, "1.00"); svc.add_member("M1", "m")
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(1, hours=20))
    st = svc.return_item(bid, branch_id=B2)
    assert st.charges["branch_fee"] == q2(D(C["branch_fee"])) > D("1.00")


@pytest.mark.reqs("R32", "R24")
def test_edge_r24_r32_branch_fee_is_revenue(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(1, hours=20))
    st = svc.return_item(bid, branch_id=B2)
    months = {(T(0).year, T(0).month), (clock.t.year, clock.t.month)}
    assert sum((svc.report("revenue", m)[CAT] for m in months), D(0)) == svc.booking(bid).price + sum(st.charges.values(), D(0))
