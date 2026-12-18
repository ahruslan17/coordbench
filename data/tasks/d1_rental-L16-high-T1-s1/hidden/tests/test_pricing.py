"""R01-R05: seasonal rates, weekend surcharge, duration discount, tier discount, promo codes (+ edges)."""
from datetime import datetime, timedelta
from decimal import Decimal as D

import pytest

from conftest import C, SEL
from oracle import (CAT, CATS, DAY, PROMO_EXPIRED, PROMO_FIXED, PROMO_FUTURE, PROMO_PCT, T, T0, cur_tier, dur_pct,
                    in_season, is_weekend, price, price_lines, promo, q2, raises_code, setup_basic)


def first_day(pred, start=None, limit=800):
    d = start or T(1)
    for _ in range(limit):
        if pred(d):
            return d
        d += DAY
    raise AssertionError("no such day")


def _book_price(svc, start, end, tier="BRONZE", code=None, cat=CAT):
    svc.add_item("X", cat, "100000.00")
    svc.add_member("MX", "X", tier)
    bid = svc.book("MX", "X", start, end, promo_code=code) if code else svc.book("MX", "X", start, end)
    return svc.booking(bid).price


# ---------------------------------------------------------------- R01 seasonal rates

@pytest.mark.reqs("R01")
def test_r01_season_day(svc):
    d = first_day(lambda x: in_season(x) and not is_weekend(x))
    p = _book_price(svc, d, d + DAY)
    assert p == q2(D(CATS[CAT]["rate"]) * D(C["season_mult"])) == price(CAT, d, d + DAY)


@pytest.mark.reqs("R01")
def test_r01_off_season_day(svc):
    d = first_day(lambda x: not in_season(x) and not is_weekend(x))
    assert _book_price(svc, d, d + DAY) == q2(D(CATS[CAT]["rate"]))


@pytest.mark.reqs("R01")
def test_r01_rental_crossing_season_boundary(svc):
    # a 4-day rental whose day starts straddle the first day of the season
    d = first_day(lambda x: in_season(x) and not in_season(x - DAY)) - 2 * DAY
    if d < T(0):
        d = first_day(lambda x: in_season(x) and not in_season(x - DAY), start=T(40)) - 2 * DAY
    assert _book_price(svc, d, d + 4 * DAY) == price(CAT, d, d + 4 * DAY)


@pytest.mark.reqs("R01")
def test_r01_day_identified_by_start_instant(svc):
    # a 1-day rental that starts at 23:00 on the last off-season day is entirely off-season
    first = first_day(lambda x: in_season(x) and not in_season(x - DAY), start=T(1))
    last_off = (first - DAY).replace(hour=23, minute=0)
    assert _book_price(svc, last_off, last_off + DAY) == price(CAT, last_off, last_off + DAY)
    assert not in_season(last_off)


# ---------------------------------------------------------------- R02 weekend surcharge

@pytest.mark.reqs("R02")
def test_r02_saturday(svc):
    d = first_day(lambda x: x.weekday() == 5)
    p = _book_price(svc, d, d + DAY)
    assert p == price(CAT, d, d + DAY)
    assert "weekend_surcharge" in price_lines(CAT, d, d + DAY)


@pytest.mark.reqs("R02")
def test_r02_weekday_has_no_surcharge(svc):
    d = first_day(lambda x: x.weekday() == 1)
    assert _book_price(svc, d, d + DAY) == price(CAT, d, d + DAY)
    assert "weekend_surcharge" not in price_lines(CAT, d, d + DAY)


@pytest.mark.reqs("R02")
def test_r02_full_week(svc):
    d = first_day(lambda x: x.weekday() == 0)
    assert _book_price(svc, d, d + 7 * DAY) == price(CAT, d, d + 7 * DAY)


@pytest.mark.reqs("R02")
def test_r02_friday_late_start_counts_as_friday(svc):
    fri = first_day(lambda x: x.weekday() == 4).replace(hour=22)
    p = _book_price(svc, fri, fri + DAY)                 # covers mostly Saturday, but the day starts on Friday
    assert p == price(CAT, fri, fri + DAY)
    assert "weekend_surcharge" not in price_lines(CAT, fri, fri + DAY)


@pytest.mark.reqs("R01", "R02")
def test_edge_r01_r02_weekend_in_season_uses_seasonal_rate(svc):
    d = first_day(lambda x: in_season(x) and x.weekday() == 6)
    exp_rate = D(CATS[CAT]["rate"]) * D(C["season_mult"])
    lines = price_lines(CAT, d, d + DAY)
    assert lines["weekend_surcharge"] == q2(exp_rate * D(C["weekend_pct"]) / 100)
    assert _book_price(svc, d, d + DAY) == price(CAT, d, d + DAY)


