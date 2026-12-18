"""Worked examples for domain D1 (equipment rental), generated from ``formulas.Rules``.

Every number that appears in a text or in an expected value is computed here from the same formulas
the hidden acceptance tests use.  ``examples(S, C)`` returns a dict with the key ``"CORE"`` plus one
key per selected requirement that this task covers.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from formulas import DAY, Rules

TASK_REQS = [f"R{i:02d}" for i in range(1, 33)]
ORDER = ["rental", "weekend_surcharge", "duration_discount", "promo_discount", "tier_discount"]
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
MIN = timedelta(minutes=1)
FAR = "100000.00"


@dataclass
class Example:
    text: str
    test: str


# ---------------------------------------------------------------- source helpers

def _s(x: str) -> str:
    return '"' + str(x) + '"'


def _dec(x: Decimal) -> str:
    return f'Decimal("{x:.2f}")'


def _dec4(x: Decimal) -> str:
    return f'Decimal("{x:.4f}")'


def _dt(d: datetime) -> str:
    return (f"datetime({d.year}, {d.month}, {d.day}, {d.hour}, {d.minute}, "
            f"tzinfo=timezone.utc)")


def _when(d: datetime) -> str:
    return f"{WEEKDAYS[d.weekday()]} {d:%Y-%m-%d %H:%M} UTC"


def _m(x: Decimal) -> str:
    return f"{x:.2f}"


def _units(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _setup(cat: str, value: str, tier: str = "BRONZE") -> list[str]:
    return [
        f"    svc.add_item(\"I1\", {_s(cat)}, {_s(value)})",
        f"    svc.add_member(\"M1\", \"Member One\", {_s(tier)})",
    ]


def _clock(t: datetime) -> str:
    return f"    clock.set({_dt(t)})"


def _fn(name: str, lines: list[str]) -> str:
    return "\n".join([f"def {name}(svc, clock):", *lines])


def _book_pick(start: datetime, end: datetime) -> list[str]:
    return [
        f"    bid = svc.book(\"M1\", \"I1\", {_dt(start)}, {_dt(end)})",
        f"    clock.set({_dt(start)})",
        "    svc.pick_up(bid)",
    ]


def _return_lines(ret: datetime, stmt: str = "    st = svc.return_item(bid)") -> list[str]:
    return [f"    clock.set({_dt(ret)})", stmt]


def _pay_debt_lines(member: str = "M1") -> list[str]:
    return [
        f"    if svc.member_status({_s(member)}).debt > Decimal(\"0.00\"):",
        f"        svc.pay_debt({_s(member)}, svc.member_status({_s(member)}).debt)",
    ]


def _late_return_block(cat: str, r: Rules, item: str, start_day: int, member: str = "M1",
                       tier: str = "GOLD") -> tuple[list[str], datetime]:
    """Book, pick up and return ``item`` one late day after ``end + grace``."""
    start = _t0(r) + timedelta(days=start_day)
    end = start + DAY
    ret = end + r.grace(tier) + MIN
    lines = [
        f'    svc.add_item({_s(item)}, {_s(cat)}, {_s(FAR)})',
        f'    bid = svc.book({_s(member)}, {_s(item)}, {_dt(start)}, {_dt(end)})',
        f"    clock.set({_dt(start)})",
        "    svc.pick_up(bid)",
        f"    clock.set({_dt(ret)})",
        "    svc.return_item(bid)",
    ]
    return lines, ret


# ---------------------------------------------------------------- CORE

def _core(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    start = _t0(r) + timedelta(days=2)
    end = start + 2 * DAY
    price = r.price(cat, start, end)
    n_days = len(r.day_starts(start, end))
    price_test = _fn("test_examples_core_price", [
        *_setup(cat, FAR),
        _clock(start - timedelta(hours=1)),
        f'    assert svc.quote("M1", "I1", {_dt(start)}, {_dt(end)}) == {_dec(price)}',
    ])
    price_text = (f"For a BRONZE member and category {cat}, quoting from {_when(start)} to {_when(end)} "
                  f"({n_days} rental days, no promo code) gives the price {_m(price)}.")

    notice = timedelta(hours=r.C["cancel"][1][0])
    cstart = _t0(r) + timedelta(days=10)
    cnow = cstart - notice
    cend = cstart + 2 * DAY
    refund = r.refund(cat, cstart, cend, notice=notice)
    cancel_test = _fn("test_examples_core_cancel", [
        *_setup(cat, FAR),
        _clock(cnow),
        f'    bid = svc.book("M1", "I1", {_dt(cstart)}, {_dt(cend)})',
        f'    assert svc.cancel(bid) == {_dec(refund)}',
    ])
    cancel_text = (f"A BRONZE member books category {cat} from {_when(cstart)} to {_when(cend)} and cancels it "
                   f"at {_when(cnow)} (notice {r.C['cancel'][1][0]} h); the refund is {_m(refund)}.")

    rstart = _t0(r) + timedelta(days=5)
    rend = rstart + DAY
    dep, debt = r.settle(cat, {})
    ret_test = _fn("test_examples_core_return", [
        *_setup(cat, FAR),
        *_book_pick(rstart, rend),
        *_return_lines(rend),
        "    assert st.charges == {}",
        f"    assert st.deposit_refund == {_dec(dep)}",
        f"    assert st.debt_added == {_dec(debt)}",
    ])
    ret_text = (f"A BRONZE member picks up category {cat} at {_when(rstart)} and returns it exactly at the end "
                f"{_when(rend)} without damage; there are no charges, the deposit refund is {_m(dep)} and the "
                f"added debt is {_m(debt)}.")
    return [Example(price_text, price_test), Example(cancel_text, cancel_test), Example(ret_text, ret_test)]


# ---------------------------------------------------------------- requirements

def _r01(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    out = []
    m = r.C["season_months"][0]
    year = _t0(r).year
    start_in = datetime(year, m, 1, 9, 0, tzinfo=timezone.utc)
    end_in = start_in + 2 * DAY
    p_in = r.price(cat, start_in, end_in)
    names = ", ".join(MONTHS[x - 1] for x in r.C["season_months"])
    out.append(Example(
        f"The high season is {names} and its rate factor is {r.C['season_mult']}. For a BRONZE member, category "
        f"{cat}, a {len(r.day_starts(start_in, end_in))}-day rental starting {_when(start_in)} and ending "
        f"{_when(end_in)} costs {_m(p_in)}.",
        _fn("test_examples_r01_in_season", [
            *_setup(cat, FAR),
            _clock(start_in - timedelta(hours=1)),
            f'    assert svc.quote("M1", "I1", {_dt(start_in)}, {_dt(end_in)}) == {_dec(p_in)}',
        ]),
    ))
    start_out = start_in - DAY
    end_out = start_in
    p_out = r.price(cat, start_out, end_out)
    out.append(Example(
        f"The high season is {names}. A rental day is seasonal only when its starting instant is in a high-season "
        f"month: a one-day rental starting {_when(start_out)} (the day before the season) and ending exactly at "
        f"{_when(end_out)} is not seasonal and costs {_m(p_out)} for category {cat}, BRONZE.",
        _fn("test_examples_r01_before_season", [
            *_setup(cat, FAR),
            _clock(start_out - timedelta(hours=1)),
            f'    assert svc.quote("M1", "I1", {_dt(start_out)}, {_dt(end_out)}) == {_dec(p_out)}',
        ]),
    ))
    return out


def _r02(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    d = _t0(r).date()
    while d.weekday() != 5:
        d += timedelta(days=1)
    sat = datetime(d.year, d.month, d.day, 9, 0, tzinfo=timezone.utc)
    out = []
    for n_days, name in ((1, "sat"), (2, "sat_sun")):
        end = sat + n_days * DAY
        p = r.price(cat, sat, end)
        wk = r.price_lines(cat, sat, end).get("weekend_surcharge", Decimal("0.00"))
        label = "Saturday" if n_days == 1 else "Saturday and Sunday"
        out.append(Example(
            f"A BRONZE booking of category {cat} from {_when(sat)} to {_when(end)} covers "
            f"{_units(n_days, 'rental day')}, including {label}; each weekend day costs an extra "
            f"{r.C['weekend_pct']}% of its day rate, so the weekend surcharge is {_m(wk)} and the price is "
            f"{_m(p)}.",
            _fn(f"test_examples_r02_{name}", [
                *_setup(cat, FAR),
                _clock(sat - timedelta(hours=1)),
                f'    assert svc.quote("M1", "I1", {_dt(sat)}, {_dt(end)}) == {_dec(p)}',
            ]),
        ))
    return out


def _r03(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    base = _t0(r) + timedelta(days=20)
    out = []
    steps = [(max(1, r.C["dur_days"][0] - 1), "below"),
             (r.C["dur_days"][0], "first"),
             (r.C["dur_days"][1], "second")]
    for n, name in steps:
        start = base
        end = start + n * DAY
        p = r.price(cat, start, end)
        pct = r.dur_pct(n)
        out.append(Example(
            f"A BRONZE rental of category {cat} for {n} rental days ({_when(start)} to {_when(end)}) gets the "
            f"duration discount of {pct}% (steps: {r.C['dur_days'][0]} days {r.C['dur_pct'][0]}%, "
            f"{r.C['dur_days'][1]} days {r.C['dur_pct'][1]}%, {r.C['dur_days'][2]} days {r.C['dur_pct'][2]}%); "
            f"the price is {_m(p)}.",
            _fn(f"test_examples_r03_{name}", [
                *_setup(cat, FAR),
                _clock(start - timedelta(hours=1)),
                f'    assert svc.quote("M1", "I1", {_dt(start)}, {_dt(end)}) == {_dec(p)}',
            ]),
        ))
    return out


def _r04(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    start = _t0(r) + timedelta(days=12)
    end = start + 2 * DAY
    out = []
    for tier, name in (("SILVER", "silver"), ("GOLD", "gold")):
        p = r.price(cat, start, end, tier)
        out.append(Example(
            f"A {tier} member rents category {cat} from {_when(start)} to {_when(end)}. The {tier} tier discount "
            f"is {r.C['tier_pct'][tier]}% of the amount after any duration or promo discount; the price is "
            f"{_m(p)}.",
            _fn(f"test_examples_r04_{name}", [
                *_setup(cat, FAR, tier),
                _clock(start - timedelta(hours=1)),
                f'    assert svc.quote("M1", "I1", {_dt(start)}, {_dt(end)}) == {_dec(p)}',
            ]),
        ))
    return out


def _r05(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    pct, fixed, expired, _future = r.C["promos"]
    start = _t0(r) + timedelta(days=1)
    end = start + 2 * DAY
    now = _t0(r)
    out = []
    for prom, name in ((pct, "percent"), (fixed, "fixed")):
        p = r.price(cat, start, end, code=prom["code"])
        kind = f"{prom['value']}%" if prom["kind"] == "percent" else f"a fixed {prom['value']}"
        extra = ""
        if "R03" in r.S:
            extra = " (the larger of the promo and duration discounts applies)"
        out.append(Example(
            f"With promo code {prom['code']} ({kind} off, valid {prom['valid_from']} to {prom['valid_to']}) a "
            f"BRONZE booking of category {cat} from {_when(start)} to {_when(end)} costs {_m(p)}{extra}.",
            _fn(f"test_examples_r05_{name}", [
                *_setup(cat, FAR),
                _clock(now),
                f'    assert svc.quote("M1", "I1", {_dt(start)}, {_dt(end)}, '
                f'promo_code={_s(prom["code"])}) == {_dec(p)}',
            ]),
        ))
    valid_to = datetime.fromisoformat(expired["valid_to"])
    bstart = valid_to + timedelta(hours=1)
    out.append(Example(
        f"Promo code {expired['code']} is valid until {expired['valid_to']}; at exactly {_when(valid_to)} it is "
        f"no longer valid (the window is half-open), so booking category {cat} from {_when(bstart)} raises "
        f"PROMO_INVALID.",
        _fn("test_examples_r05_expired", [
            *_setup(cat, FAR),
            _clock(valid_to),
            "    with pytest.raises(rental.DomainError) as ei:",
            f'        svc.book("M1", "I1", {_dt(bstart)}, {_dt(bstart + DAY)}, promo_code={_s(expired["code"])})',
            '    assert ei.value.code == "PROMO_INVALID"',
        ]),
    ))
    return out


def _r06(r: Rules) -> list[Example]:
    out = []
    for i, cat in enumerate(_cats(r)[:2], 1):
        start = _t0(r) + timedelta(days=30 + i)
        end = start + DAY
        dep, debt = r.settle(cat, {})
        out.append(Example(
            f"Category {cat} has the deposit {r.C['categories'][i - 1]['deposit']}. A BRONZE member picks it up at "
            f"{_when(start)} and returns it undamaged at {_when(end)}; the deposit refund is {_m(dep)} and the "
            f"added debt is {_m(debt)}.",
            _fn(f"test_examples_r06_{i}", [
                *_setup(cat, FAR),
                *_book_pick(start, end),
                *_return_lines(end),
                f"    assert st.deposit_refund == {_dec(dep)}",
                f"    assert st.debt_added == {_dec(debt)}",
            ]),
        ))
    return out


def _r07(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    b1, b2 = r.C["late_brackets"]
    start = _t0(r) + timedelta(days=40)
    end = start + DAY
    grace = r.grace("BRONZE")
    out = []
    for n, name in ((b1, "bracket_one"), (b1 + 1, "bracket_two"), (b2 + 1, "last_bracket")):
        lateness = grace + (n - 1) * DAY + MIN
        ret = end + lateness
        fee = r.expected_charges(FAR, lateness, "BRONZE").get("late_fee", Decimal("0.00"))
        out.append(Example(
            f"A BRONZE member returns category {cat} at {_when(ret)}, "
            f"{_units(n, 'late day')} after the booking end {_when(end)} plus the grace period of "
            f"{grace.total_seconds() / 3600:g} h. The marginal late fee is the late_fee charge {_m(fee)}.",
            _fn(f"test_examples_r07_{name}", [
                *_setup(cat, FAR),
                *_book_pick(start, end),
                *_return_lines(ret),
                f'    assert st.charges.get("late_fee") == {_dec(fee)}',
            ]),
        ))
    return out


def _r08(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    start = _t0(r) + timedelta(days=50)
    end = start + DAY
    grace = r.grace("SILVER")
    out = []
    at = end + grace
    out.append(Example(
        f"A SILVER member has a grace period of {r.C['grace_h']['SILVER']} h. Returning category {cat} at "
        f"{_when(at)} is exactly at the grace boundary (the booking ends {_when(end)}), so the return is not late "
        f"and no late_fee charge is made.",
        _fn("test_examples_r08_exact_grace", [
            *_setup(cat, FAR, "SILVER"),
            *_book_pick(start, end),
            *_return_lines(at),
            '    assert "late_fee" not in st.charges',
        ]),
    ))
    after = at + MIN
    fee = r.expected_charges(FAR, after - end, "SILVER").get("late_fee", Decimal("0.00"))
    out.append(Example(
        f"A SILVER member has a grace period of {r.C['grace_h']['SILVER']} h. Returning category {cat} at "
        f"{_when(after)}, one minute after the grace boundary {_when(at)}, is one late day late and the late_fee "
        f"charge is {_m(fee)}.",
        _fn("test_examples_r08_after_grace", [
            *_setup(cat, FAR, "SILVER"),
            *_book_pick(start, end),
            *_return_lines(after),
            f'    assert st.charges.get("late_fee") == {_dec(fee)}',
        ]),
    ))
    return out


def _r09(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    start = _t0(r) + timedelta(days=60)
    end = start + DAY
    value = "1000.00"
    fee = r.expected_charges(value, timedelta(0), damaged=True).get("damage_fee", Decimal("0.00"))
    out = [Example(
        f"Category {cat} has the value {value} and damage costs {r.C['damage_pct']}% of it. A BRONZE member "
        f"returns it at {_when(end)} with damaged=True; the damage_fee charge is {_m(fee)} and the item status "
        f"becomes REPAIR.",
        _fn("test_examples_r09_damage", [
            *_setup(cat, value),
            *_book_pick(start, end),
            *_return_lines(end, "    st = svc.return_item(bid, damaged=True)"),
            f'    assert st.charges.get("damage_fee") == {_dec(fee)}',
            '    assert svc.item_status("I1") == "REPAIR"',
        ]),
    )]
    out.append(Example(
        f"An item of category {cat} that was returned damaged is in REPAIR. complete_repair puts it back into "
        f"service: after the repair completes at {_when(end)} the status is AVAILABLE.",
        _fn("test_examples_r09_repair", [
            *_setup(cat, value),
            *_book_pick(start, end),
            *_return_lines(end, "    svc.return_item(bid, damaged=True)"),
            '    svc.complete_repair("I1")',
            '    assert svc.item_status("I1") == "AVAILABLE"',
        ]),
    ))
    return out


def _r10(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    value = "1000.00"
    start = _t0(r) + timedelta(days=70)
    end = start + DAY
    out = []
    if "R07" in r.S:
        n_cap = r.days_for_late_fee_over(Decimal(value))
        late1 = r.grace("BRONZE") + (n_cap - 1) * DAY + MIN
        ch1 = r.expected_charges(value, late1, "BRONZE")
        out.append(Example(
            f"An item of category {cat} has the value {value}. A BRONZE return at {_when(end + late1)} is "
            f"{n_cap} late days late; the uncapped late fee would exceed the item value, so it is reduced to the "
            f"value and the late_fee charge is {_m(ch1.get('late_fee', Decimal('0.00')))} (total fines "
            f"{_m(sum(ch1.values(), Decimal('0.00')))}).",
            _fn("test_examples_r10_late_cap", [
                *_setup(cat, value),
                *_book_pick(start, end),
                *_return_lines(end + late1),
                f'    assert st.charges.get("late_fee") == {_dec(ch1.get("late_fee", Decimal("0.00")))}',
                f'    assert sum(st.charges.values(), Decimal("0.00")) == {_dec(Decimal(value))}',
            ]),
        ))
        if "R09" in r.S:
            dmg = r.damage_fee(value)
            n_ok = None
            for n in range(1, 500):
                fee = r.late_fee_for_days(n)
                if fee <= Decimal(value) and fee + dmg > Decimal(value):
                    n_ok = n
                    break
            if n_ok is None:
                n_ok = n_cap
            late2 = r.grace("BRONZE") + (n_ok - 1) * DAY + MIN
            ch2 = r.expected_charges(value, late2, "BRONZE", damaged=True)
            out.append(Example(
                f"The same item (value {value}) is returned damaged at {_when(end + late2)} after "
                f"{_units(n_ok, 'late day')}. The late fee is reduced first and then the damage fee until the "
                f"total equals the item value: late_fee {_m(ch2.get('late_fee', Decimal('0.00')))}, damage_fee "
                f"{_m(ch2.get('damage_fee', Decimal('0.00')))}, total {_m(sum(ch2.values(), Decimal('0.00')))}.",
                _fn("test_examples_r10_late_and_damage_cap", [
                    *_setup(cat, value),
                    *_book_pick(start, end),
                    *_return_lines(end + late2, "    st = svc.return_item(bid, damaged=True)"),
                    f'    assert st.charges.get("late_fee") == {_dec(ch2.get("late_fee", Decimal("0.00")))}',
                    f'    assert st.charges.get("damage_fee") == {_dec(ch2.get("damage_fee", Decimal("0.00")))}',
                    f'    assert sum(st.charges.values(), Decimal("0.00")) == {_dec(Decimal(value))}',
                ]),
            ))
        else:
            n_ok = max(1, n_cap - 1)
            while r.late_fee_for_days(n_ok) > Decimal(value):
                n_ok -= 1
            late2 = r.grace("BRONZE") + (n_ok - 1) * DAY + MIN
            ch2 = r.expected_charges(value, late2, "BRONZE")
            out.append(Example(
                f"The same item (value {value}) is returned at {_when(end + late2)} after "
                f"{_units(n_ok, 'late day')}. The late fee is below the value, so it is charged unchanged: "
                f"late_fee {_m(ch2.get('late_fee', Decimal('0.00')))} and the total is below {value}.",
                _fn("test_examples_r10_below_cap", [
                    *_setup(cat, value),
                    *_book_pick(start, end),
                    *_return_lines(end + late2),
                    f'    assert st.charges.get("late_fee") == {_dec(ch2.get("late_fee", Decimal("0.00")))}',
                ]),
            ))
    else:
        for v, name in (("100.00", "small"), ("10000.00", "large")):
            fee = r.damage_fee(Decimal(v))
            out.append(Example(
                f"An item of category {cat} has the value {v}; damage costs {r.C['damage_pct']}% of it. A return "
                f"at {_when(end)} with damaged=True charges damage_fee {_m(fee)}, which never exceeds the item "
                f"value ({v}).",
                _fn(f"test_examples_r10_{name}", [
                    *_setup(cat, v),
                    *_book_pick(start, end),
                    *_return_lines(end, "    st = svc.return_item(bid, damaged=True)"),
                    f'    assert st.charges.get("damage_fee") == {_dec(fee)}',
                ]),
            ))
    return out


def _r11(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    (h1, p1), (h2, p2) = r.C["cancel"]
    start = _t0(r) + timedelta(days=80)
    end = start + 2 * DAY
    price = r.price(cat, start, end)
    out = []
    for hours, name in ((h1, "first"), (h2, "second"), (h2 - 1, "below")):
        now = start - timedelta(hours=hours)
        refund = r.refund(cat, start, end, notice=timedelta(hours=hours))
        pct = r.refund_pct(timedelta(hours=hours))
        out.append(Example(
            f"A BRONZE booking of category {cat} from {_when(start)} to {_when(end)} has the price {_m(price)}. "
            f"It is cancelled at {_when(now)}, a notice of exactly {hours} h; the refund is {_m(refund)} "
            f"({pct}% of the price).",
            _fn(f"test_examples_r11_{name}", [
                *_setup(cat, FAR),
                _clock(now),
                f'    bid = svc.book("M1", "I1", {_dt(start)}, {_dt(end)})',
                f'    assert svc.cancel(bid) == {_dec(refund)}',
            ]),
        ))
    return out


def _r22(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    dep = r.deposit(cat)
    start = _t0(r) + timedelta(days=90)
    end = start + DAY
    out = []
    if "R07" in r.S:
        cases = []
        late_small = r.grace("BRONZE") + MIN
        ch_small = r.expected_charges(FAR, late_small, "BRONZE")
        cases.append((1, late_small, ch_small))
        n_big = r.days_for_late_fee_over(dep)
        late_big = r.grace("BRONZE") + (n_big - 1) * DAY + MIN
        ch_big = r.expected_charges(FAR, late_big, "BRONZE")
        cases.append((n_big, late_big, ch_big))
        for i, (n, lateness, ch) in enumerate(cases, 1):
            refund, debt = r.settle(cat, ch)
            total = sum(ch.values(), Decimal("0.00"))
            out.append(Example(
                f"Category {cat} has the deposit {_m(dep)}. A BRONZE return at {_when(end + lateness)} is "
                f"{_units(n, 'late day')} late, so the charges are {_m(total)}; the deposit refund is "
                f"{_m(refund)} and the debt added is {_m(debt)}.",
                _fn(f"test_examples_r22_{i}", [
                    *_setup(cat, FAR),
                    *_book_pick(start, end),
                    *_return_lines(end + lateness),
                    f"    assert st.deposit_refund == {_dec(refund)}",
                    f"    assert st.debt_added == {_dec(debt)}",
                ]),
            ))
    else:
        for v, name in (("100.00", "covered"), ("10000.00", "shortfall")):
            ch = r.expected_charges(v, timedelta(0), damaged=True)
            refund, debt = r.settle(cat, ch)
            total = sum(ch.values(), Decimal("0.00"))
            out.append(Example(
                f"Category {cat} has the deposit {_m(dep)}. Returning a {v}-value item at {_when(end)} damaged "
                f"gives the charge {_m(total)}; the deposit refund is {_m(refund)} and the debt added is "
                f"{_m(debt)}.",
                _fn(f"test_examples_r22_{name}", [
                    *_setup(cat, v),
                    *_book_pick(start, end),
                    *_return_lines(end, "    st = svc.return_item(bid, damaged=True)"),
                    f"    assert st.deposit_refund == {_dec(refund)}",
                    f"    assert st.debt_added == {_dec(debt)}",
                ]),
            ))
    exact = None
    if "R09" in r.S:
        pct = Decimal(r.C["damage_pct"])
        val = (dep * 100 / pct).quantize(Decimal("0.01"))
        ch = r.expected_charges(str(val), timedelta(0), "BRONZE", damaged=True)
        if sum(ch.values(), Decimal("0.00")) == dep:
            exact = (str(val), timedelta(0), ch, True)
    elif "R07" in r.S:
        for n in range(1, 500):
            lateness = r.grace("BRONZE") + (n - 1) * DAY + MIN
            ch = r.expected_charges(FAR, lateness, "BRONZE")
            if sum(ch.values(), Decimal("0.00")) == dep:
                exact = (FAR, lateness, ch, False)
                break
    if exact is not None and len(out) < 3:
        value, lateness, ch, damaged = exact
        refund, debt = r.settle(cat, ch)
        total = sum(ch.values(), Decimal("0.00"))
        stmt = ("    st = svc.return_item(bid, damaged=True)" if damaged
                else "    st = svc.return_item(bid)")
        out.append(Example(
            f"Category {cat} has the deposit {_m(dep)}. A BRONZE return at {_when(end + lateness)} produces "
            f"charges of exactly {_m(total)}, equal to the deposit; the deposit refund is {_m(refund)} and the "
            f"debt added is {_m(debt)}.",
            _fn("test_examples_r22_exact_deposit", [
                *_setup(cat, value),
                *_book_pick(start, end),
                *_return_lines(end + lateness, stmt),
                f"    assert st.deposit_refund == {_dec(refund)}",
                f"    assert st.debt_added == {_dec(debt)}",
            ]),
        ))
    return out


# ---------------------------------------------------------------- R12-R32

def _r12(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    lim = r.limit("GOLD")
    start = _t0(r) + timedelta(days=2)
    end = start + DAY
    items = [f"I{i}" for i in range(1, lim + 2)]
    out = []

    lines = [f'    svc.add_item({_s(it)}, {_s(cat)}, {_s(FAR)})' for it in items]
    lines += ['    svc.add_member("M1", "Member One", "GOLD")', _clock(start - timedelta(hours=1))]
    for it in items[:lim]:
        lines.append(f'    svc.book("M1", {_s(it)}, {_dt(start)}, {_dt(end)})')
    lines += [
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.book("M1", {_s(items[lim])}, {_dt(start)}, {_dt(end)})',
        '    assert ei.value.code == "LIMIT_EXCEEDED"',
        f'    assert svc.member_status("M1").active_bookings == {lim}',
    ]
    out.append(Example(
        f"A GOLD member may have at most {lim} active bookings. Booking {lim} different items for the same period "
        f"{_when(start)} to {_when(end)} succeeds, and the next booking raises LIMIT_EXCEEDED.",
        _fn("test_examples_r12_limit", lines),
    ))

    lines = [f'    svc.add_item({_s(it)}, {_s(cat)}, {_s(FAR)})' for it in items]
    lines += ['    svc.add_member("M1", "Member One", "GOLD")', _clock(start - timedelta(hours=1))]
    lines.append(f'    first = svc.book("M1", {_s(items[0])}, {_dt(start)}, {_dt(end)})')
    for it in items[1:lim]:
        lines.append(f'    svc.book("M1", {_s(it)}, {_dt(start)}, {_dt(end)})')
    lines += [
        "    svc.cancel(first)",
        f'    svc.book("M1", {_s(items[lim])}, {_dt(start)}, {_dt(end)})',
        f'    assert svc.member_status("M1").active_bookings == {lim}',
    ]
    out.append(Example(
        f"A GOLD member with the limit of {lim} active bookings cancels one of them and can then book the "
        f"{lim + 1}th item; cancelling frees a slot.",
        _fn("test_examples_r12_cancel_frees", lines),
    ))
    return out


def _price_reaching(r: Rules, cat: str, tier: str, amount: Decimal) -> tuple[datetime, int, Decimal]:
    start = _t0(r) + timedelta(days=1)
    n = 1
    while r.price(cat, start, start + n * DAY, tier=tier) < amount:
        n += 1
    return start, n, r.price(cat, start, start + n * DAY, tier=tier)


def _r13(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    gold = Decimal(r.C["tier_thr"]["GOLD"])
    silver = Decimal(r.C["tier_thr"]["SILVER"])
    start, n, p = _price_reaching(r, cat, "BRONZE", gold)
    end = start + n * DAY
    upgraded = r.tier_from_payments("BRONZE", p)
    out = []

    lines = _setup(cat, FAR, "BRONZE") + [
        _clock(_t0(r)),
        f'    bid = svc.book("M1", "I1", {_dt(start)}, {_dt(end)})',
        f'    assert svc.booking(bid).price == {_dec(p)}',
        f'    assert svc.member_status("M1").tier == {_s(upgraded)}',
    ]
    out.append(Example(
        f"Tiers come from payments in the window: at now {_when(_t0(r))} a BRONZE member books category {cat} for "
        f"{n} rental days ({_when(start)} to {_when(end)}); the price {_m(p)} is at least the GOLD threshold "
        f"{_m(gold)} (SILVER starts at {_m(silver)}), so the member's tier becomes GOLD.",
        _fn("test_examples_r13_upgrade", lines),
    ))

    w = r.C["tier_window_days"]
    dropped = r.tier_from_payments("BRONZE", Decimal("0"))
    edge = _t0(r) + timedelta(days=w)
    lines = _setup(cat, FAR, "BRONZE") + [
        _clock(_t0(r)),
        f'    svc.book("M1", "I1", {_dt(start)}, {_dt(end)})',
        f'    assert svc.member_status("M1").tier == {_s(upgraded)}',
        f'    clock.set({_dt(edge - MIN)})',
        f'    assert svc.member_status("M1").tier == {_s(upgraded)}',
        f'    clock.advance(minutes=1)',
        f'    assert svc.member_status("M1").tier == {_s(dropped)}',
    ]
    out.append(Example(
        f"The payment is made at {_when(_t0(r))} and the window is the half-open ({w} days before now, now]. At now "
        f"{_when(edge - MIN)} the payment is still inside the window, so the tier is still GOLD; at "
        f"{_when(edge)} it is exactly {w} days old and outside the window, so the tier falls back to BRONZE.",
        _fn("test_examples_r13_window", lines),
    ))

    lines = _setup(cat, FAR, "SILVER") + [
        f'    assert svc.member_status("M1").tier == {_s(r.tier_from_payments("SILVER", Decimal("0")))}',
    ]
    out.append(Example(
        f"The base tier is a floor: a SILVER member with no payments in the window stays SILVER at "
        f"{_when(_t0(r))}, below the GOLD threshold {_m(gold)}.",
        _fn("test_examples_r13_base_floor", lines),
    ))
    return out


def _r14(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    n = r.C["susp"]["n"]
    days = r.C["susp"]["days"]
    out = []

    lines = ['    svc.add_member("M1", "Member One", "GOLD")']
    last = _t0(r)
    for k in range(n):
        block, last = _late_return_block(cat, r, f"L{k + 1}", 1 + 3 * k)
        lines += block + _pay_debt_lines()
    until = r.suspension_until(last)
    lines += [
        f'    svc.add_item("X", {_s(cat)}, {_s(FAR)})',
        f'    assert svc.member_status("M1").suspended_until == {_dt(until)}',
        '    assert "SUSPENDED" in [e.type for e in svc.events()]',
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.book("M1", "X", {_dt(last + DAY)}, {_dt(last + 2 * DAY)})',
        '    assert ei.value.code == "MEMBER_SUSPENDED"',
    ]
    out.append(Example(
        f"{n} late returns (each one day after end plus the GOLD grace period) within any "
        f"{r.C['susp']['window_days']}-day window give a {days}-day suspension starting at the return that "
        f"completed the series ({_when(last)}); until {_when(until)} booking raises MEMBER_SUSPENDED.",
        _fn("test_examples_r14_suspended", lines),
    ))

    lines = ['    svc.add_member("M1", "Member One", "GOLD")']
    for k in range(n):
        block, last = _late_return_block(cat, r, f"L{k + 1}", 1 + 3 * k)
        lines += block + _pay_debt_lines()
    lines += [
        f'    svc.add_item("X", {_s(cat)}, {_s(FAR)})',
        f"    clock.set({_dt(until)})",
        '    assert svc.member_status("M1").suspended_until is None',
        f'    svc.book("M1", "X", {_dt(until + DAY)}, {_dt(until + 2 * DAY)})',
    ]
    out.append(Example(
        f"The suspension period is half-open: after the {n} late returns that suspend the member until "
        f"{_when(until)}, at exactly {_when(until)} the member is no longer suspended and can book again.",
        _fn("test_examples_r14_ends", lines),
    ))
    return out


def _r15(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    limit = Decimal(r.C["debt_limit"])
    cent = Decimal("0.01")
    out = []
    if "R09" in r.S:
        dep = r.deposit(cat)
        pct = Decimal(r.C["damage_pct"])
        value = ((limit + dep + Decimal("1000.00")) * Decimal(100) / pct).quantize(Decimal("0.01"))
        fee = r.damage_fee(value)
        debt = r.settle(cat, {"damage_fee": fee})[1]
        start = _t0(r) + timedelta(days=1)
        end = start + DAY

        def prefix() -> list[str]:
            return [
                f'    svc.add_item("I1", {_s(cat)}, {_s(str(value))})',
                '    svc.add_member("M1", "Member One", "GOLD")',
                f'    bid = svc.book("M1", "I1", {_dt(start)}, {_dt(end)})',
                f"    clock.set({_dt(start)})",
                "    svc.pick_up(bid)",
                f"    clock.set({_dt(end)})",
                "    st = svc.return_item(bid, damaged=True)",
                f"    assert st.debt_added == {_dec(debt)}",
                f'    assert svc.member_status("M1").debt == {_dec(debt)}',
                f'    svc.add_item("X", {_s(cat)}, {_s(FAR)})',
                "    with pytest.raises(rental.DomainError) as ei:",
                f'        svc.book("M1", "X", {_dt(end + DAY)}, {_dt(end + 2 * DAY)})',
                '    assert ei.value.code == "DEBT_LIMIT"',
            ]

        lines = prefix() + [
            f'    svc.pay_debt("M1", {_dec(debt - limit)})',
            f'    assert svc.member_status("M1").debt == {_dec(limit)}',
            f'    svc.book("M1", "X", {_dt(end + DAY)}, {_dt(end + 2 * DAY)})',
        ]
        debt_note = (f"the deposit {_m(dep)} covers part of it, so the added debt is {_m(debt)}"
                     if "R22" in r.S else f"which becomes the debt {_m(debt)}")
        out.append(Example(
            f"The debt limit is {_m(limit)}. An item of category {cat} with value {value} is returned damaged, so "
            f"the {pct}% damage fee is {_m(fee)}, {debt_note}; the debt is above the limit, so booking "
            f"raises DEBT_LIMIT. Paying the debt down to exactly {_m(limit)} allows the booking.",
            _fn("test_examples_r15_damage", lines),
        ))

        just_over = limit + cent
        lines = prefix() + [
            f'    svc.pay_debt("M1", {_dec(debt - just_over)})',
            f'    assert svc.member_status("M1").debt == {_dec(just_over)}',
            "    with pytest.raises(rental.DomainError) as ei:",
            f'        svc.book("M1", "X", {_dt(end + DAY)}, {_dt(end + 2 * DAY)})',
            '    assert ei.value.code == "DEBT_LIMIT"',
            f'    svc.pay_debt("M1", {_dec(cent)})',
            f'    assert svc.member_status("M1").debt == {_dec(limit)}',
            f'    svc.book("M1", "X", {_dt(end + DAY)}, {_dt(end + 2 * DAY)})',
        ]
        out.append(Example(
            f"The limit is strict: a debt of exactly {_m(just_over)} (one cent above the limit {_m(limit)}) still "
            f"blocks a booking with DEBT_LIMIT; paying that last cent down to {_m(limit)} allows it.",
            _fn("test_examples_r15_cent", lines),
        ))
    else:
        n = r.days_for_debt_over(limit + cent, cat, "GOLD")
        lateness = r.grace("GOLD") + (n - 1) * DAY + MIN
        debt = r.settle(cat, r.expected_charges(FAR, lateness, "GOLD"))[1]
        start = _t0(r) + timedelta(days=1)
        end = start + DAY
        ret = end + lateness

        def prefix() -> list[str]:
            return _setup(cat, FAR, "GOLD") + [
                f'    bid = svc.book("M1", "I1", {_dt(start)}, {_dt(end)})',
                f"    clock.set({_dt(start)})",
                "    svc.pick_up(bid)",
                f"    clock.set({_dt(ret)})",
                "    st = svc.return_item(bid)",
                f"    assert st.debt_added == {_dec(debt)}",
                f'    svc.add_item("X", {_s(cat)}, {_s(FAR)})',
                "    with pytest.raises(rental.DomainError) as ei:",
                f'        svc.book("M1", "X", {_dt(ret + DAY)}, {_dt(ret + 2 * DAY)})',
                '    assert ei.value.code == "DEBT_LIMIT"',
            ]

        lines = prefix() + [
            f'    svc.pay_debt("M1", {_dec(debt - limit)})',
            f'    assert svc.member_status("M1").debt == {_dec(limit)}',
            f'    svc.book("M1", "X", {_dt(ret + DAY)}, {_dt(ret + 2 * DAY)})',
        ]
        out.append(Example(
            f"The debt limit is {_m(limit)}. A return at {_when(ret)} is {n} late days late, so the late fee "
            f"becomes the debt {_m(debt)}, which is above the limit; booking raises DEBT_LIMIT. Paying the debt "
            f"down to exactly {_m(limit)} allows the booking.",
            _fn("test_examples_r15_late", lines),
        ))

        just_over = limit + cent
        lines = prefix() + [
            f'    svc.pay_debt("M1", {_dec(debt - just_over)})',
            f'    assert svc.member_status("M1").debt == {_dec(just_over)}',
            "    with pytest.raises(rental.DomainError) as ei:",
            f'        svc.book("M1", "X", {_dt(ret + DAY)}, {_dt(ret + 2 * DAY)})',
            '    assert ei.value.code == "DEBT_LIMIT"',
            f'    svc.pay_debt("M1", {_dec(cent)})',
            f'    assert svc.member_status("M1").debt == {_dec(limit)}',
            f'    svc.book("M1", "X", {_dt(ret + DAY)}, {_dt(ret + 2 * DAY)})',
        ]
        out.append(Example(
            f"The limit is strict: a debt of exactly {_m(just_over)} (one cent above the limit {_m(limit)}) still "
            f"blocks a booking with DEBT_LIMIT; paying that last cent down to {_m(limit)} allows it.",
            _fn("test_examples_r15_cent", lines),
        ))
    return out


def _r16(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    s1 = _t0(r) + timedelta(days=2)
    e1 = s1 + DAY
    s2 = _t0(r) + timedelta(days=5)
    e2 = s2 + 4 * DAY
    old = r.price(cat, s1, e1, "GOLD")
    new = r.price(cat, s2, e2, "GOLD")
    lines = _setup(cat, FAR, "GOLD") + [
        f'    bid = svc.book("M1", "I1", {_dt(s1)}, {_dt(e1)})',
        f'    delta = svc.reschedule(bid, {_dt(s2)}, {_dt(e2)})',
        "    b = svc.booking(bid)",
        f"    assert (b.start, b.end, b.status) == ({_dt(s2)}, {_dt(e2)}, \"BOOKED\")",
        f"    assert b.price == {_dec(new)}",
        f"    assert delta == {_dec(new - old)}",
    ]
    out = [Example(
        f"A GOLD member books category {cat} from {_when(s1)} to {_when(e1)} (price {_m(old)}) and reschedules it "
        f"to {_when(s2)} to {_when(e2)}; the new price is {_m(new)} and the returned difference is {_m(new - old)}.",
        _fn("test_examples_r16_positive", lines),
    )]

    s3 = _t0(r) + timedelta(days=2)
    e3 = s3 + 4 * DAY
    e4 = s3 + DAY
    old2 = r.price(cat, s3, e3, "GOLD")
    new2 = r.price(cat, s3, e4, "GOLD")
    lines = _setup(cat, FAR, "GOLD") + [
        f'    bid = svc.book("M1", "I1", {_dt(s3)}, {_dt(e3)})',
        f'    delta = svc.reschedule(bid, {_dt(s3)}, {_dt(e4)})',
        f"    assert delta == {_dec(new2 - old2)}",
        f"    assert svc.booking(bid).price == {_dec(new2)}",
    ]
    out.append(Example(
        f"A GOLD member shortens category {cat} from {_when(s3)} to {_when(e3)} ({_m(old2)}) to "
        f"{_when(s3)} to {_when(e4)} ({_m(new2)}); the returned difference is negative, {_m(new2 - old2)}.",
        _fn("test_examples_r16_negative", lines),
    ))
    return out


def _r17(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    buf = r.buffer()
    out = []

    t2 = _t0(r) + timedelta(days=2)
    t3 = t2 + DAY
    t4 = t3 + DAY
    lines = _setup(cat, FAR, "GOLD") + [
        '    svc.add_member("M2", "Member Two", "GOLD")',
        f'    svc.book("M1", "I1", {_dt(t2)}, {_dt(t3)})',
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.book("M2", "I1", {_dt(t3)}, {_dt(t4)})',
        '    assert ei.value.code == "ITEM_UNAVAILABLE"',
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.book("M2", "I1", {_dt(t3 + buf - MIN)}, {_dt(t4)})',
        '    assert ei.value.code == "ITEM_UNAVAILABLE"',
        f'    svc.book("M2", "I1", {_dt(t3 + buf)}, {_dt(t4)})',
    ]
    out.append(Example(
        f"After every booking the item needs a {r.C['buffer_h']} h buffer. A GOLD member books category {cat} "
        f"from {_when(t2)} to {_when(t3)}; a booking starting at {_when(t3)} or at {_when(t3 + buf - MIN)} is "
        f"unavailable, while one starting exactly at {_when(t3 + buf)} is allowed.",
        _fn("test_examples_r17_after_end", lines),
    ))

    t5 = _t0(r) + timedelta(days=5)
    t6 = t5 + DAY
    t4b = t5 - DAY
    lines = _setup(cat, FAR, "GOLD") + [
        '    svc.add_member("M2", "Member Two", "GOLD")',
        f'    svc.book("M1", "I1", {_dt(t5)}, {_dt(t6)})',
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.book("M2", "I1", {_dt(t4b)}, {_dt(t5 - buf + MIN)})',
        '    assert ei.value.code == "ITEM_UNAVAILABLE"',
        f'    svc.book("M2", "I1", {_dt(t4b)}, {_dt(t5 - buf)})',
    ]
    out.append(Example(
        f"The buffer also applies before the next booking: with a {r.C['buffer_h']} h buffer and an existing "
        f"booking from {_when(t5)} to {_when(t6)}, a booking ending at {_when(t5 - buf + MIN)} is unavailable and "
        f"one ending exactly at {_when(t5 - buf)} is allowed.",
        _fn("test_examples_r17_before_start", lines),
    ))
    return out


def _r18(r: Rules) -> list[Example]:
    cats = _cats(r)
    cat1, cat2 = cats[0], cats[1]
    s = _t0(r) + timedelta(days=2)
    e = s + 2 * DAY
    p1 = r.price(cat1, s, e, "GOLD")
    p2 = r.price(cat2, s, e, "GOLD")
    lines = [
        f'    svc.add_item("I1", {_s(cat1)}, {_s(FAR)})',
        f'    svc.add_item("I2", {_s(cat2)}, {_s(FAR)})',
        '    svc.add_member("M1", "Member One", "GOLD")',
        '    svc.add_bundle("K", ["I2", "I1"])',
        f'    ids = svc.book_bundle("M1", "K", {_dt(s)}, {_dt(e)})',
        '    assert [svc.booking(b).item_id for b in ids] == ["I2", "I1"]',
        f'    assert svc.booking(ids[0]).price == {_dec(p2)}',
        f'    assert svc.booking(ids[1]).price == {_dec(p1)}',
    ]
    out = [Example(
        f"A bundle [I2, I1] of categories {cat2} and {cat1} is booked from {_when(s)} to {_when(e)}; the booking ids "
        f"come in bundle order and each item is priced separately ({_m(p2)} and {_m(p1)} for a GOLD member).",
        _fn("test_examples_r18_prices", lines),
    )]

    lines = [
        f'    svc.add_item("I1", {_s(cat1)}, {_s(FAR)})',
        f'    svc.add_item("I2", {_s(cat2)}, {_s(FAR)})',
        "    with pytest.raises(rental.DomainError) as ei:",
        '        svc.add_bundle("K", ["I1"])',
        '    assert ei.value.code == "INVALID_ARGUMENT"',
        "    with pytest.raises(rental.DomainError) as ei:",
        '        svc.add_bundle("K", ["I1", "I1"])',
        '    assert ei.value.code == "INVALID_ARGUMENT"',
    ]
    out.append(Example(
        "A bundle needs at least two distinct existing items: one item or the same item twice raises "
        "INVALID_ARGUMENT.",
        _fn("test_examples_r18_validation", lines),
    ))

    lines = [
        f'    svc.add_item("I1", {_s(cat1)}, {_s(FAR)})',
        f'    svc.add_item("I2", {_s(cat2)}, {_s(FAR)})',
        '    svc.add_member("M1", "Member One", "GOLD")',
        '    svc.add_member("M2", "Member Two", "GOLD")',
        '    svc.add_bundle("K", ["I1", "I2"])',
        f'    svc.book("M2", "I2", {_dt(s)}, {_dt(e)})',
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.book_bundle("M1", "K", {_dt(s)}, {_dt(e)})',
        '    assert ei.value.code == "ITEM_UNAVAILABLE"',
        '    assert svc.member_status("M1").active_bookings == 0',
    ]
    out.append(Example(
        f"A bundle is all-or-nothing: when one of its items is already booked for {_when(s)} to {_when(e)}, "
        f"book_bundle raises ITEM_UNAVAILABLE and the member has no new bookings.",
        _fn("test_examples_r18_atomic", lines),
    ))
    return out


def _r19(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    out = []
    s = _t0(r) + timedelta(days=2)
    e = _t0(r) + timedelta(days=5)
    ws, we = _t0(r) + timedelta(days=3), _t0(r) + timedelta(days=4)
    p = r.price(cat, ws, we, "GOLD")
    lines = [
        f'    svc.add_item("I1", {_s(cat)}, {_s(FAR)})',
        '    svc.add_member("M1", "Holder", "GOLD")',
        '    svc.add_member("W1", "Waiter", "GOLD")',
        f'    b = svc.book("M1", "I1", {_dt(s)}, {_dt(e)})',
        f'    assert svc.join_waitlist("W1", "I1", {_dt(ws)}, {_dt(we)}) == 1',
        "    svc.cancel(b)",
        '    autos = [e for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")]',
        '    assert len(autos) == 1 and autos[0].data["member_id"] == "W1"',
        '    nb = autos[0].data["booking_id"]',
        "    bk = svc.booking(nb)",
        f"    assert (bk.member_id, bk.start, bk.end, bk.status) == (\"W1\", {_dt(ws)}, {_dt(we)}, \"BOOKED\")",
        f"    assert bk.price == {_dec(p)}",
        '    types = [e.type for e in svc.events()]',
        '    i = types.index("BOOKED", types.index("CANCELLED"))',
        '    assert types[i + 1] == "NOTIFICATION"',
        '    assert svc.events()[i + 1].data["kind"] == "waitlist"',
    ]
    out.append(Example(
        f"With item I1 busy from {_when(s)} to {_when(e)}, W1 joins the waitlist for {_when(ws)} to {_when(we)} and "
        f"gets position 1. Cancelling the holder's booking auto-books W1 at the price {_m(p)} and records BOOKED "
        f"(auto) followed by a waitlist NOTIFICATION.",
        _fn("test_examples_r19_auto", lines),
    ))

    lines = [
        f'    svc.add_item("I1", {_s(cat)}, {_s(FAR)})',
        '    svc.add_member("W1", "Waiter", "GOLD")',
        f'    svc.join_waitlist("W1", "I1", {_dt(ws)}, {_dt(we)})',
    ]
    out.append(Example(
        f"The waitlist is only for unavailable periods: the item is free from {_when(ws)} to {_when(we)}, so "
        f"join_waitlist raises INVALID_STATE.",
        _fn("test_examples_r19_free", [
            f'    svc.add_item("I1", {_s(cat)}, {_s(FAR)})',
            '    svc.add_member("W1", "Waiter", "GOLD")',
            "    with pytest.raises(rental.DomainError) as ei:",
            f'        svc.join_waitlist("W1", "I1", {_dt(ws)}, {_dt(we)})',
            '    assert ei.value.code == "INVALID_STATE"',
        ]),
    ))
    return out


def _r20(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    k = r.C["maint"]["k"]
    out = []

    def cycles(item: str, count: int) -> tuple[list[str], datetime | None]:
        lines: list[str] = []
        last = None
        for j in range(count):
            s = _t0(r) + timedelta(days=1 + 3 * j)
            e = s + DAY
            ret = e - timedelta(hours=1)
            lines += [
                f'    bid = svc.book("M1", {_s(item)}, {_dt(s)}, {_dt(e)})',
                f"    clock.set({_dt(s)})",
                "    svc.pick_up(bid)",
                f"    clock.set({_dt(ret)})",
                "    svc.return_item(bid)",
            ]
            last = ret
        return lines, last

    lines = _setup(cat, FAR, "GOLD") + ['    svc.add_member("M2", "Member Two", "GOLD")']
    block, last = cycles("I1", k)
    lines += block
    until = r.maintenance_until(last)
    lines += [
        '    assert svc.item_status("I1") == "MAINTENANCE"',
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.book("M2", "I1", {_dt(until - MIN)}, {_dt(until + DAY)})',
        '    assert ei.value.code == "ITEM_UNAVAILABLE"',
        f"    clock.set({_dt(until)})",
        '    assert svc.item_status("I1") == "AVAILABLE"',
        f'    svc.book("M2", "I1", {_dt(until)}, {_dt(until + DAY)})',
        '    e = [x for x in svc.events() if x.type == "MAINTENANCE_STARTED"][0]',
        f'    assert e.data["until"] == {_dt(until)}',
    ]
    out.append(Example(
        f"After every {k} returns an item goes into maintenance for {r.C['maint']['h']} h. The {k}-th cycle ends at "
        f"{_when(last)}; until {_when(until)} the item is in MAINTENANCE and booking is unavailable, while at "
        f"exactly {_when(until)} it is AVAILABLE again.",
        _fn("test_examples_r20_maintenance", lines),
    ))

    lines = _setup(cat, FAR, "GOLD") + [f'    svc.add_item("I2", {_s(cat)}, {_s(FAR)})']
    block, _ = cycles("I2", k - 1)
    lines += block + ['    assert svc.item_status("I2") == "AVAILABLE"']
    out.append(Example(
        f"Maintenance starts only after {k} returns: {k - 1} returns of item I2 leave it AVAILABLE.",
        _fn("test_examples_r20_below", lines),
    ))
    return out


def _r21(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    s = _t0(r) + timedelta(days=1)
    e = s + 8 * DAY
    exp = r.price_lines(cat, s, e, "SILVER")
    total = r.price(cat, s, e, "SILVER")
    expected = "[" + ", ".join(f'({_s(k)}, {_dec(exp[k])})' for k in ORDER if k in exp) + "]"
    lines = _setup(cat, FAR, "SILVER") + [
        f'    bid = svc.book("M1", "I1", {_dt(s)}, {_dt(e)})',
        "    inv = svc.invoice(bid)",
        f'    assert [(l.kind, l.amount) for l in inv.lines] == {expected}',
        f"    assert inv.total == {_dec(total)}",
    ]
    kind_lines = " + ".join(f"{k} {_m(exp[k])}" for k in ORDER if k in exp)
    out = [Example(
        f"The invoice of a SILVER booking of category {cat} from {_when(s)} to {_when(e)} lists the price lines in "
        f"order ({kind_lines}) and its total is {_m(total)}.",
        _fn("test_examples_r21_lines", lines),
    )]

    lines = [
        "    with pytest.raises(rental.DomainError) as ei:",
        '        svc.invoice("B99")',
        '    assert ei.value.code == "NOT_FOUND"',
    ]
    out.append(Example(
        "An invoice for an unknown booking id raises NOT_FOUND.",
        _fn("test_examples_r21_unknown", lines),
    ))

    if "R07" in r.S:
        start = _t0(r) + timedelta(days=2)
        end = start + DAY
        lateness = r.grace("GOLD") + 2 * DAY
        ret = end + lateness
        fee = r.expected_charges(FAR, lateness, "GOLD").get("late_fee", Decimal("0.00"))
        price = r.price(cat, start, end, "GOLD")
        lines = _setup(cat, FAR, "GOLD") + [
            f'    bid = svc.book("M1", "I1", {_dt(start)}, {_dt(end)})',
            f"    clock.set({_dt(start)})",
            "    svc.pick_up(bid)",
            f"    clock.set({_dt(ret)})",
            "    st = svc.return_item(bid)",
            "    inv = svc.invoice(bid)",
            '    assert inv.lines[-1].kind == "late_fee"',
            f'    assert inv.lines[-1].amount == {_dec(fee)}',
            f"    assert inv.total == {_dec(price + fee)}",
        ]
        out.append(Example(
            f"After a return at {_when(ret)} with the late_fee charge {_m(fee)}, the invoice ends with the late_fee "
            f"line and its total is the price {_m(price)} plus the charge.",
            _fn("test_examples_r21_charges", lines),
        ))
    return out


def _r23(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    start = _t0(r) + timedelta(days=10)
    end = start + 2 * DAY
    price = r.price(cat, start, end)
    h1 = r.C["cancel"][0][0]
    notice = timedelta(hours=h1) if "R11" in r.S else timedelta(0)
    now = start - notice
    refund = r.refund(cat, start, end, notice=notice)
    lines = _setup(cat, FAR) + [
        _clock(now),
        f'    bid = svc.book("M1", "I1", {_dt(start)}, {_dt(end)})',
        f"    assert svc.cancel(bid) == {_dec(refund)}",
        "    notes = svc.credit_notes(bid)",
        "    assert len(notes) == 1",
        '    assert notes[0].amount == -' + _dec(refund),
        '    assert notes[0].reason == "cancellation"',
    ]
    out = [Example(
        f"A BRONZE booking of category {cat} from {_when(start)} to {_when(end)} (price {_m(price)}) is cancelled "
        f"at {_when(now)} with the refund {_m(refund)}; one credit note is issued for the negative amount "
        f"{-refund:.2f}.",
        _fn("test_examples_r23_cancel", lines),
    )]

    lines = _setup(cat, FAR) + [
        f'    bid = svc.book("M1", "I1", {_dt(start)}, {_dt(end)})',
        "    assert svc.credit_notes(bid) == []",
    ]
    out.append(Example(
        "A booked but not refunded booking has no credit notes yet: credit_notes returns an empty list.",
        _fn("test_examples_r23_none", lines),
    ))

    if "R11" in r.S:
        h2 = r.C["cancel"][1][0]
        late_notice = timedelta(hours=h2 - 1)
        late_now = start - late_notice
        lines = _setup(cat, FAR) + [
            _clock(late_now),
            f'    bid = svc.book("M1", "I1", {_dt(start)}, {_dt(end)})',
            '    assert svc.cancel(bid) == Decimal("0.00")',
            "    assert svc.credit_notes(bid) == []",
        ]
        out.append(Example(
            f"A refund of 0 issues no credit note: cancelling at {_when(late_now)} gives less than the "
            f"{h2} h notice, so the refund is 0.00 and credit_notes stays empty.",
            _fn("test_examples_r23_zero", lines),
        ))
    return out


def _r24(r: Rules) -> list[Example]:
    cats = _cats(r)
    cat1, cat2 = cats[0], cats[1]
    s = _t0(r) + timedelta(days=1)
    p1 = r.price(cat1, s, s + 2 * DAY)
    p2 = r.price(cat2, s, s + DAY)
    month = (_t0(r).year, _t0(r).month)
    lines = [
        f'    svc.add_item("A", {_s(cat1)}, {_s(FAR)})',
        f'    svc.add_item("B", {_s(cat2)}, {_s(FAR)})',
        '    svc.add_member("M1", "One")',
        '    svc.add_member("M2", "Two")',
        f'    svc.book("M1", "A", {_dt(s)}, {_dt(s + 2 * DAY)})',
        f'    svc.book("M2", "B", {_dt(s)}, {_dt(s + DAY)})',
        f'    rep = svc.report("revenue", {month!r})',
        f'    assert rep[{_s(cat1)}] == {_dec(p1)} and rep[{_s(cat2)}] == {_dec(p2)}',
        f'    assert set(rep) == {{{_s(cat1)}, {_s(cat2)}}}',
    ]
    out = [Example(
        f"Revenue of {month[0]}-{month[1]:02d} groups booking prices by category: a {cat1} booking priced {_m(p1)} "
        f"and a {cat2} booking priced {_m(p2)} appear under their categories.",
        _fn("test_examples_r24_by_category", lines),
    )]

    start = _t0(r) + timedelta(days=80)
    end = start + DAY
    price = r.price(cat1, start, end)
    refund_month_day = _t0(r).replace(day=1) + timedelta(days=40)
    refund_month = (refund_month_day.year, refund_month_day.month)
    refund = r.refund(cat1, start, end, notice=start - refund_month_day)
    lines = [
        f'    svc.add_item("A", {_s(cat1)}, {_s(FAR)})',
        '    svc.add_member("M1", "One")',
        f'    bid = svc.book("M1", "A", {_dt(start)}, {_dt(end)})',
        f"    clock.set({_dt(refund_month_day)})",
        f"    assert svc.cancel(bid) == {_dec(refund)}",
        f'    assert svc.report("revenue", {month!r})[{_s(cat1)}] == {_dec(price)}',
        f'    assert svc.report("revenue", {refund_month!r})[{_s(cat1)}] == {_dec(-refund)}',
    ]
    out.append(Example(
        f"A booking priced {_m(price)} is revenue in {month[0]}-{month[1]:02d}; its refund {_m(refund)} at "
        f"{_when(refund_month_day)} is negative revenue in {refund_month[0]}-{refund_month[1]:02d}.",
        _fn("test_examples_r24_refund_month", lines),
    ))
    return out


def _r25(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    t1 = _t0(r) + timedelta(days=1)
    t2 = t1 + DAY
    ret = t1 + timedelta(hours=12)
    u = r.utilization([(t1, ret)], t1, t2)
    zero = r.utilization([], t1, t2)
    lines = [
        f'    svc.add_item("I1", {_s(cat)}, {_s(FAR)})',
        f'    svc.add_item("I2", {_s(cat)}, {_s(FAR)})',
        '    svc.add_member("M1", "Member One", "GOLD")',
        f'    bid = svc.book("M1", "I1", {_dt(t1)}, {_dt(t2)})',
        f"    clock.set({_dt(t1)})",
        "    svc.pick_up(bid)",
        f"    clock.set({_dt(ret)})",
        "    svc.return_item(bid)",
        f'    rep = svc.report("utilization", ({_dt(t1)}, {_dt(t2)}))',
        f'    assert rep["I1"] == {_dec4(u)} and rep["I2"] == {_dec4(zero)}',
    ]
    out = [Example(
        f"Utilization of {_when(t1)} to {_when(t2)} is the rented fraction: I1 is picked up at {_when(t1)} and "
        f"returned at {_when(ret)}, so its fraction is {u}; I2 was never rented, so its fraction is {zero}.",
        _fn("test_examples_r25_half_day", lines),
    )]

    t5 = t1 + 4 * DAY
    now = t1 + timedelta(hours=8)
    u2 = r.utilization([(t1, now)], t1, t2)
    lines = [
        f'    svc.add_item("I1", {_s(cat)}, {_s(FAR)})',
        '    svc.add_member("M1", "Member One", "GOLD")',
        f'    bid = svc.book("M1", "I1", {_dt(t1)}, {_dt(t5)})',
        f"    clock.set({_dt(t1)})",
        "    svc.pick_up(bid)",
        f"    clock.set({_dt(now)})",
        f'    rep = svc.report("utilization", ({_dt(t1)}, {_dt(t2)}))',
        f'    assert rep["I1"] == {_dec4(u2)}',
    ]
    out.append(Example(
        f"An item not yet returned counts from pick-up to now: I1 is picked up at {_when(t1)} and still out at "
        f"{_when(now)}, so its utilization of {_when(t1)} to {_when(t2)} is {u2}.",
        _fn("test_examples_r25_ongoing", lines),
    ))
    return out


def _r26(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    n = r.C["top_n"]
    start = _t0(r) + timedelta(days=2)
    pairs: list[tuple[str, Decimal]] = []
    lines: list[str] = []
    for i in range(n + 2):
        lines.append(f'    svc.add_item({_s(f"I{i}")}, {_s(cat)}, {_s(FAR)})')
        lines.append(f'    svc.add_member({_s(f"M{i}")}, {_s(f"Member {i}")}, "GOLD")')
    for i in range(n + 2):
        days = i % 3 + 1
        p = r.price(cat, start, start + days * DAY, "GOLD")
        pairs.append((f"M{i}", p))
        lines += [
            f'    svc.book({_s(f"M{i}")}, {_s(f"I{i}")}, {_dt(start)}, {_dt(start + days * DAY)})',
            f'    assert svc.booking("B{i + 1}").price == {_dec(p)}',
        ]
    expected = r.top_members(pairs, n)
    exp_src = "[" + ", ".join(f'({_s(m)}, {_dec(a)})' for m, a in expected) + "]"
    lines += [
        f'    assert svc.report("top_members", ({_dt(_t0(r))}, {_dt(_t0(r) + DAY)})) == {exp_src}',
    ]
    ranking = "; ".join(f"{m} {_m(a)}" for m, a in expected)
    out = [Example(
        f"The top_members report of {_when(_t0(r))} to {_when(_t0(r) + DAY)} ranks at most {n} members by payments "
        f"descending and then member id ascending: {ranking}.",
        _fn("test_examples_r26_ranking", lines),
    )]

    p0 = r.price(cat, start, start + DAY, "GOLD")
    lines = [
        f'    svc.add_item("I0", {_s(cat)}, {_s(FAR)})',
        '    svc.add_member("M0", "Zero", "GOLD")',
        '    svc.add_member("M1", "One", "GOLD")',
        f'    svc.book("M1", "I0", {_dt(start)}, {_dt(start + DAY)})',
        f'    assert svc.report("top_members", ({_dt(_t0(r))}, {_dt(_t0(r) + DAY)})) == '
        f'[("M1", {_dec(p0)})]',
    ]
    out.append(Example(
        f"Members with zero payments are not listed: M0 never pays, so the report contains only M1 with {_m(p0)}.",
        _fn("test_examples_r26_zero", lines),
    ))
    return out


def _r27(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    g = r.grace("GOLD")
    t1 = _t0(r) + timedelta(days=1)
    t2 = t1 + DAY
    t3 = t2 + DAY
    lines = []
    for i, (a, b) in enumerate(((t1, t3), (t1, t2), (t1, t2)), 3):
        lines.append(f'    svc.add_item({_s(f"I{i}")}, {_s(cat)}, {_s(FAR)})')
        lines.append(f'    svc.add_member({_s(f"M{i}")}, {_s(f"Member {i}")}, "GOLD")')
    for i, (a, b) in enumerate(((t1, t3), (t1, t2), (t1, t2)), 3):
        lines += [
            f'    bid{i} = svc.book({_s(f"M{i}")}, {_s(f"I{i}")}, {_dt(a)}, {_dt(b)})',
        ]
    lines.append(f"    clock.set({_dt(t1)})")
    for i in range(3, 6):
        lines.append(f"    svc.pick_up(bid{i})")
    lines += [
        f"    clock.set({_dt(t2 + g)})",
        '    assert svc.report("overdue", None) == []',
        f"    clock.set({_dt(t2 + g + MIN)})",
        '    assert svc.report("overdue", None) == [bid4, bid5]',
    ]
    out = [Example(
        f"With the GOLD grace period of {g.total_seconds() / 3600:g} h, a booking ending at {_when(t2)} is not "
        f"overdue at exactly {_when(t2 + g)} and becomes overdue one minute later.",
        _fn("test_examples_r27_grace", lines),
    )]

    lines = []
    for i, (a, b) in enumerate(((t1, t3), (t1, t2), (t1, t2)), 3):
        lines.append(f'    svc.add_item({_s(f"I{i}")}, {_s(cat)}, {_s(FAR)})')
        lines.append(f'    svc.add_member({_s(f"M{i}")}, {_s(f"Member {i}")}, "GOLD")')
    for i, (a, b) in enumerate(((t1, t3), (t1, t2), (t1, t2)), 3):
        lines.append(f'    bid{i} = svc.book({_s(f"M{i}")}, {_s(f"I{i}")}, {_dt(a)}, {_dt(b)})')
    lines.append(f"    clock.set({_dt(t1)})")
    for i in range(3, 6):
        lines.append(f"    svc.pick_up(bid{i})")
    lines += [
        f"    clock.set({_dt(t3 + g + MIN)})",
        '    assert svc.report("overdue", None) == [bid4, bid5, bid3]',
        "    svc.return_item(bid4)",
        '    assert svc.report("overdue", None) == [bid5, bid3]',
    ]
    out.append(Example(
        f"The overdue list is sorted by end and then by booking id: at {_when(t3 + g + MIN)} the order is "
        f"[bid4, bid5, bid3], and returning bid4 removes it.",
        _fn("test_examples_r27_sorted", lines),
    ))
    return out


def _r28(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    t1 = _t0(r) + timedelta(days=1)
    t3 = t1 + 2 * DAY
    ra = r.reminder_at(t3)
    lines = _setup(cat, FAR) + [
        f'    bid = svc.book("M1", "I1", {_dt(t1)}, {_dt(t3)})',
        f"    clock.set({_dt(t1)})",
        "    svc.pick_up(bid)",
        f"    clock.set({_dt(ra - MIN)})",
        "    svc.tick()",
        '    assert not [e for e in svc.events() if e.type == "NOTIFICATION"]',
        f"    clock.set({_dt(ra)})",
        "    svc.tick()",
        "    svc.tick()",
        '    notes = [e for e in svc.events() if e.type == "NOTIFICATION"]',
        "    assert len(notes) == 1",
        f'    assert notes[0].data == {{"member_id": "M1", "kind": "reminder", "booking_id": bid}}',
    ]
    out = [Example(
        f"A reminder is due when end - {r.C['remind_h']} h <= now: for a booking ending at {_when(t3)} the "
        f"threshold is {_when(ra)}; tick before it sends nothing, and at exactly {_when(ra)} one reminder is sent, "
        f"at most once.",
        _fn("test_examples_r28_once", lines),
    )]

    lines = _setup(cat, FAR) + [
        '    svc.add_member("M2", "Member Two", "GOLD")',
        f'    svc.add_item("I2", {_s(cat)}, {_s(FAR)})',
        f'    svc.book("M1", "I1", {_dt(t1)}, {_dt(t3)})',
        f'    b2 = svc.book("M2", "I2", {_dt(t1)}, {_dt(t3)})',
        f"    clock.set({_dt(t1)})",
        "    svc.pick_up(b2)",
        f"    clock.set({_dt(t3 - MIN)})",
        "    svc.tick()",
        '    notes = [e.data["booking_id"] for e in svc.events() if e.type == "NOTIFICATION"]',
        "    assert notes == [b2]",
    ]
    out.append(Example(
        f"Only picked-up bookings are reminded: at {_when(t3 - MIN)} the picked-up booking b2 is reminded, while "
        f"the still BOOKED (not picked up) booking is not.",
        _fn("test_examples_r28_picked", lines),
    ))
    return out


def _r29(r: Rules) -> list[Example]:
    allowed = [k for k, req in (("reminder", "R28"), ("waitlist", "R19")) if req in r.S]
    chosen = allowed
    lines = _setup(_first_cat(r), FAR, "GOLD") + [
        f'    svc.set_notifications("M1", set({chosen!r}))',
        "    e = svc.events()[-1]",
        '    assert e.type == "NOTIFICATIONS_SET"',
        f'    assert e.data["kinds"] == {sorted(chosen)!r}',
    ]
    out = [Example(
        f"set_notifications stores the kinds and records NOTIFICATIONS_SET with the sorted list: "
        f"setting {sorted(chosen)} gives {sorted(chosen)}.",
        _fn("test_examples_r29_set", lines),
    )]

    if "R28" in r.S:
        cat = _first_cat(r)
        t1 = _t0(r) + timedelta(days=1)
        t2 = t1 + DAY
        lines = _setup(cat, FAR) + [
            "    svc.set_notifications(\"M1\", set())",
            f'    bid = svc.book("M1", "I1", {_dt(t1)}, {_dt(t2)})',
            f"    clock.set({_dt(t1)})",
            "    svc.pick_up(bid)",
            f"    clock.set({_dt(t2 - MIN)})",
            "    svc.tick()",
            '    assert not [e for e in svc.events() if e.type == "NOTIFICATION"]',
        ]
        out.append(Example(
            "A disabled notification kind is not recorded: with all kinds disabled, tick sends no NOTIFICATION "
            "even though the reminder is due.",
            _fn("test_examples_r29_disabled", lines),
        ))
    else:
        cat = _first_cat(r)
        t1 = _t0(r) + timedelta(days=2)
        t2 = t1 + 2 * DAY
        ws, we = t1 + DAY, t1 + 2 * DAY
        lines = [
            f'    svc.add_item("I1", {_s(cat)}, {_s(FAR)})',
            '    svc.add_member("H", "Holder", "GOLD")',
            '    svc.add_member("W", "Waiter", "GOLD")',
            f'    b = svc.book("H", "I1", {_dt(t1)}, {_dt(t2)})',
            '    svc.set_notifications("W", set())',
            f'    svc.join_waitlist("W", "I1", {_dt(ws)}, {_dt(we)})',
            "    svc.cancel(b)",
            '    assert [e.data["member_id"] for e in svc.events() if e.type == "BOOKED" and e.data.get("auto")] == ["W"]',
            '    assert not [e for e in svc.events() if e.type == "NOTIFICATION"]',
        ]
        out.append(Example(
            "A disabled waitlist notification still lets the automatic booking happen, but no NOTIFICATION event "
            "is recorded.",
            _fn("test_examples_r29_disabled", lines),
        ))

    lines = _setup(_first_cat(r), FAR, "GOLD") + [
        "    with pytest.raises(rental.DomainError) as ei:",
        '        svc.set_notifications("M1", {"carrier_pigeon"})',
        '    assert ei.value.code == "INVALID_ARGUMENT"',
        "    with pytest.raises(rental.DomainError) as ei:",
        '        svc.set_notifications("X", set())',
        '    assert ei.value.code == "NOT_FOUND"',
    ]
    out.append(Example(
        "An unknown notification kind raises INVALID_ARGUMENT and an unknown member raises NOT_FOUND.",
        _fn("test_examples_r29_errors", lines),
    ))
    return out


def _r30(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    b0 = r.C["branches"][0]
    b1 = r.C["branches"][1]
    b2 = r.C["branches"][2]
    start = _t0(r) + timedelta(days=1)
    end = start + DAY
    lines = [
        f'    svc.add_item("I1", {_s(cat)}, {_s(FAR)}, branch_id={_s(b1)})',
        f'    svc.add_member("M1", "Member One", "GOLD", branch_id={_s(b1)})',
        f'    svc.add_member("M2", "Member Two", "GOLD", branch_id={_s(b2)})',
        '    svc.add_member("M3", "Member Three", "GOLD")',
        f'    svc.book("M1", "I1", {_dt(start)}, {_dt(end)})',
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.book("M2", "I1", {_dt(start + DAY)}, {_dt(end + DAY)})',
        '    assert ei.value.code == "WRONG_BRANCH"',
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.book("M3", "I1", {_dt(start + DAY)}, {_dt(end + DAY)})',
        '    assert ei.value.code == "WRONG_BRANCH"',
        f'    assert svc.item_branch("I1") == {_s(b1)}',
    ]
    out = [Example(
        f"Items and members have branches. Item I1 and member M1 are in branch {b1}, so M1 can book; members from "
        f"{b2} or from the default branch {b0} get WRONG_BRANCH.",
        _fn("test_examples_r30_same", lines),
    )]

    lines = [
        f'    svc.add_item("I1", {_s(cat)}, {_s(FAR)})',
        f'    assert svc.item_branch("I1") == {_s(b0)}',
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.add_item("I2", {_s(cat)}, {_s(FAR)}, branch_id="nowhere")',
        '    assert ei.value.code == "NOT_FOUND"',
        "    with pytest.raises(rental.DomainError) as ei:",
        '        svc.add_member("M9", "Nine", branch_id="nowhere")',
        '    assert ei.value.code == "NOT_FOUND"',
    ]
    out.append(Example(
        f"The default branch is {b0}; an unknown branch id raises NOT_FOUND.",
        _fn("test_examples_r30_default", lines),
    ))
    return out


def _r31(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    b0 = r.C["branches"][0]
    b1 = r.C["branches"][1]
    until = r.transfer_until(_t0(r))
    lines = [
        f'    svc.add_item("I1", {_s(cat)}, {_s(FAR)})',
        f'    svc.add_member("M1", "Member One", "GOLD", branch_id={_s(b1)})',
        f'    svc.transfer_item("I1", {_s(b1)})',
        f'    assert svc.item_branch("I1") == {_s(b1)}',
        '    assert svc.item_status("I1") == "IN_TRANSIT"',
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.book("M1", "I1", {_dt(until - MIN)}, {_dt(until + DAY)})',
        '    assert ei.value.code == "ITEM_UNAVAILABLE"',
        f'    svc.book("M1", "I1", {_dt(until)}, {_dt(until + DAY)})',
        '    e = [x for x in svc.events() if x.type == "TRANSFER_STARTED"][0]',
        f'    assert e.data == {{"item_id": "I1", "to_branch": {_s(b1)}, "until": {_dt(until)}}}',
    ]
    out = [Example(
        f"A transfer to {b1} starts at {_when(_t0(r))} and takes {r.C['transfer_h']} h, so until {_when(until)} "
        f"the item is IN_TRANSIT and unavailable; at exactly {_when(until)} it can be booked in the new branch.",
        _fn("test_examples_r31_transfer", lines),
    )]

    lines = [
        f'    svc.add_item("I1", {_s(cat)}, {_s(FAR)})',
        '    svc.add_member("M1", "Member One", "GOLD")',
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.transfer_item("I1", {_s(b0)})',
        '    assert ei.value.code == "INVALID_ARGUMENT"',
        "    with pytest.raises(rental.DomainError) as ei:",
        '        svc.transfer_item("I1", "nowhere")',
        '    assert ei.value.code == "NOT_FOUND"',
        f'    svc.book("M1", "I1", {_dt(_t0(r) + 3 * DAY)}, {_dt(_t0(r) + 4 * DAY)})',
        "    with pytest.raises(rental.DomainError) as ei:",
        f'        svc.transfer_item("I1", {_s(b1)})',
        '    assert ei.value.code == "INVALID_STATE"',
    ]
    out.append(Example(
        f"A transfer to the same branch {b0} raises INVALID_ARGUMENT, an unknown branch raises NOT_FOUND, and an "
        f"item with an active booking cannot be transferred (INVALID_STATE).",
        _fn("test_examples_r31_errors", lines),
    ))
    return out


def _r32(r: Rules) -> list[Example]:
    cat = _first_cat(r)
    b0 = r.C["branches"][0]
    b2 = r.C["branches"][2]
    fee = r.branch_fee()
    s = _t0(r) + timedelta(days=1)
    e = s + DAY
    ret = s + timedelta(hours=20)
    lines = _setup(cat, FAR, "GOLD") + [
        f'    bid = svc.book("M1", "I1", {_dt(s)}, {_dt(e)})',
        f"    clock.set({_dt(s)})",
        "    svc.pick_up(bid)",
        f"    clock.set({_dt(ret)})",
        f'    st = svc.return_item(bid, branch_id={_s(b2)})',
        f'    assert st.charges.get("branch_fee") == {_dec(fee)}',
        f'    assert svc.item_branch("I1") == {_s(b2)}',
    ]
    out = [Example(
        f"Returning category {cat} to another branch adds the branch_fee {_m(fee)} and moves the item to {b2}.",
        _fn("test_examples_r32_fee", lines),
    )]

    lines = _setup(cat, FAR, "GOLD") + [
        f'    bid = svc.book("M1", "I1", {_dt(s)}, {_dt(e)})',
        f"    clock.set({_dt(s)})",
        "    svc.pick_up(bid)",
        f"    clock.set({_dt(ret)})",
        f'    st = svc.return_item(bid, branch_id={_s(b0)})',
        '    assert "branch_fee" not in st.charges',
        f'    assert svc.item_branch("I1") == {_s(b0)}',
    ]
    out.append(Example(
        f"Returning to the item's own branch {b0} adds no branch_fee and keeps the item there.",
        _fn("test_examples_r32_same", lines),
    ))
    return out


_BUILDERS = {"R01": _r01, "R02": _r02, "R03": _r03, "R04": _r04, "R05": _r05, "R06": _r06,
             "R07": _r07, "R08": _r08, "R09": _r09, "R10": _r10, "R11": _r11, "R12": _r12,
             "R13": _r13, "R14": _r14, "R15": _r15, "R16": _r16, "R17": _r17, "R18": _r18,
             "R19": _r19, "R20": _r20, "R21": _r21, "R22": _r22, "R23": _r23, "R24": _r24,
             "R25": _r25, "R26": _r26, "R27": _r27, "R28": _r28, "R29": _r29, "R30": _r30,
             "R31": _r31, "R32": _r32}


def _t0(r: Rules) -> datetime:
    return datetime.fromisoformat(r.C["t0"])


def _cats(r: Rules) -> list[str]:
    return [c["name"] for c in r.C["categories"]]


def _first_cat(r: Rules) -> str:
    return r.C["categories"][0]["name"]


def examples(S: set[str], C: dict) -> dict[str, list[Example]]:
    r = Rules(C, set(S))
    out = {"CORE": _core(r)}
    for rid in TASK_REQS:
        if rid in S:
            out[rid] = _BUILDERS[rid](r)
    return out
