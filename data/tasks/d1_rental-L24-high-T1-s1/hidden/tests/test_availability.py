"""R16-R20: rescheduling, maintenance buffer, bundles, waitlist, scheduled maintenance (+ edges)."""
from datetime import timedelta
from decimal import Decimal as D

import pytest

from conftest import C, SEL
from oracle import (CAT, CAT2, DAY, H, PROMO_FIXED, PROMO_PCT, T, book_pick, cur_tier, make_debt, price, q2,
                    raises_code, setup_basic)

MIN = timedelta(minutes=1)
BUF = timedelta(hours=C["buffer_h"]) if "R17" in SEL else timedelta(0)


# ---------------------------------------------------------------- R16 rescheduling

@pytest.mark.reqs("R16")
def test_r16_move_and_price_delta(svc):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(2), T(3))
    old = svc.booking(bid).price
    tier = cur_tier(svc, "M1")
    delta = svc.reschedule(bid, T(5), T(9))
    b = svc.booking(bid)
    assert (b.start, b.end, b.status) == (T(5), T(9), "BOOKED")
    assert b.price == price(CAT, T(5), T(9), tier=tier)
    assert delta == b.price - old


@pytest.mark.reqs("R16")
def test_r16_shorter_gives_negative_delta(svc):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(2), T(6))
    old = svc.booking(bid).price
    tier = cur_tier(svc, "M1")
    delta = svc.reschedule(bid, T(2), T(3))
    assert delta == price(CAT, T(2), T(3), tier=tier) - old and delta < 0


@pytest.mark.reqs("R16")
def test_r16_may_overlap_itself(svc):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(2), T(4))
    svc.reschedule(bid, T(3), T(5))
    assert svc.booking(bid).start == T(3)


@pytest.mark.reqs("R16")
def test_r16_conflict_with_other_booking(svc):
    setup_basic(svc, n_members=2)
    b1 = svc.book("M1", "I1", T(2), T(3))
    svc.book("M2", "I1", T(6), T(8))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.reschedule(b1, T(7), T(9))
    assert svc.booking(b1).start == T(2)


@pytest.mark.reqs("R16")
def test_r16_state_and_period_errors(svc, clock):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(2), T(3))
    with raises_code("INVALID_PERIOD"):
        svc.reschedule(bid, T(5), T(4))
    with raises_code("NOT_FOUND"):
        svc.reschedule("B99", T(5), T(6))
    clock.set(T(2)); svc.pick_up(bid)
    with raises_code("INVALID_STATE"):
        svc.reschedule(bid, T(5), T(6))


@pytest.mark.reqs("R16", "R05")
def test_edge_r05_r16_promo_reapplied_without_use(svc):
    setup_basic(svc, n_items=3, n_members=3)
    b = svc.book("M1", "I1", T(2), T(3), promo_code=PROMO_FIXED)
    tier = cur_tier(svc, "M1")
    svc.reschedule(b, T(4), T(6))
    assert svc.booking(b).price == price(CAT, T(4), T(6), tier=tier, code=PROMO_FIXED)
    svc.book("M2", "I2", T(2), T(3), promo_code=PROMO_FIXED)      # second (last) use still available
    with raises_code("PROMO_INVALID"):
        svc.book("M3", "I3", T(2), T(3), promo_code=PROMO_FIXED)


@pytest.mark.reqs("R16", "R17")
def test_edge_r16_r17_buffer_respected(svc):
    setup_basic(svc, n_members=2)
    b1 = svc.book("M1", "I1", T(2), T(3))
    svc.book("M2", "I1", T(6), T(7))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.reschedule(b1, T(5), T(6) - BUF + MIN)
    svc.reschedule(b1, T(5), T(6) - BUF)


@pytest.mark.reqs("R16", "R23")
def test_edge_r16_r23_negative_delta_credit_note(svc):
    setup_basic(svc)
    b = svc.book("M1", "I1", T(2), T(6))
    delta = svc.reschedule(b, T(2), T(3))
    notes = svc.credit_notes(b)
    assert len(notes) == 1 and notes[0].amount == delta and notes[0].reason == "reschedule"


# ---------------------------------------------------------------- R17 buffer

@pytest.mark.reqs("R17")
def test_r17_after_end(svc):
    setup_basic(svc, n_members=2)
    svc.book("M1", "I1", T(2), T(3))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book("M2", "I1", T(3), T(4))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book("M2", "I1", T(3) + BUF - MIN, T(4))
    svc.book("M2", "I1", T(3) + BUF, T(4))


@pytest.mark.reqs("R17")
def test_r17_before_next_start(svc):
    setup_basic(svc, n_members=2)
    svc.book("M1", "I1", T(5), T(6))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book("M2", "I1", T(4), T(5) - BUF + MIN)
    svc.book("M2", "I1", T(4), T(5) - BUF)


