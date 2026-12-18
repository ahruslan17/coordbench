"""Core behaviour, present in every task. Tests avoid interference with optional requirements
(separate members per booking, gaps of a day between bookings, payments kept small)."""
from decimal import Decimal as D

import pytest

from conftest import SEL
from oracle import (CAT, CAT2, DAY, H, T, book_pick, deposit, price, raises_code, settle, setup_basic)


def test_add_item_validation(svc):
    svc.add_item("I1", CAT, "500.00")
    with raises_code("DUPLICATE_ID"):
        svc.add_item("I1", CAT, "500.00")
    with raises_code("INVALID_ARGUMENT"):
        svc.add_item("I2", "no_such_category", "500.00")
    with raises_code("INVALID_ARGUMENT"):
        svc.add_item("I3", CAT, "0")
    with raises_code("INVALID_ARGUMENT"):
        svc.add_item("I4", CAT, "-1.00")


def test_add_member_validation(svc):
    svc.add_member("M1", "Ann")
    with raises_code("DUPLICATE_ID"):
        svc.add_member("M1", "Ann again")
    with raises_code("INVALID_ARGUMENT"):
        svc.add_member("M2", "Bob", "PLATINUM")


def test_booking_ids_and_fields(svc):
    setup_basic(svc, n_items=2, n_members=2)
    b1 = svc.book("M1", "I1", T(1), T(3))
    b2 = svc.book("M2", "I2", T(1), T(2))
    assert (b1, b2) == ("B1", "B2")
    b = svc.booking(b1)
    assert (b.booking_id, b.member_id, b.item_id, b.start, b.end, b.status) == ("B1", "M1", "I1", T(1), T(3), "BOOKED")
    assert b.price == price(CAT, T(1), T(3))


def test_booking_unknown_id(svc):
    with raises_code("NOT_FOUND"):
        svc.booking("B99")


@pytest.mark.parametrize("days", [1, 2, 5])
def test_price_whole_days(svc, days):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(1), T(1 + days))
    assert svc.booking(bid).price == price(CAT, T(1), T(1 + days))


def test_partial_day_rounds_up(svc):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(1), T(3, hours=1))
    assert svc.booking(bid).price == price(CAT, T(1), T(4))


def test_price_other_category(svc):
    setup_basic(svc, cat=CAT2)
    bid = svc.book("M1", "I1", T(2), T(4))
    assert svc.booking(bid).price == price(CAT2, T(2), T(4))


def test_book_check_order_and_codes(svc):
    setup_basic(svc)
    with raises_code("NOT_FOUND"):
        svc.book("NOPE", "I1", T(1), T(2))
    with raises_code("NOT_FOUND"):
        svc.book("M1", "NOPE", T(2), T(1))          # unknown item is reported before the bad period
    with raises_code("INVALID_PERIOD"):
        svc.book("M1", "I1", T(2), T(2))
    with raises_code("INVALID_PERIOD"):
        svc.book("M1", "I1", T(2), T(1))
    with raises_code("INVALID_PERIOD"):
        svc.book("M1", "I1", T(0, hours=-1), T(1))  # start in the past


def test_book_starting_now_is_allowed(svc):
    setup_basic(svc)
    assert svc.book("M1", "I1", T(0), T(1)) == "B1"


def test_overlap_rejected(svc):
    setup_basic(svc, n_members=2)
    svc.book("M1", "I1", T(2), T(4))
    for s, e in [(T(1), T(3)), (T(3), T(5)), (T(2), T(4)), (T(2, hours=1), T(3)), (T(1), T(6))]:
        with raises_code("ITEM_UNAVAILABLE"):
            svc.book("M2", "I1", s, e)


def test_far_apart_bookings_allowed(svc):
    setup_basic(svc, n_members=2)
    svc.book("M1", "I1", T(2), T(3))
    assert svc.book("M2", "I1", T(5), T(6)) == "B2"


@pytest.mark.absent("R17")
def test_adjacent_bookings_do_not_overlap(svc):
    setup_basic(svc, n_members=3)
    svc.book("M1", "I1", T(2), T(3))
    svc.book("M2", "I1", T(3), T(4))
    svc.book("M3", "I1", T(1), T(2))


def test_quote_matches_book_and_changes_nothing(svc):
    setup_basic(svc)
    n_ev = len(svc.events())
    q = svc.quote("M1", "I1", T(1), T(4))
    assert q == price(CAT, T(1), T(4))
    assert len(svc.events()) == n_ev
    assert svc.member_status("M1").active_bookings == 0
    assert svc.book("M1", "I1", T(1), T(4)) == "B1"
    assert svc.booking("B1").price == q


def test_quote_performs_same_checks(svc):
    setup_basic(svc, n_members=2)
    svc.book("M1", "I1", T(1), T(3))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.quote("M2", "I1", T(2), T(4))
    with raises_code("NOT_FOUND"):
        svc.quote("M2", "X", T(5), T(6))
    with raises_code("INVALID_PERIOD"):
        svc.quote("M2", "I1", T(6), T(5))


@pytest.mark.absent("R11")
def test_cancel_full_refund(svc):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(1), T(3))
    assert svc.cancel(bid) == price(CAT, T(1), T(3))
    assert svc.booking(bid).status == "CANCELLED"


