<!--
Spec templates for domain D1 (equipment rental).
Rendering rules (see render.py):
  - A section starts with a line "@@ <ID>" (CORE, G1..G5, R01..R32) and runs to the next "@@".
  - {{name}} is replaced with a sampled constant or a generated table.
  - A line starting with [[R07]] is kept only if R07 is selected; [[R07|R09]] if any is selected;
    [[!R06]] only if R06 is NOT selected; [[R06&R22]] only if all are selected. The marker is stripped.
  - Requirement and invariant sections are renumbered for the agent; IDs never appear in the output.
-->

@@ CORE
# {{shop_name}}: rental service backend

Build a Python package `rental` that implements the back-office logic of an equipment rental shop that rents out {{wrapper_items}}.
There is no UI, network or database: all state lives in memory inside one `RentalService` object.

## General conventions

- Python 3.11+, standard library only. The package must be importable as `import rental` from the repository root.
- The package exports `RentalService`, `DomainError` and the result types listed below.
- **Time.** The service never reads the system clock. It receives a clock object in its constructor; `clock.now()` returns a timezone-aware `datetime` in UTC. All datetimes passed to or returned by the service are timezone-aware UTC.
- **Periods** are half-open intervals `[start, end)`.
- **Money** values are `decimal.Decimal`. Inputs may be given as `Decimal` or `str`. Every monetary amount the service returns is rounded to exactly 2 decimal places using ROUND_HALF_EVEN.
- **Errors.** Every rejected operation raises `DomainError`. `DomainError` has an attribute `code` (a string). The required code is given for each rule below.
- Result objects may be dataclasses or any objects that expose the listed attributes.

## Categories and rates

{{categories_table}}

## Core entities

**Items.** `add_item(item_id, category, value)` registers an item. `value` is the replacement value of the item (positive money).
- duplicate `item_id` → `DUPLICATE_ID`;
- unknown category or `value <= 0` → `INVALID_ARGUMENT`.

**Members.** `add_member(member_id, name, tier="BRONZE")` registers a member. `tier` is one of `BRONZE`, `SILVER`, `GOLD`.
- duplicate `member_id` → `DUPLICATE_ID`; unknown tier → `INVALID_ARGUMENT`.
[[R13]]- The tier given here is the member's *base tier* (see "Tier recalculation").

**Bookings.** A booking reserves one item for one member for a period `[start, end)`. Booking ids are strings assigned by the service: `"B1"`, `"B2"`, … in creation order.

Booking statuses: `BOOKED` → `PICKED_UP` → `RETURNED`, and `BOOKED` → `CANCELLED`.

An **active booking** is a booking in status `BOOKED` or `PICKED_UP`.

## Booking rules

`book(member_id, item_id, start, end, promo_code=None)` creates a booking and returns its id. Checks, in this order (the first failing check determines the error):
1. unknown member or item → `NOT_FOUND`;
2. `end <= start` or `start < now` → `INVALID_PERIOD`;
[[R05]]3. promo code checks (see "Promo codes") → `PROMO_INVALID`;
[[R30]]4. branch check (see "Branches") → `WRONG_BRANCH`;
[[R14]]5. member suspended → `MEMBER_SUSPENDED`;
[[R15]]6. member debt above the limit → `DEBT_LIMIT`;
[[R12]]7. concurrent booking limit reached → `LIMIT_EXCEEDED`;
8. the item is not available for the period → `ITEM_UNAVAILABLE`.

The item is **available** for `[start, end)` if the period does not overlap the *occupied interval* of any other active booking of the item. The occupied interval of a booking is:
- `[start, end)` for a `BOOKED` booking, and for a `PICKED_UP` booking while `now < end`;
- `[start, +∞)` for a `PICKED_UP` booking that is overdue (`now >= end`): an overdue item blocks all bookings until it is returned.
[[R17]]- extended by the maintenance buffer (see "Maintenance buffer").
[[R09|R20|R31]]The item must also not be blocked by any of the conditions below (repair, maintenance, transfer).

The **price** of the booking is computed when it is created (see "Pricing") and is charged to the member at that moment.

`quote(member_id, item_id, start, end, promo_code=None)` performs exactly the same checks as `book` and returns the price that `book` would charge, without changing any state.

`booking(booking_id)` returns an object with attributes `booking_id`, `member_id`, `item_id`, `start`, `end`, `status`, `price`. Unknown id → `NOT_FOUND`.