@pytest.mark.reqs("R17")
def test_r17_cancelled_booking_has_no_buffer(svc):
    setup_basic(svc, n_members=2)
    b = svc.book("M1", "I1", T(2), T(3))
    svc.cancel(b)
    svc.book("M2", "I1", T(3), T(4))


@pytest.mark.reqs("R17")
def test_r17_returned_booking_has_no_buffer(svc, clock):
    setup_basic(svc, n_members=2)
    b = book_pick(svc, clock, "M1", "I1", T(1), T(3))
    clock.set(T(2)); svc.return_item(b)
    svc.book("M2", "I1", T(2), T(3))


# ---------------------------------------------------------------- R18 bundles

@pytest.mark.reqs("R18")
def test_r18_bundle_validation(svc):
    setup_basic(svc, n_items=2)
    with raises_code("INVALID_ARGUMENT"):
        svc.add_bundle("K", ["I1"])
    with raises_code("INVALID_ARGUMENT"):
        svc.add_bundle("K", ["I1", "I1"])
    with raises_code("NOT_FOUND"):
        svc.add_bundle("K", ["I1", "X"])
    svc.add_bundle("K", ["I1", "I2"])
    with raises_code("DUPLICATE_ID"):
        svc.add_bundle("K", ["I1", "I2"])


@pytest.mark.reqs("R18")
def test_r18_book_bundle_individual_prices(svc):
    svc.add_item("I1", CAT, "100.00"); svc.add_item("I2", CAT2, "100.00")
    svc.add_member("M1", "m", "GOLD")
    svc.add_bundle("K", ["I2", "I1"])
    ids = svc.book_bundle("M1", "K", T(2), T(4))
    assert [svc.booking(b).item_id for b in ids] == ["I2", "I1"]
    assert svc.booking(ids[0]).price == price(CAT2, T(2), T(4), tier="GOLD")
    assert svc.booking(ids[1]).price == price(CAT, T(2), T(4), tier="GOLD")


@pytest.mark.reqs("R18")
def test_r18_all_or_nothing(svc):
    setup_basic(svc, n_items=3, n_members=2, tier="GOLD")
    svc.add_bundle("K", ["I1", "I2", "I3"])
    svc.book("M2", "I2", T(2), T(3))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book_bundle("M1", "K", T(2), T(3))
    assert svc.member_status("M1").active_bookings == 0
    svc.book("M1", "I1", T(2), T(3))


@pytest.mark.reqs("R18", "R12")
def test_edge_r12_r18_each_item_counts(svc):
    lim = C["limits"]["BRONZE"]
    setup_basic(svc, n_items=lim + 1)
    svc.add_bundle("K", [f"I{i+1}" for i in range(lim + 1)])
    with raises_code("LIMIT_EXCEEDED"):
        svc.book_bundle("M1", "K", T(2), T(3))
    assert svc.member_status("M1").active_bookings == 0


@pytest.mark.reqs("R18", "R05")
def test_edge_r05_r18_bundle_exhausts_code(svc):
    setup_basic(svc, n_items=3, n_members=1, tier="GOLD")
    svc.add_bundle("K", ["I1", "I2", "I3"])
    with raises_code("PROMO_INVALID"):
        svc.book_bundle("M1", "K", T(2), T(3), promo_code=PROMO_FIXED)   # max_uses = 2 < 3 items
    svc.add_bundle("K2", ["I1", "I2"])
    ids = svc.book_bundle("M1", "K2", T(2), T(3), promo_code=PROMO_FIXED)
    assert svc.booking(ids[0]).price == price(CAT, T(2), T(3), tier="GOLD", code=PROMO_FIXED)


@pytest.mark.reqs("R18", "R17")
def test_edge_r17_r18_buffer_on_one_item(svc):
    setup_basic(svc, n_items=2, n_members=2, tier="GOLD")
    svc.add_bundle("K", ["I1", "I2"])
    svc.book("M2", "I2", T(1), T(2))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book_bundle("M1", "K", T(2), T(3))
    svc.book_bundle("M1", "K", T(2) + BUF, T(3))


# ---------------------------------------------------------------- R19 waitlist

def _wait_setup(svc, tier="GOLD"):
    svc.add_item("I1", CAT, "100000.00")
    svc.add_member("M1", "holder", "GOLD")
    svc.add_member("W1", "waiter", tier)
    svc.add_member("W2", "waiter2", "GOLD")
    return svc.book("M1", "I1", T(2), T(5))


@pytest.mark.reqs("R19")
def test_r19_join_only_when_unavailable(svc):
    _wait_setup(svc)
    assert svc.join_waitlist("W1", "I1", T(3), T(4)) == 1
    assert svc.join_waitlist("W2", "I1", T(4), T(6)) == 2
    with raises_code("INVALID_STATE"):
        svc.join_waitlist("W1", "I1", T(20), T(21))