# ---------------------------------------------------------------- R03 duration discount

@pytest.mark.reqs("R03")
@pytest.mark.parametrize("step", [0, 1, 2])
def test_r03_thresholds(svc, step):
    n = C["dur_days"][step]
    d = T(1)
    assert dur_pct(n) == D(C["dur_pct"][step])
    assert _book_price(svc, d, d + n * DAY) == price(CAT, d, d + n * DAY)


@pytest.mark.reqs("R03")
def test_r03_just_below_threshold(svc):
    n = C["dur_days"][0] - 1
    d = T(1)
    assert "duration_discount" not in price_lines(CAT, d, d + n * DAY)
    assert _book_price(svc, d, d + n * DAY) == price(CAT, d, d + n * DAY)


@pytest.mark.reqs("R03")
def test_r03_partial_day_reaches_threshold(svc):
    n = C["dur_days"][0]
    d = T(1)
    end = d + (n - 1) * DAY + timedelta(hours=1)         # counts as n rental days
    assert "duration_discount" in price_lines(CAT, d, end)
    assert _book_price(svc, d, end) == price(CAT, d, end)


@pytest.mark.reqs("R02", "R03")
def test_edge_r02_r03_discount_on_gross_with_surcharge(svc):
    d = first_day(lambda x: x.weekday() == 5)
    n = C["dur_days"][1]
    assert _book_price(svc, d, d + n * DAY) == price(CAT, d, d + n * DAY)


# ---------------------------------------------------------------- R04 tier discount

@pytest.mark.reqs("R04")
@pytest.mark.parametrize("tier", ["BRONZE", "SILVER", "GOLD"])
def test_r04_tier_discount(svc, tier):
    d = T(2)
    assert _book_price(svc, d, d + 2 * DAY, tier=tier) == price(CAT, d, d + 2 * DAY, tier=tier)


@pytest.mark.reqs("R04")
def test_r04_gold_cheaper_than_bronze(svc):
    d = T(2)
    assert price(CAT, d, d + 2 * DAY, tier="GOLD") < price(CAT, d, d + 2 * DAY, tier="BRONZE")
    svc.add_item("I1", CAT, "1000.00"); svc.add_item("I2", CAT, "1000.00")
    svc.add_member("G", "g", "GOLD"); svc.add_member("B", "b", "BRONZE")
    assert svc.quote("G", "I1", d, d + 2 * DAY) == price(CAT, d, d + 2 * DAY, tier="GOLD")
    assert svc.quote("B", "I2", d, d + 2 * DAY) == price(CAT, d, d + 2 * DAY, tier="BRONZE")


@pytest.mark.reqs("R03", "R04")
def test_edge_r03_r04_tier_applies_after_duration_discount(svc):
    n = C["dur_days"][2]
    d = T(1)
    assert _book_price(svc, d, d + n * DAY, tier="GOLD") == price(CAT, d, d + n * DAY, tier="GOLD")


@pytest.mark.reqs("R02", "R04")
def test_edge_r02_r04(svc):
    d = first_day(lambda x: x.weekday() == 5)
    assert _book_price(svc, d, d + 2 * DAY, tier="SILVER") == price(CAT, d, d + 2 * DAY, tier="SILVER")


# ---------------------------------------------------------------- R05 promo codes

@pytest.mark.reqs("R05")
def test_r05_percent_code(svc):
    d = T(2)
    assert _book_price(svc, d, d + 2 * DAY, code=PROMO_PCT) == price(CAT, d, d + 2 * DAY, code=PROMO_PCT)
    assert "promo_discount" in price_lines(CAT, d, d + 2 * DAY, code=PROMO_PCT) or "R03" in SEL


@pytest.mark.reqs("R05")
def test_r05_fixed_code(svc):
    d = T(2)
    assert _book_price(svc, d, d + DAY, code=PROMO_FIXED) == price(CAT, d, d + DAY, code=PROMO_FIXED)


@pytest.mark.reqs("R05")
def test_r05_fixed_code_never_exceeds_gross(svc):
    cheapest = min(C["categories"], key=lambda c: D(c["rate"]))["name"]
    d = first_day(lambda x: x.weekday() == 2)
    p = _book_price(svc, d, d + DAY, code=PROMO_FIXED, cat=cheapest)
    assert p == price(cheapest, d, d + DAY, code=PROMO_FIXED)
    assert p >= 0


