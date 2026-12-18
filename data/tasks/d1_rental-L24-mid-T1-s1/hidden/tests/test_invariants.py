"""Global rules G1-G5 (only the selected ones run)."""
from datetime import datetime
from decimal import Decimal as D

import pytest

from conftest import C, SEL
from oracle import (CAT, DAY, PROMO_FIXED, PROMO_PCT, T, book_pick, raises_code, setup_basic)

pytestmark = []


# ---------------------------------------------------------------- G1 audit log

@pytest.mark.inv("G1")
def test_g1_exact_events_simple_flow(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    svc.return_item(bid)
    b2 = svc.book("M1", "I1", T(3), T(4))
    svc.cancel(b2)
    assert [e.type for e in svc.events()] == ["ITEM_ADDED", "MEMBER_ADDED", "BOOKED", "PICKED_UP", "RETURNED",
                                              "BOOKED", "CANCELLED"]


@pytest.mark.inv("G1")
def test_g1_seq_gapless_from_one(svc, clock):
    setup_basic(svc, n_items=2, n_members=2)
    svc.book("M1", "I1", T(1), T(2))
    svc.book("M2", "I2", T(1), T(2))
    seqs = [e.seq for e in svc.events()]
    assert seqs == list(range(1, len(seqs) + 1))


@pytest.mark.inv("G1")
def test_g1_failed_calls_record_nothing(svc, clock):
    setup_basic(svc, n_members=2)
    svc.book("M1", "I1", T(1), T(3))
    n = len(svc.events())
    for call in (lambda: svc.book("M2", "I1", T(2), T(4)), lambda: svc.add_item("I1", CAT, "1.00"),
                 lambda: svc.cancel("B99"), lambda: svc.pick_up("B1"), lambda: svc.return_item("B1"),
                 lambda: svc.pay_debt("M1", "5.00")):
        with pytest.raises(Exception):
            call()
    assert len(svc.events()) == n


@pytest.mark.inv("G1")
def test_g1_read_only_calls_record_nothing(svc):
    setup_basic(svc, tier="GOLD")
    bid = svc.book("M1", "I1", T(1), T(2))
    n = len(svc.events())
    svc.quote("M1", "I1", T(5), T(6)); svc.booking(bid); svc.member_status("M1"); svc.item_status("I1"); svc.events()
    if "R21" in SEL: svc.invoice(bid)
    if "R23" in SEL: svc.credit_notes(bid)
    if "R30" in SEL: svc.item_branch("I1")
    if "R27" in SEL: svc.report("overdue", None)
    assert len(svc.events()) == n


@pytest.mark.inv("G1")
def test_g1_event_time_is_clock_time(svc, clock):
    setup_basic(svc)
    clock.set(T(0, hours=3))
    svc.book("M1", "I1", T(1), T(2))
    assert svc.events()[-1].at == T(0, hours=3)


@pytest.mark.inv("G1")
def test_g1_event_data(svc, clock):
    setup_basic(svc)
    bid = book_pick(svc, clock, "M1", "I1", T(1), T(2))
    st = svc.return_item(bid)
    e = svc.events()[-1] if "R19" not in SEL else next(x for x in svc.events() if x.type == "RETURNED")
    assert e.type == "RETURNED" and e.data["booking_id"] == bid
    assert e.data["deposit_refund"] == st.deposit_refund and e.data["debt_added"] == st.debt_added


# ---------------------------------------------------------------- G2 money

def _exp2(x) -> bool:
    return isinstance(x, D) and x.as_tuple().exponent == -2


@pytest.mark.inv("G2")
def test_g2_all_money_two_places(svc, clock):
    setup_basic(svc, n_members=2)
    b1 = svc.book("M1", "I1", T(1), T(2))
    assert _exp2(svc.booking(b1).price) and _exp2(svc.quote("M2", "I1", T(5), T(7)))
    clock.set(T(1)); svc.pick_up(b1)
    st = svc.return_item(b1)
    assert _exp2(st.deposit_refund) and _exp2(st.debt_added)
    assert all(_exp2(v) for v in st.charges.values())
    assert _exp2(svc.member_status("M1").debt)
    b2 = svc.book("M2", "I1", T(3), T(4))
    assert _exp2(svc.cancel(b2))


@pytest.mark.inv("G2")
def test_g2_integer_value_input_still_two_places(svc):
    svc.add_item("I1", CAT, "100")
    svc.add_member("M1", "A")
    assert _exp2(svc.quote("M1", "I1", T(1), T(2)))


# ---------------------------------------------------------------- G3 errors

def _domain_error_only(fn, code="INVALID_ARGUMENT"):
    import rental
    with pytest.raises(rental.DomainError) as ei:
        fn()
    assert ei.value.code == code


@pytest.mark.inv("G3")
def test_g3_bad_inputs_are_domain_errors(svc):
    setup_basic(svc)
    naive = datetime(2040, 1, 1, 10, 0)
    _domain_error_only(lambda: svc.book("M1", "I1", naive, naive + DAY))
    _domain_error_only(lambda: svc.add_item("I9", CAT, "abc"))
    _domain_error_only(lambda: svc.add_item("I9", CAT, None))
    _domain_error_only(lambda: svc.pay_debt("M1", "-5"))
    _domain_error_only(lambda: svc.book("M1", "I1", "tomorrow", "later"))


@pytest.mark.inv("G3")
def test_g3_codes_from_closed_list(svc, clock):
    import rental
    allowed = {"NOT_FOUND", "DUPLICATE_ID", "INVALID_ARGUMENT", "INVALID_PERIOD", "INVALID_STATE",
               "ITEM_UNAVAILABLE", "PROMO_INVALID", "LIMIT_EXCEEDED", "MEMBER_SUSPENDED", "DEBT_LIMIT", "WRONG_BRANCH"}
    setup_basic(svc, n_members=2)
    svc.book("M1", "I1", T(1), T(2))
    calls = [lambda: svc.booking("zz"), lambda: svc.cancel(None), lambda: svc.return_item(123),
             lambda: svc.book("M2", "I1", T(1), T(2)), lambda: svc.member_status(None), lambda: svc.events("x")]
    for c in calls:
        try:
            c()
        except rental.DomainError as e:
            assert e.code in allowed
        except Exception as e:  # noqa: BLE001
            pytest.fail(f"non-domain exception {type(e).__name__}: {e}")


@pytest.mark.inv("G3")
@pytest.mark.reqs("R24")
def test_g3_unknown_report_kind(svc):
    _domain_error_only(lambda: svc.report("nonsense", None))


# ---------------------------------------------------------------- G4 atomicity

def _snapshot(svc, members, items, bookings):
    return (len(svc.events()), [vars_of(svc.member_status(m)) for m in members],
            [svc.item_status(i) for i in items], [vars_of(svc.booking(b)) for b in bookings])


def vars_of(o):
    return {k: getattr(o, k) for k in dir(o) if not k.startswith("_") and not callable(getattr(o, k))}


@pytest.mark.inv("G4")
def test_g4_failed_book_changes_nothing(svc):
    setup_basic(svc, n_members=2)
    b1 = svc.book("M1", "I1", T(1), T(3))
    snap = _snapshot(svc, ["M1", "M2"], ["I1"], [b1])
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book("M2", "I1", T(2), T(4))
    assert _snapshot(svc, ["M1", "M2"], ["I1"], [b1]) == snap
    assert svc.book("M2", "I1", T(5), T(6)) == "B2"      # no booking id was consumed


@pytest.mark.inv("G4")
@pytest.mark.reqs("R05")
def test_g4_failed_book_does_not_use_promo(svc):
    setup_basic(svc, n_items=3, n_members=3)
    svc.book("M1", "I1", T(1), T(3))
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book("M2", "I1", T(2), T(4), promo_code=PROMO_FIXED)
    svc.book("M2", "I2", T(1), T(2), promo_code=PROMO_FIXED)
    svc.book("M3", "I3", T(1), T(2), promo_code=PROMO_FIXED)   # max_uses = 2 still available


@pytest.mark.inv("G4")
@pytest.mark.reqs("R18")
def test_g4_bundle_failure_books_nothing(svc):
    setup_basic(svc, n_items=3, n_members=2, tier="GOLD")
    svc.add_bundle("K", ["I1", "I2", "I3"])
    svc.book("M2", "I3", T(1), T(2))
    n = len(svc.events())
    with raises_code("ITEM_UNAVAILABLE"):
        svc.book_bundle("M1", "K", T(1), T(2))
    assert len(svc.events()) == n
    assert svc.member_status("M1").active_bookings == 0
    assert svc.book("M1", "I1", T(1), T(2)) == "B2"


@pytest.mark.inv("G4")
@pytest.mark.reqs("R12")
def test_g4_limit_failure_changes_nothing(svc):
    lim = C["limits"]["BRONZE"]
    setup_basic(svc, n_items=lim + 1)
    for i in range(lim):
        svc.book("M1", f"I{i+1}", T(1), T(2))
    n = len(svc.events())
    with raises_code("LIMIT_EXCEEDED"):
        svc.book("M1", f"I{lim+1}", T(1), T(2))
    assert len(svc.events()) == n and svc.member_status("M1").active_bookings == lim


# ---------------------------------------------------------------- G5 time

@pytest.mark.inv("G5")
def test_g5_clock_not_cached(svc, clock):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(1), T(2))
    clock.set(T(1))
    svc.pick_up(bid)                          # would fail if 'now' was cached at construction
    assert svc.booking(bid).status == "PICKED_UP"


