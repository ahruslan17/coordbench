"""Expected values written as formulas of the task constants (no reference implementation).
Every function implements one sentence of the spec; it is deliberately small.

The formulas themselves live in ``formulas.Rules``; the names below are kept because the acceptance
tests import them directly.
"""
from __future__ import annotations

import sys
from contextlib import contextmanager
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from conftest import C, SEL

# ``formulas.py`` sits next to the tests directory in the source tree and next to ``tests/`` in a
# built task (build_task.py copies it into ``hidden/``).
_HERE = Path(__file__).resolve().parent
for _p in (_HERE, _HERE.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from formulas import Rules, q2  # noqa: E402

D = Decimal
CENT = D("0.01")
DAY = timedelta(days=1)
H = timedelta(hours=1)
T0 = datetime.fromisoformat(C["t0"])
CATS = {c["name"]: c for c in C["categories"]}
CAT = C["categories"][0]["name"]          # default category for tests
CAT2 = C["categories"][1]["name"]
PROMO_PCT, PROMO_FIXED, PROMO_EXPIRED, PROMO_FUTURE = (p["code"] for p in C["promos"])
BRANCH0 = C["branches"][0]

RULES = Rules(C, SEL)


def T(days: float = 0, hours: float = 0, minutes: float = 0) -> datetime:
    return T0 + timedelta(days=days, hours=hours, minutes=minutes)


@contextmanager
def raises_code(code: str):
    import rental
    with pytest.raises(rental.DomainError) as ei:
        yield ei
    assert ei.value.code == code, f"expected {code}, got {ei.value.code}"


# ------------------------------------------------------------------ pricing

def rental_days(start: datetime, end: datetime) -> int:
    return RULES.rental_days(start, end)


def day_starts(start: datetime, end: datetime) -> list[datetime]:
    return RULES.day_starts(start, end)


def in_season(d: datetime) -> bool:
    return RULES.in_season(d)


def day_rate(cat: str, d: datetime) -> Decimal:
    return RULES.day_rate(cat, d)


def is_weekend(d: datetime) -> bool:
    return RULES.is_weekend(d)


def dur_pct(days: int) -> Decimal:
    return RULES.dur_pct(days)


def promo(code: str) -> dict:
    return RULES.promo(code)


def price_lines(cat: str, start: datetime, end: datetime, tier: str = "BRONZE", code: str | None = None) -> dict:
    return RULES.price_lines(cat, start, end, tier, code)


def price(cat: str, start: datetime, end: datetime, tier: str = "BRONZE", code: str | None = None) -> Decimal:
    return RULES.price(cat, start, end, tier, code)


# ------------------------------------------------------------------ fees

def grace(tier: str) -> timedelta:
    return RULES.grace(tier)


def late_days(lateness: timedelta, tier: str = "BRONZE") -> int:
    return RULES.late_days(lateness, tier)


def late_fee_for_days(n: int) -> Decimal:
    return RULES.late_fee_for_days(n)


def damage_fee(value: Decimal) -> Decimal:
    return RULES.damage_fee(value)


def refund_pct(notice: timedelta) -> Decimal:
    return RULES.refund_pct(notice)


def deposit(cat: str) -> Decimal:
    return RULES.deposit(cat)


# ------------------------------------------------------------------ setup helpers

def far_item_value() -> str:
    return "100000.00"   # large enough that the fee cap never triggers unless a test wants it


def setup_basic(svc, n_items: int = 1, n_members: int = 1, cat: str = CAT, tier: str = "BRONZE", value: str | None = None):
    items = [f"I{i}" for i in range(1, n_items + 1)]
    members = [f"M{i}" for i in range(1, n_members + 1)]
    for i in items:
        svc.add_item(i, cat, value or far_item_value())
    for m in members:
        svc.add_member(m, f"Name {m}", tier)
    return items, members


def booked_types(svc, since: int = 0) -> list[str]:
    return [e.type for e in svc.events(since)]


def last_seq(svc) -> int:
    ev = svc.events(0)
    return ev[-1].seq if ev else 0


def cur_tier(svc, member_id: str, base: str = "BRONZE") -> str:
    """Tier used for pricing/grace. Without tier recalculation it is the base tier; with it, the reported tier
    (tier recalculation itself is verified by its own tests)."""
    return svc.member_status(member_id).tier if "R13" in SEL else base


def settle(cat: str, charges: dict) -> tuple[Decimal, Decimal]:
    return RULES.settle(cat, charges)


def book_pick(svc, clock, member: str, item: str, start: datetime, end: datetime, **kw) -> str:
    """Book [start, end), move the clock to start and pick up."""
    bid = svc.book(member, item, start, end, **kw)
    clock.set(start)
    svc.pick_up(bid)
    return bid


def days_for_late_fee_over(amount: Decimal) -> int:
    return RULES.days_for_late_fee_over(amount)


def make_debt(svc, clock, member: str, item: str, over: Decimal, start: datetime,
              base: str = "BRONZE") -> datetime:
    """Create member debt strictly greater than `over` using late fees (R07) or damage (R09).
    The item must have been added with a large value. `base` is the member's base tier (the grace
    period without R13). Returns the clock time after the return."""
    end = start + DAY
    bid = book_pick(svc, clock, member, item, start, end)
    tier = cur_tier(svc, member, base)
    if "R07" in SEL:
        n = days_for_late_fee_over(over + max(deposit(c) for c in CATS))
        clock.set(end + grace(tier) + (n - 1) * DAY + timedelta(minutes=1))
        svc.return_item(bid)
    else:
        clock.set(end)
        svc.return_item(bid, damaged=True)
    assert svc.member_status(member).debt > over
    return clock.t


def expected_charges(value, lateness: timedelta, tier: str = "BRONZE", damaged: bool = False,
                     branch_fee: bool = False) -> dict:
    return RULES.expected_charges(value, lateness, tier, damaged, branch_fee)