`cancel(booking_id)` cancels a `BOOKED` booking and returns the refunded amount.
- unknown id → `NOT_FOUND`; status other than `BOOKED` → `INVALID_STATE`.
[[!R11]]- The refund is the full price.

`pick_up(booking_id)`: the member takes the item. Allowed only for a `BOOKED` booking when `start <= now < end`; otherwise `INVALID_STATE` (unknown id → `NOT_FOUND`).
[[R09|R20|R31]]- If the item is currently blocked (repair, maintenance or transfer) → `ITEM_UNAVAILABLE`.
[[R06]]- The deposit is held at this moment (see "Deposits").

`return_item(booking_id{{return_item_extra_params}})`: the member returns the item at `now`. Allowed only for a `PICKED_UP` booking; otherwise `INVALID_STATE` (unknown id → `NOT_FOUND`). Returns a **Settlement** with attributes:
- `booking_id`;
- `charges`: dict from charge kind to amount, containing only non-zero charges{{charge_kinds}};
- `deposit_refund`: amount of deposit returned to the member (`0.00` if none);
- `debt_added`: amount added to the member's debt by this return (`0.00` if none).
[[!R22]]All charges of a return are added to the member's debt.

**Return processing order.** A successful `return_item` performs these steps in order:
1. booking becomes `RETURNED`;
[[R07|R09|R32]]2. charges are computed;
[[R06]]3. deposit is settled;
4. debt is updated;
[[R14]]5. suspension check;
[[R20]]6. maintenance check;
[[R32]]7. branch change of the item;
[[R19]]8. waitlist processing for the item.

**Debt.** Every member has a debt (initially `0.00`). `pay_debt(member_id, amount)` reduces the debt by `amount` and returns the remaining debt. `amount` must be positive and not greater than the debt, otherwise `INVALID_ARGUMENT`; unknown member → `NOT_FOUND`.

`member_status(member_id)` returns an object with attributes `member_id`, `tier`, `active_bookings` (number of active bookings), `debt`{{member_status_extra}}. Unknown member → `NOT_FOUND`.

`item_status(item_id)` returns one of `AVAILABLE`, `RENTED` (a booking of the item is `PICKED_UP`){{item_status_extra}} Unknown item → `NOT_FOUND`.

## Pricing

The rental is charged per **rental day**. The number of rental days is `ceil((end - start) / 24h)`. Rental day `i` (0-based) covers `[start + i·24h, start + (i+1)·24h)`; a day is identified by its starting instant.

The price is the sum of the following **price lines**. Each line is computed from unrounded values and then rounded once to 2 decimals (ROUND_HALF_EVEN); the price is the sum of the rounded lines.
1. `rental`: sum over rental days of the day rate{{day_rate_formula}}.
[[R02]]2. `weekend_surcharge`: see "Weekend surcharge".
[[R03&R05]]3. `duration_discount` or `promo_discount` (negative): only the larger of the two applies, see "Promo codes".
[[R03&!R05]]3. `duration_discount` (negative): see "Duration discount".
[[R05&!R03]]3. `promo_discount` (negative): see "Promo codes".
[[R04]]4. `tier_discount` (negative): see "Tier discount".

Lines with amount 0 are omitted. The price is never negative.

## Events

`events(since_seq=0)` returns the list of events with `seq > since_seq` in increasing `seq` order. An event has attributes `seq` (int), `type` (str), `at` (datetime, the clock time when it was recorded) and `data` (dict).

Events recorded by each successful call (in this order):

{{events_table}}

@@ G1
**Audit log.** Every successful call that changes state records exactly the events listed for it in the events table, in the listed order, and nothing else. A call that raises `DomainError` records no events. Read-only calls (`quote`, `booking`, `member_status`, `item_status`, `events`{{readonly_extra}}) never record events. `seq` starts at 1 and increases by exactly 1 per event, with no gaps.

@@ G2
**Money.** Every monetary value returned anywhere (prices, refunds, charges, settlements, debts, invoice lines, report figures) is a `Decimal` with exactly two decimal places (exponent −2), never a `float` or `int`. Every amount is computed from unrounded inputs and rounded exactly once, half-even, at the level of its own line; totals are sums of already rounded lines. Never round an intermediate value (a day rate, a percentage, a per-day fee) before the line total.

@@ G3
**Errors.** No operation ever raises anything other than `DomainError` for invalid input or invalid state (no `KeyError`, `ValueError`, `AssertionError`, etc.). The `code` is always one of: {{error_codes}}. Wrong argument types or malformed values (e.g. a naive datetime, a negative amount, an unknown report kind) → `INVALID_ARGUMENT`.