@pytest.mark.inv("G5")
def test_g5_start_exactly_now_and_past(svc, clock):
    setup_basic(svc)
    clock.set(T(2))
    with raises_code("INVALID_PERIOD"):
        svc.book("M1", "I1", T(2, minutes=-1), T(3))
    svc.book("M1", "I1", T(2), T(3))


@pytest.mark.inv("G5")
def test_g5_naive_datetime_rejected(svc):
    setup_basic(svc)
    naive = datetime(2040, 1, 1, 10, 0)
    with raises_code("INVALID_ARGUMENT"):
        svc.book("M1", "I1", naive, naive + DAY)


@pytest.mark.inv("G5")
def test_g5_pick_up_at_end_is_too_late(svc, clock):
    setup_basic(svc)
    bid = svc.book("M1", "I1", T(1), T(2))
    clock.set(T(2))
    with raises_code("INVALID_STATE"):
        svc.pick_up(bid)


@pytest.mark.inv("G5")
@pytest.mark.reqs("R05")
def test_g5_promo_valid_to_exclusive(svc, clock):
    from oracle import promo
    setup_basic(svc, n_items=2, n_members=2)
    p = promo(PROMO_PCT)
    vt = datetime.fromisoformat(p["valid_to"])
    clock.set(vt)                        # exactly valid_to: no longer valid
    with raises_code("PROMO_INVALID"):
        svc.book("M1", "I1", vt + DAY, vt + 2 * DAY, promo_code=PROMO_PCT)
    clock.set(vt - DAY / (24 * 60))      # one minute before: valid
    svc.book("M2", "I2", vt + DAY, vt + 2 * DAY, promo_code=PROMO_PCT)
