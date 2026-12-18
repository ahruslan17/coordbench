"""Pure formulas of domain D1 (equipment rental), written from the spec text.

Every method implements one sentence of the spec.  The class is parameterised by the task constants
``C`` and the selected requirement ids ``S`` so that the same code serves the hidden oracle and the
worked examples.  No imports from the acceptance tests and no module-level mutable state.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal

D = Decimal
CENT = D("0.01")
DAY = timedelta(days=1)
MIN = timedelta(minutes=1)
RANK = {"BRONZE": 0, "SILVER": 1, "GOLD": 2}


def q2(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_EVEN)


class Rules:
    """Formulas of one task configuration: constants ``C`` and selected requirements ``S``."""

    def __init__(self, C: dict, S: set[str]):
        self.C = C
        self.S = set(S)
        self.cats = {c["name"]: c for c in C["categories"]}

    # ------------------------------------------------------------ pricing

    def rental_days(self, start: datetime, end: datetime) -> int:
        return math.ceil((end - start) / DAY)

    def day_starts(self, start: datetime, end: datetime) -> list[datetime]:
        return [start + i * DAY for i in range(self.rental_days(start, end))]

    def in_season(self, d: datetime) -> bool:
        return d.month in self.C["season_months"]

    def day_rate(self, cat: str, d: datetime) -> Decimal:
        r = D(self.cats[cat]["rate"])
        if "R01" in self.S and self.in_season(d):
            r *= D(self.C["season_mult"])
        return r

    def is_weekend(self, d: datetime) -> bool:
        return d.weekday() >= 5

    def dur_pct(self, days: int) -> Decimal:
        pct = D(0)
        for th, p in zip(self.C["dur_days"], self.C["dur_pct"]):
            if days >= th:
                pct = D(p)
        return pct

    def promo(self, code: str) -> dict:
        return next(p for p in self.C["promos"] if p["code"] == code)

    def price_lines(self, cat: str, start: datetime, end: datetime, tier: str = "BRONZE",
                    code: str | None = None) -> dict:
        """Unrounded components -> rounded lines, as in the spec 'Pricing' section."""
        days = self.day_starts(start, end)
        rental = sum((self.day_rate(cat, d) for d in days), D(0))
        lines = {"rental": rental}
        gross = rental
        if "R02" in self.S:
            wk = sum((self.day_rate(cat, d) * D(self.C["weekend_pct"]) / 100
                      for d in days if self.is_weekend(d)), D(0))
            lines["weekend_surcharge"] = wk
            gross += wk
        dur = gross * self.dur_pct(len(days)) / 100 if "R03" in self.S else D(0)
        pr = D(0)
        if "R05" in self.S and code:
            p = self.promo(code)
            pr = (gross * D(p["value"]) / 100 if p["kind"] == "percent"
                  else min(D(p["value"]), gross))
        if "R03" in self.S and "R05" in self.S and code:
            if pr > dur:
                lines["promo_discount"] = -pr
                applied = pr
            else:
                lines["duration_discount"] = -dur
                applied = dur
        elif "R03" in self.S:
            lines["duration_discount"] = -dur
            applied = dur
        elif "R05" in self.S and code:
            lines["promo_discount"] = -pr
            applied = pr
        else:
            applied = D(0)
        if "R04" in self.S:
            lines["tier_discount"] = -((gross - applied) * D(self.C["tier_pct"].get(tier, "0")) / 100)
        out = {k: q2(v) for k, v in lines.items()}
        return {k: v for k, v in out.items() if v != 0}

    def price(self, cat: str, start: datetime, end: datetime, tier: str = "BRONZE",
              code: str | None = None) -> Decimal:
        return max(D(0), sum(self.price_lines(cat, start, end, tier, code).values(), D(0))).quantize(CENT)

    # ------------------------------------------------------------ fees

    def grace(self, tier: str) -> timedelta:
        return timedelta(hours=self.C["grace_h"][tier]) if "R08" in self.S else timedelta(0)

    def late_days(self, lateness: timedelta, tier: str = "BRONZE") -> int:
        late = lateness - self.grace(tier)
        return math.ceil(late / DAY) if late > timedelta(0) else 0

    def late_fee_for_days(self, n: int) -> Decimal:
        b1, b2 = self.C["late_brackets"]
        p1, p2, p3 = (D(x) for x in self.C["late_prices"])
        fee = D(0)
        for k in range(1, n + 1):
            fee += p1 if k <= b1 else (p2 if k <= b2 else p3)
        return q2(fee)

    def damage_fee(self, value: Decimal) -> Decimal:
        return q2(D(value) * D(self.C["damage_pct"]) / 100)

    def refund_pct(self, notice: timedelta) -> Decimal:
        if "R11" not in self.S:
            return D(100)
        (h1, p1), (h2, p2) = self.C["cancel"]
        if notice >= timedelta(hours=h1):
            return D(p1)
        if notice >= timedelta(hours=h2):
            return D(p2)
        return D(0)

    def refund(self, cat: str, start: datetime, end: datetime, tier: str = "BRONZE",
               code: str | None = None, notice: timedelta = timedelta(0)) -> Decimal:
        """Refund of cancelling a booking made with this notice: pct of the price, rounded once."""
        return q2(self.price(cat, start, end, tier, code) * self.refund_pct(notice) / 100)

    def deposit(self, cat: str) -> Decimal:
        return D(self.cats[cat]["deposit"]) if "R06" in self.S else D("0.00")

    # ------------------------------------------------------------ return charges

    def expected_charges(self, value, lateness: timedelta, tier: str = "BRONZE", damaged: bool = False,
                         branch_fee: bool = False) -> dict:
        """Charges of one return, including the fee cap (R10): late fee is reduced first."""
        ch = {}
        if "R07" in self.S:
            ch["late_fee"] = self.late_fee_for_days(self.late_days(lateness, tier))
        if "R09" in self.S and damaged:
            ch["damage_fee"] = self.damage_fee(value)
        if "R10" in self.S:
            v = D(value)
            late, dmg = ch.get("late_fee", D(0)), ch.get("damage_fee", D(0))
            if late + dmg > v:
                over = late + dmg - v
                cut = min(late, over)
                late -= cut
                over -= cut
                dmg -= over
                if "late_fee" in ch:
                    ch["late_fee"] = q2(late)
                if "damage_fee" in ch:
                    ch["damage_fee"] = q2(dmg)
        if "R32" in self.S and branch_fee:
            ch["branch_fee"] = q2(D(self.C["branch_fee"]))
        return {k: v for k, v in ch.items() if v != 0}

    def settle(self, cat: str, charges: dict) -> tuple[Decimal, Decimal]:
        """(deposit_refund, debt_added) for a return with these charges."""
        total = sum(charges.values(), D(0))
        dep = self.deposit(cat)
        if "R22" in self.S:
            return q2(max(D(0), dep - total)), q2(max(D(0), total - dep))
        return q2(dep), q2(total)

    # ------------------------------------------------------------ limits, tiers, suspensions

    def limit(self, tier: str) -> int:
        return self.C["limits"][tier]

    def tier_from_payments(self, base: str, paid: Decimal) -> str:
        """Higher of the base tier and the tier earned by payments in the window (R13)."""
        earned = "BRONZE"
        if paid >= D(self.C["tier_thr"]["GOLD"]):
            earned = "GOLD"
        elif paid >= D(self.C["tier_thr"]["SILVER"]):
            earned = "SILVER"
        return earned if RANK[earned] > RANK[base] else base

    def suspension_until(self, returned_at: datetime) -> datetime:
        return returned_at + timedelta(days=self.C["susp"]["days"])

    def debt_blocks(self, debt: Decimal) -> bool:
        return D(debt) > D(self.C["debt_limit"])

    # ------------------------------------------------------------ maintenance, buffers, transfers

    def buffer(self) -> timedelta:
        return timedelta(hours=self.C["buffer_h"])

    def maintenance_until(self, returned_at: datetime) -> datetime:
        return returned_at + timedelta(hours=self.C["maint"]["h"])

    def transfer_until(self, started_at: datetime) -> datetime:
        return started_at + timedelta(hours=self.C["transfer_h"])

    def reminder_at(self, end: datetime) -> datetime:
        return end - timedelta(hours=self.C["remind_h"])

    def branch_fee(self) -> Decimal:
        return q2(D(self.C["branch_fee"]))

    # ------------------------------------------------------------ reports

    def utilization(self, intervals: list[tuple[datetime, datetime]],
                    from_: datetime, to: datetime) -> Decimal:
        """Fraction of ``[from_, to)`` covered by the intervals, rounded to 4 places (R25)."""
        period = D((to - from_).total_seconds())
        if period <= 0:
            return D("0.0000")
        covered = D(0)
        for a, b in intervals:
            lo, hi = max(a, from_), min(b, to)
            if hi > lo:
                covered += D((hi - lo).total_seconds())
        return (covered / period).quantize(D("0.0001"), rounding=ROUND_HALF_EVEN)

    def top_members(self, payments: list[tuple[str, Decimal]], n: int) -> list[tuple[str, Decimal]]:
        """Members ranked by payments, amount descending then id ascending, zero excluded (R26)."""
        totals: dict[str, Decimal] = {}
        for member, amount in payments:
            totals[member] = totals.get(member, D(0)) + D(amount)
        rows = [(m, q2(a)) for m, a in totals.items() if a != 0]
        rows.sort(key=lambda kv: (-kv[1], kv[0]))
        return rows[:n]

    def revenue(self, amounts: list[Decimal]) -> Decimal:
        return q2(sum((D(a) for a in amounts), D(0)))

    def overdue(self, end: datetime, tier: str, now: datetime) -> bool:
        return end + self.grace(tier) < now

    # ------------------------------------------------------------ helpers for examples / tests

    def days_for_late_fee_over(self, amount: Decimal) -> int:
        n = 1
        while self.late_fee_for_days(n) <= amount:
            n += 1
        return n

    def days_for_debt_over(self, amount: Decimal, cat: str, tier: str = "BRONZE") -> int:
        """Smallest number of late days whose settled debt exceeds ``amount`` (R15 examples)."""
        n = 1
        while True:
            lateness = self.grace(tier) + (n - 1) * DAY + MIN
            _, debt = self.settle(cat, self.expected_charges("100000.00", lateness, tier))
            if debt > amount:
                return n
            n += 1
