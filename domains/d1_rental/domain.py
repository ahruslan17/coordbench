"""Domain D1: equipment rental service. Requirement metadata, coupling graph, constant sampler, spec rendering."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coordbench_core import Domain, parse_sections, render_section  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from examples import examples as build_examples  # noqa: E402


# ---------------------------------------------------------------- build hooks (see docs/tasks/E6.md)

def PKG(C: dict) -> str:
    """Name of the Python package the agent has to build."""
    return "rental"


def stub(C: dict) -> dict[str, str]:
    """Type G starting repository: the package facade, raising ``NotImplementedError``."""
    return {"rental/__init__.py":
            '"""Rental service package. See spec.md."""\n\n\nclass DomainError(Exception):\n'
            '    def __init__(self, code: str, message: str = ""):\n'
            '        super().__init__(f"{code}: {message}" if message else code)\n        self.code = code\n\n\n'
            'class RentalService:\n    def __init__(self, clock):\n        raise NotImplementedError\n'}


def visible_conftest(C: dict) -> str:
    """``conftest.py`` of the starting repository, next to the generated example tests."""
    return '''"""Fixtures for the visible example tests."""
from datetime import datetime, timedelta

import pytest

T0 = datetime.fromisoformat({t0!r})


class FakeClock:
    def __init__(self, t: datetime):
        self.t = t
        self.calls = 0

    def now(self) -> datetime:
        self.calls += 1
        return self.t

    def set(self, t: datetime) -> None:
        self.t = t

    def advance(self, **kw) -> None:
        self.t = self.t + timedelta(**kw)


@pytest.fixture
def clock():
    return FakeClock(T0)


@pytest.fixture
def svc(clock):
    import rental
    return rental.RentalService(clock)
'''.format(t0=C["t0"])

REQS = {
    "R01": "Seasonal rates", "R02": "Weekend surcharge", "R03": "Duration discount", "R04": "Tier discount",
    "R05": "Promo codes", "R06": "Deposits", "R07": "Late fees", "R08": "Grace period", "R09": "Damage",
    "R10": "Fee cap", "R11": "Cancellation refunds", "R12": "Concurrent booking limits",
    "R13": "Tier recalculation", "R14": "Suspensions", "R15": "Debt limit", "R16": "Rescheduling",
    "R17": "Maintenance buffer", "R18": "Bundles", "R19": "Waitlist", "R20": "Scheduled maintenance",
    "R21": "Invoices", "R22": "Settlement with deposit", "R23": "Credit notes", "R24": "Revenue report",
    "R25": "Utilization report", "R26": "Top members report", "R27": "Overdue report",
    "R28": "Return reminders", "R29": "Notification settings", "R30": "Branches", "R31": "Transfers",
    "R32": "Returns to another branch",
}

# each entry: list of any-of groups that must all be satisfied
REQUIRES = {
    "R08": [["R07"]],
    "R10": [["R07", "R09"]],
    "R15": [["R07", "R09"]],
    "R22": [["R06"], ["R07", "R09"]],
    "R29": [["R28", "R19"]],
    "R31": [["R30"]],
    "R32": [["R30"]],
}

_EDGE_LIST = [
    # waitlist eligibility
    ("R12", "R19"), ("R14", "R19"), ("R15", "R19"), ("R30", "R19"), ("R17", "R19"), ("R20", "R19"),
    # lateness, grace, caps, suspensions
    ("R07", "R08"), ("R07", "R10"), ("R08", "R10"), ("R09", "R10"), ("R32", "R10"),
    ("R07", "R14"), ("R08", "R14"), ("R08", "R27"),
    # revenue
    ("R07", "R24"), ("R09", "R24"), ("R11", "R24"), ("R32", "R24"), ("R20", "R24"),
    # pricing composition
    ("R01", "R02"), ("R02", "R03"), ("R02", "R04"), ("R02", "R05"), ("R03", "R05"), ("R03", "R04"),
    ("R04", "R05"), ("R04", "R13"),
    # deposits and debt
    ("R06", "R09"), ("R06", "R22"), ("R07", "R22"), ("R09", "R22"), ("R32", "R22"), ("R22", "R15"),
    ("R07", "R15"), ("R09", "R15"),
    # availability
    ("R16", "R17"), ("R16", "R05"), ("R16", "R20"), ("R17", "R20"), ("R18", "R17"), ("R09", "R20"),
    # bundles
    ("R18", "R12"), ("R18", "R05"),
    # refunds and credit notes
    ("R11", "R23"), ("R20", "R23"), ("R16", "R23"), ("R20", "R11"),
    # notifications
    ("R28", "R29"), ("R19", "R29"),
    # payments definition shared
    ("R13", "R26"), ("R13", "R11"), ("R11", "R26"),
    # invoices show price lines and charges
    ("R21", "R03"), ("R21", "R05"), ("R21", "R07"), ("R21", "R09"),
]

DOMAIN = Domain(reqs=REQS, requires=REQUIRES, edges={frozenset(e) for e in _EDGE_LIST})
INVARIANTS = ["G1", "G2", "G3", "G4", "G5"]

WRAPPERS = {
    "bikes": dict(items="bicycles", cats=["city_bike", "mountain_bike", "e_bike"],
                  names=["Northwind Cycles", "Spoke & Chain Rentals", "Riverside Bike Hire"]),
    "photo": dict(items="photo and video equipment", cats=["camera", "lens", "drone"],
                  names=["Aperture Hire", "Kestrel Camera Rentals", "Lumen Gear Library"]),
    "outdoor": dict(items="outdoor gear", cats=["tent", "kayak", "sleeping_bag"],
                    names=["Basecamp Outfitters", "Trailhead Rentals", "Cedar Ridge Gear Hire"]),
}
BRANCH_NAMES = ["central", "harbor", "airport", "old_town", "university", "station"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def _money(cents: int) -> str:
    return str((Decimal(cents) / 100).quantize(Decimal("0.01")))


def sample_constants(rng: random.Random) -> dict:
    wkey = rng.choice(sorted(WRAPPERS))
    w = WRAPPERS[wkey]
    t0 = datetime(rng.randint(2031, 2036), rng.randint(1, 12), rng.randint(1, 20), 9, 0, tzinfo=timezone.utc)
    cats = [dict(name=c, rate=_money(rng.randrange(800, 6000, 5)), deposit=_money(rng.randrange(5000, 50000, 500)))
            for c in w["cats"]]
    s0 = rng.randint(1, 12)
    b1 = rng.choice([2, 3]); b2 = rng.choice([5, 7])
    p1 = rng.randrange(300, 1200, 50); p2 = p1 + rng.randrange(200, 1000, 50); p3 = p2 + rng.randrange(200, 1500, 50)
    letters = "ABCDEFGHJKLMNPQRSTUVWXYZ"

    def code() -> str:
        return "".join(rng.choice(letters) for _ in range(5)) + str(rng.randint(10, 99))

    iso = lambda d: d.isoformat()
    promos = [
        dict(code=code(), kind="percent", value=str(rng.choice([10, 12, 15, 20, 25, 30])),
             valid_from=iso(t0 - timedelta(days=30)), valid_to=iso(t0 + timedelta(days=60)), max_uses=100),
        dict(code=code(), kind="fixed", value=_money(rng.randrange(500, 4000, 50)),
             valid_from=iso(t0 - timedelta(days=30)), valid_to=iso(t0 + timedelta(days=60)), max_uses=2),
        dict(code=code(), kind="percent", value=str(rng.choice([30, 40, 50])),
             valid_from=iso(t0 - timedelta(days=90)), valid_to=iso(t0 - timedelta(days=1)), max_uses=100),
        dict(code=code(), kind="fixed", value=_money(rng.randrange(500, 4000, 50)),
             valid_from=iso(t0 + timedelta(days=10)), valid_to=iso(t0 + timedelta(days=40)), max_uses=100),
    ]
    branches = rng.sample(BRANCH_NAMES, 3)
    silver_thr = rng.randrange(200, 500, 25)
    return dict(
        wrapper=wkey, shop_name=rng.choice(w["names"]), wrapper_items=w["items"], t0=iso(t0),
        categories=cats,
        season_months=[(s0 - 1 + i) % 12 + 1 for i in range(3)],
        season_mult=rng.choice(["1.15", "1.2", "1.25", "1.3", "1.5"]),
        weekend_pct=str(rng.choice([10, 15, 20, 25])),
        dur_days=[rng.choice([3, 4]), rng.choice([7, 8]), rng.choice([14, 21])],
        dur_pct=[rng.choice(["5", "7.5", "10"]), rng.choice(["12", "15"]), rng.choice(["20", "25"])],
        tier_pct=dict(SILVER=rng.choice(["3", "5", "7"]), GOLD=rng.choice(["8", "10", "12"])),
        promos=promos,
        late_brackets=[b1, b2], late_prices=[_money(p1), _money(p2), _money(p3)],
        grace_h=dict(BRONZE=rng.choice([0, 1]), SILVER=rng.choice([2, 4, 6]), GOLD=rng.choice([8, 12, 24])),
        damage_pct=str(rng.choice([10, 15, 20, 25])),
        cancel=[[rng.choice([48, 72, 96]), 100], [rng.choice([12, 24]), rng.choice([25, 50])]],
        limits=dict(BRONZE=rng.choice([1, 2]), SILVER=rng.choice([3, 4]), GOLD=rng.choice([5, 6])),
        tier_window_days=rng.choice([60, 90, 120]),
        tier_thr=dict(SILVER=_money(silver_thr * 100), GOLD=_money((silver_thr + rng.randrange(400, 1200, 50)) * 100)),
        susp=dict(n=rng.choice([2, 3]), window_days=rng.choice([90, 180]), days=rng.choice([14, 30])),
        debt_limit=_money(rng.choice([0, 2000, 5000])),
        buffer_h=rng.choice([1, 2, 4, 6]),
        maint=dict(k=rng.choice([3, 5]), h=rng.choice([12, 24, 48])),
        remind_h=rng.choice([2, 6, 12, 24]),
        top_n=rng.choice([3, 5]),
        branches=branches, transfer_h=rng.choice([12, 24, 48]), branch_fee=_money(rng.randrange(1000, 4000, 250)),
    )


# ---------------------------------------------------------------- rendering

def _events_table(S: set[str]) -> str:
    rows = [
        ("add_item", "`ITEM_ADDED` {item_id}"),
        ("add_member", "`MEMBER_ADDED` {member_id}"),
        ("book", "`BOOKED` {booking_id, member_id, item_id, price, auto: False}"),
        ("cancel", "`CANCELLED` {booking_id, refund, reason: \"member\"}" + (", then waitlist events" if "R19" in S else "")),
        ("pick_up", "`PICKED_UP` {booking_id}"),
    ]
    ret = ["`RETURNED` {booking_id, charges, deposit_refund, debt_added}"]
    if "R14" in S:
        ret.append("`SUSPENDED` {member_id, until} if the return triggers a suspension")
    if "R20" in S:
        ret.append("`MAINTENANCE_STARTED` {item_id, until} and `CANCELLED` for each affected booking, if maintenance starts")
    if "R19" in S:
        ret.append("waitlist events")
    rows.append(("return_item", "; then ".join(ret)))
    rows.append(("pay_debt", "`DEBT_PAID` {member_id, amount}"))
    if "R09" in S:
        rows.append(("complete_repair", "`REPAIR_COMPLETED` {item_id}"))
    if "R16" in S:
        rows.append(("reschedule", "`RESCHEDULED` {booking_id, delta}"))
    if "R18" in S:
        rows.append(("add_bundle", "`BUNDLE_ADDED` {bundle_id}"))
        rows.append(("book_bundle", "`BOOKED` for each item, in bundle order"))
    if "R19" in S:
        rows.append(("join_waitlist", "`WAITLIST_JOINED` {member_id, item_id, position}"))
        rows.append(("(waitlist events)", "for each automatic booking: `BOOKED` {…, auto: True}, then `NOTIFICATION` {member_id, kind: \"waitlist\", booking_id}"))
    if "R28" in S:
        rows.append(("tick", "`NOTIFICATION` {member_id, kind: \"reminder\", booking_id} per reminded booking"))
    if "R29" in S:
        rows.append(("set_notifications", "`NOTIFICATIONS_SET` {member_id, kinds: sorted list}"))
    if "R31" in S:
        rows.append(("transfer_item", "`TRANSFER_STARTED` {item_id, to_branch, until}"))
    out = ["| Call | Events (data keys) |", "|---|---|"]
    out += [f"| `{c}` | {e} |" if not c.startswith("(") else f"| {c} | {e} |" for c, e in rows]
    return "\n".join(out)


def _events_table_annotated() -> str:
    """All event rows with the requirement they belong to marked, for render_annotated()."""
    rows = [
        ("add_item", "`ITEM_ADDED` {item_id}"),
        ("add_member", "`MEMBER_ADDED` {member_id}"),
        ("book", "`BOOKED` {booking_id, member_id, item_id, price, auto: False}"),
        ("cancel", "`CANCELLED` {booking_id, refund, reason: \"member\"} *(only if R19)*, then waitlist events"),
        ("pick_up", "`PICKED_UP` {booking_id}"),
        ("return_item", "`RETURNED` {booking_id, charges, deposit_refund, debt_added}"
         "; *(only if R14)* `SUSPENDED` {member_id, until} if the return triggers a suspension"
         "; *(only if R20)* `MAINTENANCE_STARTED` {item_id, until} and `CANCELLED` for each affected booking"
         "; *(only if R19)* waitlist events"),
        ("pay_debt", "`DEBT_PAID` {member_id, amount}"),
        ("complete_repair *(only if R09)*", "`REPAIR_COMPLETED` {item_id}"),
        ("reschedule *(only if R16)*", "`RESCHEDULED` {booking_id, delta}"),
        ("add_bundle *(only if R18)*", "`BUNDLE_ADDED` {bundle_id}"),
        ("book_bundle *(only if R18)*", "`BOOKED` for each item, in bundle order"),
        ("join_waitlist *(only if R19)*", "`WAITLIST_JOINED` {member_id, item_id, position}"),
        ("(waitlist events) *(only if R19)*", "for each automatic booking: `BOOKED` {…, auto: True}, then "
         "`NOTIFICATION` {member_id, kind: \"waitlist\", booking_id}"),
        ("tick *(only if R28)*", "`NOTIFICATION` {member_id, kind: \"reminder\", booking_id} per reminded booking"),
        ("set_notifications *(only if R29)*", "`NOTIFICATIONS_SET` {member_id, kinds: sorted list}"),
        ("transfer_item *(only if R31)*", "`TRANSFER_STARTED` {item_id, to_branch, until}"),
    ]
    out = ["| Call | Events (data keys) |", "|---|---|"]
    out += [f"| `{c}` | {e} |" if not c.startswith("(") else f"| {c} | {e} |" for c, e in rows]
    return "\n".join(out)


def _examples_block(exs) -> str:
    if not exs:
        return ""
    return "\n\n**Examples.**\n" + "\n".join(f"- {e.text}" for e in exs) + "\n"


def _append_examples(body: str, heading: str, block: str) -> str:
    """Insert an examples block at the end of the section that starts with ``heading``."""
    if not block:
        return body
    i = body.find(heading)
    if i < 0:
        return body
    j = body.find("\n## ", i + len(heading))
    if j < 0:
        return body + block
    return body[:j] + block + body[j:]


def render_values(S: set[str], C: dict) -> dict:
    cats = C["categories"]
    head = "| Category | Day rate |" + (" Deposit |" if "R06" in S else "")
    sep = "|---|---|" + ("---|" if "R06" in S else "")
    rows = [f"| `{c['name']}` | {c['rate']} |" + (f" {c['deposit']} |" if "R06" in S else "") for c in cats]
    charges = [k for k, r in (("late_fee", "R07"), ("damage_fee", "R09"), ("branch_fee", "R32")) if r in S]
    fines = [k for k in charges if k != "branch_fee"]
    if len(fines) == 2:
        cap = "If it would, the late fee is reduced first (down to 0), then the damage fee, until the total equals the item value."
    else:
        cap = "If it would, the fee is reduced to the item value."
    status_extra = []
    if "R09" in S: status_extra.append("`REPAIR`")
    if "R20" in S: status_extra.append("`MAINTENANCE`")
    if "R31" in S: status_extra.append("`IN_TRANSIT`")
    if status_extra:
        item_status_extra = (", or " + ", ".join(status_extra) + " as defined below. If several apply, the first of "
                             + ", ".join(status_extra + ["`RENTED`"]) + " is returned.")
    else:
        item_status_extra = "."
    readonly = []
    for r, m in (("R21", "invoice"), ("R23", "credit_notes"), ("R30", "item_branch")):
        if r in S: readonly.append(f"`{m}`")
    if S & {"R24", "R25", "R26", "R27"}: readonly.append("`report`")
    codes = ["NOT_FOUND", "DUPLICATE_ID", "INVALID_ARGUMENT", "INVALID_PERIOD", "INVALID_STATE", "ITEM_UNAVAILABLE"]
    for r, c in (("R05", "PROMO_INVALID"), ("R12", "LIMIT_EXCEEDED"), ("R14", "MEMBER_SUSPENDED"),
                 ("R15", "DEBT_LIMIT"), ("R30", "WRONG_BRANCH")):
        if r in S: codes.append(c)
    extra_p = []
    if "R09" in S: extra_p.append("damaged=False")
    if "R32" in S: extra_p.append("branch_id=None")
    credit_extra, credit_reasons = [], []
    if "R20" in S: credit_extra.append("cancellation due to maintenance"); credit_reasons.append('`"maintenance"`')
    if "R16" in S: credit_extra.append("a negative reschedule difference"); credit_reasons.append('`"reschedule"`')
    notif = [k for k, r in (("reminder", "R28"), ("waitlist", "R19")) if r in S]
    promo_rows = ["| Code | Kind | Value | Valid from | Valid to | Max uses |", "|---|---|---|---|---|---|"]
    for p in C["promos"]:
        val = f"{p['value']}%" if p["kind"] == "percent" else p["value"]
        promo_rows.append(f"| `{p['code']}` | {p['kind']} | {val} | {p['valid_from']} | {p['valid_to']} | {p['max_uses']} |")
    b1, b2 = C["late_brackets"]
    p1, p2, p3 = C["late_prices"]
    return dict(
        shop_name=C["shop_name"], wrapper_items=C["wrapper_items"],
        categories_table="\n".join([head, sep] + rows),
        return_item_extra_params="".join(", " + p for p in extra_p),
        charge_kinds=(" (kinds: " + ", ".join(f"`{k}`" for k in charges) + ")") if charges else " (no charge kinds are defined yet, so it is always empty)",
        charge_kinds_plain=", ".join(f"`{k}`" for k in charges) if charges else "(none)",
        member_status_extra=", `suspended_until`" if "R14" in S else "",
        item_status_extra=item_status_extra,
        day_rate_formula=" (the category rate, multiplied by the seasonal factor on high-season days)" if "R01" in S else " (the category rate)",
        events_table=_events_table(S),
        readonly_extra="".join(", " + r for r in readonly),
        error_codes=", ".join(f"`{c}`" for c in codes),
        season_mult=C["season_mult"], season_months_names=", ".join(MONTHS[m - 1] for m in C["season_months"]),
        weekend_pct=C["weekend_pct"],
        weekend_seasonal_note=" (the seasonal day rate on high-season days)" if "R01" in S else "",
        dur_days_1=C["dur_days"][0], dur_days_2=C["dur_days"][1], dur_days_3=C["dur_days"][2],
        dur_pct_1=C["dur_pct"][0], dur_pct_2=C["dur_pct"][1], dur_pct_3=C["dur_pct"][2],
        tier_pct_silver=C["tier_pct"]["SILVER"], tier_pct_gold=C["tier_pct"]["GOLD"],
        promo_table="\n".join(promo_rows),
        deposit_list=", ".join(f"`{c['name']}` {c['deposit']}" for c in cats),
        late_grace_note=" plus the grace period (see \"Grace period\")" if "R08" in S else "",
        late_b1=b1, late_b1p=b1 + 1, late_b2=b2, late_p1=p1, late_p2=p2, late_p3=p3,
        grace_bronze=C["grace_h"]["BRONZE"], grace_silver=C["grace_h"]["SILVER"], grace_gold=C["grace_h"]["GOLD"],
        damage_pct=C["damage_pct"],
        fine_kinds=", ".join(f"`{k}`" for k in fines), cap_sentence=cap,
        cancel_h1=C["cancel"][0][0], cancel_pct1=C["cancel"][0][1], cancel_h2=C["cancel"][1][0], cancel_pct2=C["cancel"][1][1],
        limit_bronze=C["limits"]["BRONZE"], limit_silver=C["limits"]["SILVER"], limit_gold=C["limits"]["GOLD"],
        tier_window_days=C["tier_window_days"], tier_thr_silver=C["tier_thr"]["SILVER"], tier_thr_gold=C["tier_thr"]["GOLD"],
        susp_n=C["susp"]["n"], susp_window_days=C["susp"]["window_days"], susp_days=C["susp"]["days"],
        debt_limit=C["debt_limit"], buffer_h=C["buffer_h"],
        maint_k=C["maint"]["k"], maint_h=C["maint"]["h"],
        credit_note_extra="".join(", or " + x for x in credit_extra),
        credit_reasons="".join(", " + x for x in credit_reasons),
        top_n=C["top_n"],
        payments_def="booking prices charged in the interval, minus refunds made in it, plus debt payments made in it",
        remind_h=C["remind_h"], notif_kinds=", ".join(f'`"{k}"`' for k in notif),
        branch_list=", ".join(f"`{b}`" for b in C["branches"]), branch_default=C["branches"][0],
        transfer_h=C["transfer_h"], branch_fee=C["branch_fee"],
    )


def render_spec(S: set[str], G: list[str], C: dict) -> str:
    sections = parse_sections((HERE / "spec_templates.md").read_text())
    values = render_values(S, C)
    example_map = build_examples(set(S), C)
    sel = set(S) | set(G)
    core = render_section(sections["CORE"], sel, values)
    core = _append_examples(core, "## Pricing", _examples_block(example_map.get("CORE", [])))
    parts = [core]
    parts.append("\n## Global rules\n\nThese rules apply to every part of the system, including all requirements below.\n")
    for i, g in enumerate(G, 1):
        parts.append(f"{i}. " + render_section(sections[g], sel, values))
    parts.append("\n## Requirements\n")
    for i, r in enumerate(sorted(S), 1):
        body = render_section(sections[r], sel, values)
        body += _examples_block(example_map.get(r, []))
        body = body.replace("### ", f"### Requirement {i}: ", 1)
        parts.append(body + "\n")
    return "\n".join(parts).rstrip() + "\n"


def render_annotated() -> str:
    """Full spec with requirement ids, conditional lines marked and placeholders kept as {{name}}."""
    sections = parse_sections((HERE / "spec_templates.md").read_text())
    parts = [render_section(sections["CORE"], set(), None, annotate=True)]
    parts.append("\n## Global rules (each active only if its id is in task.json `invariants`)\n")
    for g in INVARIANTS:
        parts.append(f"- **{g}.** " + render_section(sections[g], set(), None, annotate=True))
    parts.append("\n## Requirements (each active only if its id is in task.json `requirements`)\n")
    for r in sorted(REQS):
        body = render_section(sections[r], set(), None, annotate=True)
        parts.append(body.replace("### ", f"### {r}. ", 1) + "\n")
    text = "\n".join(parts).replace("{{events_table}}", _events_table_annotated())
    return text.rstrip() + "\n"