def test_cancel_frees_item_and_state_rules(svc):
    setup_basic(svc, n_members=2)
    bid = svc.book("M1", "I1", T(1), T(3))
    svc.cancel(bid)
    with raises_code("INVALID_STATE"):
        svc.cancel(bid)
    with raises_code("NOT_FOUND"):
        svc.cancel("B42")
    assert svc.book("M2", "I1", T(1), T(3)) == "B2"


def test_cancel_after_pickup_invalid(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(3))
    with raises_code("INVALID_STATE"):
        svc.cancel(bid)


def test_pick_up_window(svc, clock):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(1), T(2))
    clock.set(T(1, minutes=-1))
    with raises_code("INVALID_STATE"):
        svc.pick_up(bid)
    clock.set(T(1))
    svc.pick_up(bid)
    assert svc.booking(bid).status == "PICKED_UP"
    assert svc.item_status("I1") == "RENTED"
    with raises_code("INVALID_STATE"):
        svc.pick_up(bid)
    with raises_code("NOT_FOUND"):
        svc.pick_up("B77")


def test_pick_up_after_end_invalid(svc, clock):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(1), T(2))
    clock.set(T(2))
    with raises_code("INVALID_STATE"):
        svc.pick_up(bid)


def test_return_on_time(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(3))
    clock.set(T(2, hours=5))
    st = svc.return_item(bid)
    assert st.booking_id == bid
    assert st.charges == {}
    exp_ref, exp_debt = settle(CAT, {})
    assert st.deposit_refund == exp_ref
    assert st.debt_added == exp_debt == D("0.00")
    assert svc.booking(bid).status == "RETURNED"
    assert svc.item_status("I1") == "AVAILABLE"
    assert svc.member_status("M1").debt == D("0.00")


def test_return_requires_picked_up(svc):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(1), T(3))
    with raises_code("INVALID_STATE"):
        svc.return_item(bid)
    with raises_code("NOT_FOUND"):
        svc.return_item("B9")


def test_returned_item_can_be_booked_again(svc, clock):
    setup_basic(svc, n_members=2)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    svc.return_item(bid)
    assert svc.book("M2", "I1", T(4), T(5)) == "B2"


def test_overdue_item_blocks_all_future_bookings(svc, clock):
    setup_basic(svc, n_members=2)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    clock.set(T(2, hours=1))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book("M2", "I1", T(30), T(31))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book("M2", "I1", T(2, hours=2), T(3))


def test_picked_up_not_overdue_blocks_only_its_period(svc, clock):
    setup_basic(svc, n_members=2)
    book_pick(svc, clock, "M1", "I1", T(1), T(3))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book("M2", "I1", T(2), T(4))
    assert svc.book("M2", "I1", T(6), T(7)) == "B2"


def test_member_status_counts_active(svc, clock):
    setup_basic(svc, n_items=3, n_members=1, tier="GOLD")
    b1 = svc.book("M1", "I1", T(1), T(2))
    st = svc.member_status("M1")
    assert (st.member_id, st.tier, st.active_bookings, st.debt) == ("M1", "GOLD", 1, D("0.00"))
    clock.set(T(1))
    svc.pick_up(b1)
    assert svc.member_status("M1").active_bookings == 1
    svc.return_item(b1)
    assert svc.member_status("M1").active_bookings == 0
    with raises_code("NOT_FOUND"):
        svc.member_status("X")


def test_item_status_unknown(svc):
    with raises_code("NOT_FOUND"):
        svc.item_status("nope")


def test_pay_debt_validation(svc):
    setup_basic(svc)
    with raises_code("INVALID_ARGUMENT"):
        svc.pay_debt("M1", "1.00")         # no debt
    with raises_code("NOT_FOUND"):
        svc.pay_debt("X", "1.00")


def test_events_basic_flow(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    svc.return_item(bid)
    types = [e.type for e in svc.events()]
    for t in ("ITEM_ADDED", "MEMBER_ADDED", "BOOKED", "PICKED_UP", "RETURNED"):
        assert t in types
    assert types.index("BOOKED") < types.index("PICKED_UP") < types.index("RETURNED")
    booked = next(e for e in svc.events() if e.type == "BOOKED")
    assert booked.data["booking_id"] == bid and booked.data["price"] == price(CAT, T(1), T(2))
    assert booked.data["member_id"] == "M1" and booked.data["item_id"] == "I1"


def test_events_since_filter(svc):
    setup_basic(svc)
    ev = svc.events()
    assert len(ev) >= 2
    cut = ev[0].seq
    assert [e.seq for e in svc.events(cut)] == [e.seq for e in ev if e.seq > cut]
    assert svc.events(ev[-1].seq) == []


def test_money_is_decimal(svc):
    setup_basic(svc, n_members=2, tier="GOLD")
    bid = svc.book("M1", "I1", T(1), T(2))
    p = svc.booking(bid).price
    assert isinstance(p, D)
    assert isinstance(svc.quote("M2", "I1", T(5), T(6)), D)


def test_money_inputs_as_decimal_or_str(svc):
    svc.add_item("I1", CAT, D("250.50"))
    svc.add_item("I2", CAT, "250.50")