@@ G4
**Atomicity.** An operation that raises `DomainError` leaves the service in exactly the state it was in before the call: no booking, debt, promo usage, waitlist entry, counter, item status or event is changed or recorded. This includes multi-step operations (a bundle booking, a return that triggers waitlist processing).

@@ G5
**Time.** The service obtains the current time only from the injected clock, and calls it as if time may change between calls (never cache `now`). All periods and windows are half-open `[from, to)`: a booking ending at 10:00 does not overlap one starting at 10:00; a return exactly at `end` is not late; a validity window ending at `t` is no longer valid at `t`; a notice period of exactly the threshold qualifies for that threshold. Naive datetimes are rejected with `INVALID_ARGUMENT`.

@@ R01
### Seasonal rates
During the high season the day rate is multiplied by {{season_mult}}. A rental day is in the high season if its starting instant falls in one of these months (UTC): {{season_months_names}}.
[[R02]]The weekend surcharge is computed from the seasonal day rate.

@@ R02
### Weekend surcharge
A rental day whose starting instant falls on a Saturday or Sunday (UTC) costs an extra {{weekend_pct}}% of its day rate{{weekend_seasonal_note}}. The sum of these extras is the `weekend_surcharge` price line.
[[R03|R04|R05]]Discounts are computed from the sum of the `rental` and `weekend_surcharge` lines (unrounded), i.e. the surcharge is applied before any discount.

@@ R03
### Duration discount
Rentals of {{dur_days_1}} or more rental days get {{dur_pct_1}}% off, {{dur_days_2}} or more days get {{dur_pct_2}}% off, {{dur_days_3}} or more days get {{dur_pct_3}}% off (only the highest applicable step). The discount is a percentage of the gross amount (the unrounded sum of the preceding price lines) and forms the `duration_discount` line.

@@ R04
### Tier discount
Members get a discount by tier: BRONZE 0%, SILVER {{tier_pct_silver}}%, GOLD {{tier_pct_gold}}%. The discount applies to the gross amount after the duration or promo discount (unrounded values) and forms the `tier_discount` line.
[[R13]]The tier used is the member's tier at the moment the booking is created (or the quote is made).

@@ R05
### Promo codes
The following promo codes exist:

{{promo_table}}

A code is valid at time `now` if `valid_from <= now < valid_to` and it has been used fewer than `max_uses` times. `book`/`quote` with an unknown or invalid code → `PROMO_INVALID`. A percentage code gives that percentage of the gross amount; a fixed code gives the fixed amount, but never more than the gross amount. The discount forms the `promo_discount` line.
A use is counted when a booking with the code is created; `quote` does not count a use; cancelling the booking does not give the use back.
[[R03]]A promo discount is **not combined** with the duration discount: only the larger of the two applies (if both are equal, the duration discount applies).

@@ R06
### Deposits
When an item is picked up, a deposit is held from the member: {{deposit_list}}. When the item is returned, the deposit is returned to the member (`deposit_refund`).
[[R22]]Charges of the return are first covered by the deposit (see "Settlement with deposit").
A cancelled booking never had a deposit.

@@ R07
### Late fees
A return is late if it happens after the booking `end`{{late_grace_note}}. The number of late days is `ceil(lateness / 24h)`. Each late day is charged according to its position (marginal brackets, like tax brackets): days 1–{{late_b1}} cost {{late_p1}} per day, days {{late_b1p}}–{{late_b2}} cost {{late_p2}} per day, every day after day {{late_b2}} costs {{late_p3}}. The total is the `late_fee` charge.