@pytest.mark.reqs("R05")
@pytest.mark.parametrize("code", ["expired", "future", "unknown"])
def test_r05_invalid_codes(svc, code):
    c = {"expired": PROMO_EXPIRED, "future": PROMO_FUTURE, "unknown": "NOPE00"}[code]
    setup_basic(svc)
    with raises_code("PROMO_INVALID"):
        svc.book("M1", "I1", T(2), T(3), promo_code=c)
    with raises_code("PROMO_INVALID"):
        svc.quote("M1", "I1", T(2), T(3), promo_code=c)


@pytest.mark.reqs("R05")
def test_r05_future_code_becomes_valid(svc, clock):
    setup_basic(svc)
    vf = datetime.fromisoformat(promo(PROMO_FUTURE)["valid_from"])
    clock.set(vf)
    bid = svc.book("M1", "I1", vf + DAY, vf + 2 * DAY, promo_code=PROMO_FUTURE)
    assert svc.booking(bid).price == price(CAT, vf + DAY, vf + 2 * DAY, code=PROMO_FUTURE)


@pytest.mark.reqs("R05")
def test_r05_max_uses_and_quote_does_not_count(svc):
    setup_basic(svc, n_items=3, n_members=3)
    for _ in range(5):
        svc.quote("M1", "I1", T(2), T(3), promo_code=PROMO_FIXED)
    svc.book("M1", "I1", T(2), T(3), promo_code=PROMO_FIXED)
    svc.book("M2", "I2", T(2), T(3), promo_code=PROMO_FIXED)
    with raises_code("PROMO_INVALID"):
        svc.book("M3", "I3", T(2), T(3), promo_code=PROMO_FIXED)


@pytest.mark.reqs("R05")
def test_r05_cancel_does_not_return_use(svc):
    setup_basic(svc, n_items=3, n_members=3)
    b = svc.book("M1", "I1", T(2), T(3), promo_code=PROMO_FIXED)
    svc.cancel(b)
    svc.book("M2", "I2", T(2), T(3), promo_code=PROMO_FIXED)
    with raises_code("PROMO_INVALID"):
        svc.book("M3", "I3", T(2), T(3), promo_code=PROMO_FIXED)


@pytest.mark.reqs("R05")
def test_r05_check_order_promo_before_availability(svc):
    setup_basic(svc, n_members=2)
    svc.book("M1", "I1", T(2), T(4))
    with raises_code("PROMO_INVALID"):
        svc.book("M2", "I1", T(2), T(4), promo_code=PROMO_EXPIRED)


@pytest.mark.reqs("R03", "R05")
def test_edge_r03_r05_larger_discount_wins_long(svc):
    n = C["dur_days"][2]
    d = T(1)
    lines = price_lines(CAT, d, d + n * DAY, code=PROMO_PCT)
    assert ("duration_discount" in lines) != ("promo_discount" in lines)
    assert _book_price(svc, d, d + n * DAY, code=PROMO_PCT) == price(CAT, d, d + n * DAY, code=PROMO_PCT)


@pytest.mark.reqs("R03", "R05")
def test_edge_r03_r05_promo_wins_short(svc):
    d = T(1)
    lines = price_lines(CAT, d, d + DAY, code=PROMO_PCT)
    assert "promo_discount" in lines and "duration_discount" not in lines
    assert _book_price(svc, d, d + DAY, code=PROMO_PCT) == price(CAT, d, d + DAY, code=PROMO_PCT)


@pytest.mark.reqs("R03", "R05")
def test_edge_r03_r05_fixed_vs_duration(svc):
    n = C["dur_days"][1]
    d = T(1)
    assert _book_price(svc, d, d + n * DAY, code=PROMO_FIXED) == price(CAT, d, d + n * DAY, code=PROMO_FIXED)


@pytest.mark.reqs("R04", "R05")
def test_edge_r04_r05_tier_after_promo(svc):
    d = T(2)
    assert _book_price(svc, d, d + 3 * DAY, tier="GOLD", code=PROMO_PCT) == \
        price(CAT, d, d + 3 * DAY, tier="GOLD", code=PROMO_PCT)


@pytest.mark.reqs("R02", "R05")
def test_edge_r02_r05_promo_on_gross_with_surcharge(svc):
    d = first_day(lambda x: x.weekday() == 5)
    assert _book_price(svc, d, d + 2 * DAY, code=PROMO_PCT) == price(CAT, d, d + 2 * DAY, code=PROMO_PCT)