@pytest.mark.reqs("R19")
def test_r19_cancel_triggers_auto_booking(svc):
    b = _wait_setup(svc)
    svc.join_waitlist("W1", "I1", T(3), T(4))
    svc.cancel(b)
    mine = [e for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]
    assert len(mine) == 1 and mine[0].data["member_id"] == "W1"
    nb = mine[0].data["booking_id"]
    bk = svc.booking(nb)
    assert (bk.member_id, bk.start, bk.end, bk.status) == ("W1", T(3), T(4), "BOOKED")
    assert bk.price == price(CAT, T(3), T(4), tier=cur_tier(svc, "W1", "GOLD"))
    types = [e.type for e in svc.events()]
    i = types.index("BOOKED", types.index("CANCELLED"))
    assert types[i + 1] == "NOTIFICATION"                # notifications are enabled by default
    assert svc.events()[i + 1].data["kind"] == "waitlist"


@pytest.mark.reqs("R19")
def test_r19_overdue_item_waitlist_served_on_return(svc, clock):
    svc.add_item("I1", CAT, "100000.00")
    svc.add_member("M1", "holder", "GOLD"); svc.add_member("W1", "w1", "GOLD"); svc.add_member("W2", "w2", "GOLD")
    b = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(2, hours=1))                           # overdue: blocks everything
    assert svc.join_waitlist("W1", "I1", T(5), T(7)) == 1
    assert svc.join_waitlist("W2", "I1", T(6), T(8)) == 2  # overlaps W1's period
    assert svc.join_waitlist("W2", "I1", T(10), T(11)) == 3
    svc.return_item(b)
    autos = [e.data for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]
    assert [(a["member_id"], svc.booking(a["booking_id"]).start) for a in autos] == [("W1", T(5)), ("W2", T(10))]


@pytest.mark.reqs("R19")
def test_r19_past_entries_removed(svc, clock):
    svc.add_item("I1", CAT, "100000.00")
    svc.add_member("M1", "holder", "GOLD"); svc.add_member("W1", "w1", "GOLD")
    b = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(2, hours=1))
    svc.join_waitlist("W1", "I1", T(3), T(4))
    clock.set(T(3, hours=1))                            # entry start is now in the past
    svc.return_item(b)
    assert not [e for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]


@pytest.mark.reqs("R19")
def test_r19_join_events(svc):
    _wait_setup(svc)
    svc.join_waitlist("W1", "I1", T(3), T(4))
    e = svc.events()[-1]
    assert e.type == "WAITLIST_JOINED" and e.data["member_id"] == "W1" and e.data["position"] == 1


@pytest.mark.reqs("R19", "R12")
def test_edge_r12_r19_member_at_limit_skipped(svc):
    lim = C["limits"]["BRONZE"]
    b = _wait_setup(svc, tier="BRONZE")
    for k in range(lim):
        svc.add_item(f"F{k}", CAT, "100.00")
        svc.book("W1", f"F{k}", T(30 + k), T(31 + k))
    svc.join_waitlist("W1", "I1", T(3), T(4))
    svc.join_waitlist("W2", "I1", T(3), T(4))
    svc.cancel(b)
    autos = [e.data["member_id"] for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]
    assert autos == ["W2"]


@pytest.mark.reqs("R19", "R14")
def test_edge_r14_r19_suspended_member_skipped(svc, clock):
    from test_members import _late_returns
    svc.add_member("S", "s", "GOLD")
    last = _late_returns(svc, clock, "S", C["susp"]["n"], base="GOLD")
    svc.add_item("I1", CAT, "100000.00")
    svc.add_member("H", "holder", "GOLD"); svc.add_member("W2", "w2", "GOLD")
    b = svc.book("H", "I1", last + DAY, last + 4 * DAY)
    svc.join_waitlist("S", "I1", last + 2 * DAY, last + 3 * DAY)
    svc.join_waitlist("W2", "I1", last + 2 * DAY, last + 3 * DAY)
    svc.cancel(b)
    autos = [e.data["member_id"] for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]
    assert autos == ["W2"]


@pytest.mark.reqs("R19", "R15")
def test_edge_r15_r19_debtor_skipped(svc, clock):
    svc.add_member("D", "d", "GOLD")
    svc.add_item("DI", CAT, "100000.00")
    t = make_debt(svc, clock, "D", "DI", D(C["debt_limit"]), T(1), base="GOLD")
    svc.add_item("I1", CAT, "100000.00")
    svc.add_member("H", "holder", "GOLD"); svc.add_member("W2", "w2", "GOLD")
    b = svc.book("H", "I1", t + DAY, t + 4 * DAY)
    svc.join_waitlist("D", "I1", t + 2 * DAY, t + 3 * DAY)
    svc.join_waitlist("W2", "I1", t + 2 * DAY, t + 3 * DAY)
    svc.cancel(b)
    autos = [e.data["member_id"] for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]
    assert autos == ["W2"]