@@ R08
### Grace period
Late fees start only after a grace period that depends on the member's tier at return time: BRONZE {{grace_bronze}} h, SILVER {{grace_silver}} h, GOLD {{grace_gold}} h. Lateness is measured from `end + grace`: a return at `end + grace` or earlier is not late; a return at `end + grace + 1 minute` has 1 late day.
[[R14]]A return within the grace period does not count as a late return for suspensions.
[[R27]]A booking is listed as overdue only when `end + grace < now` (grace of the member's current tier).

@@ R09
### Damage
`return_item(booking_id, damaged=True)` marks the item as damaged. The member is charged {{damage_pct}}% of the item value (`damage_fee` charge). The item status becomes `REPAIR`: while in repair the item cannot be booked for any period (`ITEM_UNAVAILABLE`) and bookings of it cannot be picked up (`ITEM_UNAVAILABLE`). Existing bookings of the item stay valid. `complete_repair(item_id)` returns the item to service (item not in repair → `INVALID_STATE`; unknown item → `NOT_FOUND`).

@@ R10
### Fee cap
The total of fines of one booking ({{fine_kinds}}) never exceeds the item value. {{cap_sentence}}
[[R32]]The branch fee is not a fine and is not capped.

@@ R11
### Cancellation refunds
The refund on cancellation depends on the notice `start - now`: at least {{cancel_h1}} h → {{cancel_pct1}}% of the price; at least {{cancel_h2}} h → {{cancel_pct2}}%; otherwise 0%.

@@ R12
### Concurrent booking limits
A member may have at most BRONZE {{limit_bronze}}, SILVER {{limit_silver}}, GOLD {{limit_gold}} active bookings. A booking that would exceed the limit → `LIMIT_EXCEEDED`.
[[R18]]Each item of a bundle booking counts as one booking.

@@ R13
### Tier recalculation
A member's **payments** in a window are: booking prices charged in the window, minus refunds made in the window, plus debt payments (`pay_debt`) made in the window. A member's tier at time `now` is the higher of the base tier and the tier earned by payments in the window `(now - {{tier_window_days}} days, now]` (a payment made at `now` counts immediately; a payment made exactly {{tier_window_days}} days ago no longer counts): SILVER from {{tier_thr_silver}}, GOLD from {{tier_thr_gold}}. The tier is recomputed whenever it is used, so it can go up and down over time. `member_status().tier` shows the current tier.

@@ R14
### Suspensions
If a member has {{susp_n}} late returns within any window of {{susp_window_days}} days, the member is suspended for {{susp_days}} days starting at the return that completed the series. A suspended member cannot book (`MEMBER_SUSPENDED`); existing bookings are not affected. Returns that happened before the end of a previous suspension do not count again for a new one. `member_status()` has the attribute `suspended_until` (datetime or `None` if not suspended now). Event `SUSPENDED`.

@@ R15
### Debt limit
A member whose debt is greater than {{debt_limit}} cannot book (`DEBT_LIMIT`).

@@ R16
### Rescheduling
`reschedule(booking_id, new_start, new_end)` moves a `BOOKED` booking to a new period and returns the price difference (positive: charged extra; negative: refunded). The new period is validated like a new booking (`INVALID_PERIOD`, `ITEM_UNAVAILABLE`), ignoring the booking itself. The new price is computed with the rules valid at `now`, for the same member and item.
[[R05]]The promo code of the booking (if any) is applied again without checking its validity and without counting a new use.
Unknown id → `NOT_FOUND`; status other than `BOOKED` → `INVALID_STATE`.

@@ R17
### Maintenance buffer
After every booking the item needs {{buffer_h}} h of service: the occupied interval of every active booking is extended by {{buffer_h}} h after its end. A new booking must also end at least {{buffer_h}} h before the start of the next booking of the item.

@@ R18
### Bundles
`add_bundle(bundle_id, item_ids)` defines a bundle of at least 2 distinct existing items (otherwise `INVALID_ARGUMENT`; duplicate id → `DUPLICATE_ID`; unknown item → `NOT_FOUND`). `book_bundle(member_id, bundle_id, start, end, promo_code=None)` books all items of the bundle for the same period and returns the list of booking ids in the bundle's item order. Either all items are booked or none (the first failing item's error is raised). Each item is priced separately as a normal booking.
[[R05]]Each item booking of the bundle checks and uses the promo code exactly like a separate booking, in bundle order (so a bundle can exhaust a code and then fail with `PROMO_INVALID`).

@@ R19
### Waitlist
`join_waitlist(member_id, item_id, start, end)` puts the member in the waitlist for the item and period, and returns the position in the item's queue (1-based). Only allowed if the item is **not** available for that period (otherwise `INVALID_STATE`).
When the item is returned or a booking of it is cancelled, the queue of that item is processed in order: entries whose `start` is already in the past are removed; for each remaining entry, if the item is available for its period and the member may book it, a booking is created automatically (priced and charged as a normal booking at that moment) and the entry is removed. Entries that cannot be served stay in the queue.
[[R12]]A member who is at the concurrent booking limit is skipped.
[[R14]]A suspended member is skipped.
[[R15]]A member whose debt is above the limit is skipped.
[[R30]]A member of another branch than the item's current branch is skipped.
Events: `WAITLIST_JOINED`, and for each automatic booking `BOOKED` (with `data["auto"] = True`) followed by `NOTIFICATION` with `data["kind"] = "waitlist"`.

@@ R20
### Scheduled maintenance
After every {{maint_k}} returns of an item (counted since it was added or since its last maintenance), the item goes into maintenance for {{maint_h}} h starting at the return. During maintenance the item is not available and cannot be picked up (`ITEM_UNAVAILABLE`); `item_status()` is `MAINTENANCE`. Active `BOOKED` bookings of the item whose period overlaps the maintenance are cancelled with a full refund (event `CANCELLED` with `data["reason"] = "maintenance"`).

@@ R21
### Invoices
`invoice(booking_id)` returns an object with attributes `lines` (list of objects with `kind` and `amount`, in price line order, followed by return charges in the order {{charge_kinds_plain}}) and `total` (sum of lines). Price lines are those of "Pricing"; charges appear once the booking is returned. Unknown id → `NOT_FOUND`.
[[R06]]The deposit is not an invoice line.

@@ R22
### Settlement with deposit
On return, the charges are covered by the deposit first: `deposit_refund = max(0, deposit - charges)`. If the charges exceed the deposit, the shortfall is added to the member's debt (`debt_added`).

@@ R23
### Credit notes
When a refund is made (cancellation{{credit_note_extra}}), a credit note is issued. `credit_notes(booking_id)` returns the list of credit notes of the booking, each with attributes `booking_id`, `amount` (negative) and `reason` (`"cancellation"`{{credit_reasons}}). A refund of 0 issues no credit note.
[[R21]]`invoice(booking_id).total` does not include credit notes.

@@ R24
### Revenue report
`report("revenue", (year, month))` returns a dict `category → amount` with the revenue of the month (UTC) for every category that has items: booking prices at the time they are charged, plus charges at return time, minus refunds at refund time. Deposits are not revenue.

@@ R25
### Utilization report
`report("utilization", (from_, to))` returns a dict `item_id → Decimal` for every item: the fraction of `[from_, to)` during which the item was with a member (from pick-up to return, or to `now` if not yet returned), rounded to 4 decimal places half-even.

@@ R26
### Top members report
`report("top_members", (from_, to))` returns a list of `(member_id, amount)` tuples for the {{top_n}} members with the highest payments in `[from_, to)` ({{payments_def}}), sorted by amount descending and then by `member_id` ascending. Members with zero payments are not listed.

@@ R27
### Overdue report
`report("overdue", None)` returns the list of ids of `PICKED_UP` bookings with `end < now`, sorted by `end` and then by booking id (numeric part).

@@ R28
### Return reminders
`tick()` processes time-based notifications: for every `PICKED_UP` booking whose `end - {{remind_h}} h <= now` and that has not been reminded yet, a `NOTIFICATION` event with `data["kind"] = "reminder"` and `data["booking_id"]` is recorded (in booking id order). A booking is reminded at most once.

@@ R29
### Notification settings
`set_notifications(member_id, kinds)` sets which notification kinds the member receives (a set of strings from {{notif_kinds}}); by default all kinds are enabled. A notification of a disabled kind is not recorded as an event (the underlying action still happens). Unknown kind → `INVALID_ARGUMENT`; unknown member → `NOT_FOUND`. Event `NOTIFICATIONS_SET`.

@@ R30
### Branches
The shop has branches: {{branch_list}}. `add_item` and `add_member` take an extra keyword argument `branch_id` (default `"{{branch_default}}"`; unknown branch → `NOT_FOUND`). A member can only book items of their own branch (`WRONG_BRANCH`). `item_status` is unchanged; `item_branch(item_id)` returns the item's current branch.

@@ R31
### Transfers
`transfer_item(item_id, to_branch)` moves an item to another branch. The transfer takes {{transfer_h}} h from `now`; during that time the item is not available (`ITEM_UNAVAILABLE`) and `item_status()` is `IN_TRANSIT`. Only allowed if the item has no active bookings (`INVALID_STATE`); same branch → `INVALID_ARGUMENT`; unknown branch → `NOT_FOUND`. The item belongs to the new branch immediately. Event `TRANSFER_STARTED`.

@@ R32
### Returns to another branch
`return_item` takes an extra keyword argument `branch_id` (default: the item's branch). Unknown branch → `NOT_FOUND`. If the item is returned to another branch, a `branch_fee` charge of {{branch_fee}} is added and the item now belongs to that branch. Existing bookings of the item stay valid.