@pytest.mark.reqs("R19", "R17")
def test_edge_r17_r19_buffer_considered(svc, clock):
    svc.add_item("I1", CAT, "100000.00")
    svc.add_member("M1", "holder", "GOLD"); svc.add_member("M2", "other", "GOLD"); svc.add_member("W1", "w", "GOLD")
    b = svc.book("M1", "I1", T(2), T(5))
    svc.book("M2", "I1", T(8), T(9))
    svc.join_waitlist("W1", "I1", T(4), T(8) - BUF + MIN)   # would touch the buffer before M2's booking
    svc.cancel(b)
    assert not [e for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]


# ---------------------------------------------------------------- R20 scheduled maintenance

def _rent_cycles(svc, clock, item, k, member="M1", start_day=1):
    t = None
    for j in range(k):
        s = T(start_day + 3 * j)
        bid = book_pick(svc, clock, member, item, s, s + DAY)
        t = s + DAY - H
        clock.set(t)
        svc.return_item(bid)
    return t


@pytest.mark.reqs("R20")
def test_r20_maintenance_after_k_returns(svc, clock):
    setup_basic(svc, n_members=2, tier="GOLD")
    t = _rent_cycles(svc, clock, "I1", C["maint"]["k"])
    assert svc.item_status("I1") == "MAINTENANCE"
    mh = timedelta(hours=C["maint"]["h"])
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book("M2", "I1", t + mh - MIN, t + mh + DAY)
    clock.set(t + mh)
    assert svc.item_status("I1") == "AVAILABLE"
    svc.book("M2", "I1", t + mh + BUF, t + mh + BUF + DAY)


@pytest.mark.reqs("R20")
def test_r20_no_maintenance_before_k(svc, clock):
    setup_basic(svc, tier="GOLD")
    _rent_cycles(svc, clock, "I1", C["maint"]["k"] - 1)
    assert svc.item_status("I1") == "AVAILABLE"


@pytest.mark.reqs("R20")
def test_r20_counter_resets(svc, clock):
    setup_basic(svc, tier="GOLD")
    k = C["maint"]["k"]
    _rent_cycles(svc, clock, "I1", k)
    _rent_cycles(svc, clock, "I1", k - 1, start_day=1 + 3 * k + 3)
    assert svc.item_status("I1") == "AVAILABLE"
    _rent_cycles(svc, clock, "I1", 1, start_day=1 + 3 * (2 * k) + 6)
    assert svc.item_status("I1") == "MAINTENANCE"


@pytest.mark.reqs("R20")
def test_r20_overlapping_bookings_cancelled_full_refund(svc, clock):
    setup_basic(svc, n_members=2, tier="GOLD")
    k = C["maint"]["k"]
    last_start = T(1 + 3 * (k - 1))
    victim_start = last_start + DAY + BUF            # right after the last rental (and its buffer)
    v = svc.book("M2", "I1", victim_start, victim_start + 2 * H)
    t = _rent_cycles(svc, clock, "I1", k)            # maintenance [t, t + h) covers victim_start
    assert t <= victim_start < t + timedelta(hours=C["maint"]["h"])
    b = svc.booking(v)
    assert b.status == "CANCELLED"
    ev = [e for e in svc.events() if e.type == "CANCELLED" and e.data["booking_id"] == v][0]
    assert ev.data["reason"] == "maintenance" and ev.data["refund"] == b.price


@pytest.mark.reqs("R20")
def test_r20_events(svc, clock):
    setup_basic(svc, tier="GOLD")
    t = _rent_cycles(svc, clock, "I1", C["maint"]["k"])
    e = [x for x in svc.events() if x.type == "MAINTENANCE_STARTED"]
    assert len(e) == 1 and e[0].data["item_id"] == "I1"
    assert e[0].data["until"] == t + timedelta(hours=C["maint"]["h"])


@pytest.mark.reqs("R20", "R09")
def test_edge_r09_r20_repair_and_maintenance(svc, clock):
    setup_basic(svc, tier="GOLD")
    k = C["maint"]["k"]
    _rent_cycles(svc, clock, "I1", k - 1)
    s = T(1 + 3 * (k - 1))
    bid = book_pick(svc, clock, "M1", "I1", s, s + DAY)
    clock.set(s + DAY - H)
    svc.return_item(bid, damaged=True)
    assert svc.item_status("I1") == "REPAIR"


@pytest.mark.reqs("R20", "R11")
def test_edge_r11_r20_maintenance_refund_is_full(svc, clock):
    test_r20_overlapping_bookings_cancelled_full_refund(svc, clock)
