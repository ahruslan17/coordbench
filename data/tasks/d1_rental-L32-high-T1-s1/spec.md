# Lumen Gear Library: rental service backend

Build a Python package `rental` that implements the back-office logic of an equipment rental shop that rents out photo and video equipment.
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

| Category | Day rate | Deposit |
|---|---|---|
| `camera` | 34.45 | 440.00 |
| `lens` | 56.25 | 150.00 |
| `drone` | 46.75 | 380.00 |

## Core entities

**Items.** `add_item(item_id, category, value)` registers an item. `value` is the replacement value of the item (positive money).
- duplicate `item_id` → `DUPLICATE_ID`;
- unknown category or `value <= 0` → `INVALID_ARGUMENT`.

**Members.** `add_member(member_id, name, tier="BRONZE")` registers a member. `tier` is one of `BRONZE`, `SILVER`, `GOLD`.
- duplicate `member_id` → `DUPLICATE_ID`; unknown tier → `INVALID_ARGUMENT`.
- The tier given here is the member's *base tier* (see "Tier recalculation").

**Bookings.** A booking reserves one item for one member for a period `[start, end)`. Booking ids are strings assigned by the service: `"B1"`, `"B2"`, … in creation order.

Booking statuses: `BOOKED` → `PICKED_UP` → `RETURNED`, and `BOOKED` → `CANCELLED`.

An **active booking** is a booking in status `BOOKED` or `PICKED_UP`.

## Booking rules

`book(member_id, item_id, start, end, promo_code=None)` creates a booking and returns its id. Checks, in this order (the first failing check determines the error):
1. unknown member or item → `NOT_FOUND`;
2. `end <= start` or `start < now` → `INVALID_PERIOD`;
3. promo code checks (see "Promo codes") → `PROMO_INVALID`;
4. branch check (see "Branches") → `WRONG_BRANCH`;
5. member suspended → `MEMBER_SUSPENDED`;
6. member debt above the limit → `DEBT_LIMIT`;
7. concurrent booking limit reached → `LIMIT_EXCEEDED`;
8. the item is not available for the period → `ITEM_UNAVAILABLE`.

The item is **available** for `[start, end)` if the period does not overlap the *occupied interval* of any other active booking of the item. The occupied interval of a booking is:
- `[start, end)` for a `BOOKED` booking, and for a `PICKED_UP` booking while `now < end`;
- `[start, +∞)` for a `PICKED_UP` booking that is overdue (`now >= end`): an overdue item blocks all bookings until it is returned.
- extended by the maintenance buffer (see "Maintenance buffer").
The item must also not be blocked by any of the conditions below (repair, maintenance, transfer).

The **price** of the booking is computed when it is created (see "Pricing") and is charged to the member at that moment.

`quote(member_id, item_id, start, end, promo_code=None)` performs exactly the same checks as `book` and returns the price that `book` would charge, without changing any state.

`booking(booking_id)` returns an object with attributes `booking_id`, `member_id`, `item_id`, `start`, `end`, `status`, `price`. Unknown id → `NOT_FOUND`.

`cancel(booking_id)` cancels a `BOOKED` booking and returns the refunded amount.
- unknown id → `NOT_FOUND`; status other than `BOOKED` → `INVALID_STATE`.

`pick_up(booking_id)`: the member takes the item. Allowed only for a `BOOKED` booking when `start <= now < end`; otherwise `INVALID_STATE` (unknown id → `NOT_FOUND`).
- If the item is currently blocked (repair, maintenance or transfer) → `ITEM_UNAVAILABLE`.
- The deposit is held at this moment (see "Deposits").

`return_item(booking_id, damaged=False, branch_id=None)`: the member returns the item at `now`. Allowed only for a `PICKED_UP` booking; otherwise `INVALID_STATE` (unknown id → `NOT_FOUND`). Returns a **Settlement** with attributes:
- `booking_id`;
- `charges`: dict from charge kind to amount, containing only non-zero charges (kinds: `late_fee`, `damage_fee`, `branch_fee`);
- `deposit_refund`: amount of deposit returned to the member (`0.00` if none);
- `debt_added`: amount added to the member's debt by this return (`0.00` if none).

**Return processing order.** A successful `return_item` performs these steps in order:
1. booking becomes `RETURNED`;
2. charges are computed;
3. deposit is settled;
4. debt is updated;
5. suspension check;
6. maintenance check;
7. branch change of the item;
8. waitlist processing for the item.

**Debt.** Every member has a debt (initially `0.00`). `pay_debt(member_id, amount)` reduces the debt by `amount` and returns the remaining debt. `amount` must be positive and not greater than the debt, otherwise `INVALID_ARGUMENT`; unknown member → `NOT_FOUND`.

`member_status(member_id)` returns an object with attributes `member_id`, `tier`, `active_bookings` (number of active bookings), `debt`, `suspended_until`. Unknown member → `NOT_FOUND`.

`item_status(item_id)` returns one of `AVAILABLE`, `RENTED` (a booking of the item is `PICKED_UP`), or `REPAIR`, `MAINTENANCE`, `IN_TRANSIT` as defined below. If several apply, the first of `REPAIR`, `MAINTENANCE`, `IN_TRANSIT`, `RENTED` is returned. Unknown item → `NOT_FOUND`.

## Pricing

The rental is charged per **rental day**. The number of rental days is `ceil((end - start) / 24h)`. Rental day `i` (0-based) covers `[start + i·24h, start + (i+1)·24h)`; a day is identified by its starting instant.

The price is the sum of the following **price lines**. Each line is computed from unrounded values and then rounded once to 2 decimals (ROUND_HALF_EVEN); the price is the sum of the rounded lines.
1. `rental`: sum over rental days of the day rate (the category rate, multiplied by the seasonal factor on high-season days).
2. `weekend_surcharge`: see "Weekend surcharge".
3. `duration_discount` or `promo_discount` (negative): only the larger of the two applies, see "Promo codes".
4. `tier_discount` (negative): see "Tier discount".

Lines with amount 0 are omitted. The price is never negative.


**Examples.**
- For a BRONZE member and category camera, quoting from Sat 2031-02-15 09:00 UTC to Mon 2031-02-17 09:00 UTC (2 rental days, no promo code) gives the price 75.79.
- A BRONZE member books category camera from Sun 2031-02-23 09:00 UTC to Tue 2031-02-25 09:00 UTC and cancels it at Sat 2031-02-22 21:00 UTC (notice 12 h); the refund is 36.17.
- A BRONZE member picks up category camera at Tue 2031-02-18 09:00 UTC and returns it exactly at the end Wed 2031-02-19 09:00 UTC without damage; there are no charges, the deposit refund is 440.00 and the added debt is 0.00.

## Events

`events(since_seq=0)` returns the list of events with `seq > since_seq` in increasing `seq` order. An event has attributes `seq` (int), `type` (str), `at` (datetime, the clock time when it was recorded) and `data` (dict).

Events recorded by each successful call (in this order):

| Call | Events (data keys) |
|---|---|
| `add_item` | `ITEM_ADDED` {item_id} |
| `add_member` | `MEMBER_ADDED` {member_id} |
| `book` | `BOOKED` {booking_id, member_id, item_id, price, auto: False} |
| `cancel` | `CANCELLED` {booking_id, refund, reason: "member"}, then waitlist events |
| `pick_up` | `PICKED_UP` {booking_id} |
| `return_item` | `RETURNED` {booking_id, charges, deposit_refund, debt_added}; then `SUSPENDED` {member_id, until} if the return triggers a suspension; then `MAINTENANCE_STARTED` {item_id, until} and `CANCELLED` for each affected booking, if maintenance starts; then waitlist events |
| `pay_debt` | `DEBT_PAID` {member_id, amount} |
| `complete_repair` | `REPAIR_COMPLETED` {item_id} |
| `reschedule` | `RESCHEDULED` {booking_id, delta} |
| `add_bundle` | `BUNDLE_ADDED` {bundle_id} |
| `book_bundle` | `BOOKED` for each item, in bundle order |
| `join_waitlist` | `WAITLIST_JOINED` {member_id, item_id, position} |
| (waitlist events) | for each automatic booking: `BOOKED` {…, auto: True}, then `NOTIFICATION` {member_id, kind: "waitlist", booking_id} |
| `tick` | `NOTIFICATION` {member_id, kind: "reminder", booking_id} per reminded booking |
| `set_notifications` | `NOTIFICATIONS_SET` {member_id, kinds: sorted list} |
| `transfer_item` | `TRANSFER_STARTED` {item_id, to_branch, until} |

## Global rules

These rules apply to every part of the system, including all requirements below.

1. **Audit log.** Every successful call that changes state records exactly the events listed for it in the events table, in the listed order, and nothing else. A call that raises `DomainError` records no events. Read-only calls (`quote`, `booking`, `member_status`, `item_status`, `events`, `invoice`, `credit_notes`, `item_branch`, `report`) never record events. `seq` starts at 1 and increases by exactly 1 per event, with no gaps.
2. **Money.** Every monetary value returned anywhere (prices, refunds, charges, settlements, debts, invoice lines, report figures) is a `Decimal` with exactly two decimal places (exponent −2), never a `float` or `int`. Every amount is computed from unrounded inputs and rounded exactly once, half-even, at the level of its own line; totals are sums of already rounded lines. Never round an intermediate value (a day rate, a percentage, a per-day fee) before the line total.
3. **Errors.** No operation ever raises anything other than `DomainError` for invalid input or invalid state (no `KeyError`, `ValueError`, `AssertionError`, etc.). The `code` is always one of: `NOT_FOUND`, `DUPLICATE_ID`, `INVALID_ARGUMENT`, `INVALID_PERIOD`, `INVALID_STATE`, `ITEM_UNAVAILABLE`, `PROMO_INVALID`, `LIMIT_EXCEEDED`, `MEMBER_SUSPENDED`, `DEBT_LIMIT`, `WRONG_BRANCH`. Wrong argument types or malformed values (e.g. a naive datetime, a negative amount, an unknown report kind) → `INVALID_ARGUMENT`.

## Requirements

### Requirement 1: Seasonal rates
During the high season the day rate is multiplied by 1.15. A rental day is in the high season if its starting instant falls in one of these months (UTC): July, August, September.
The weekend surcharge is computed from the seasonal day rate.

**Examples.**
- The high season is July, August, September and its rate factor is 1.15. For a BRONZE member, category camera, a 2-day rental starting Tue 2031-07-01 09:00 UTC and ending Thu 2031-07-03 09:00 UTC costs 79.24.
- The high season is July, August, September. A rental day is seasonal only when its starting instant is in a high-season month: a one-day rental starting Mon 2031-06-30 09:00 UTC (the day before the season) and ending exactly at Tue 2031-07-01 09:00 UTC is not seasonal and costs 34.45 for category camera, BRONZE.


### Requirement 2: Weekend surcharge
A rental day whose starting instant falls on a Saturday or Sunday (UTC) costs an extra 10% of its day rate (the seasonal day rate on high-season days). The sum of these extras is the `weekend_surcharge` price line.
Discounts are computed from the sum of the `rental` and `weekend_surcharge` lines (unrounded), i.e. the surcharge is applied before any discount.

**Examples.**
- A BRONZE booking of category camera from Sat 2031-02-15 09:00 UTC to Sun 2031-02-16 09:00 UTC covers 1 rental day, including Saturday; each weekend day costs an extra 10% of its day rate, so the weekend surcharge is 3.44 and the price is 37.89.
- A BRONZE booking of category camera from Sat 2031-02-15 09:00 UTC to Mon 2031-02-17 09:00 UTC covers 2 rental days, including Saturday and Sunday; each weekend day costs an extra 10% of its day rate, so the weekend surcharge is 6.89 and the price is 75.79.


### Requirement 3: Duration discount
Rentals of 4 or more rental days get 7.5% off, 7 or more days get 15% off, 14 or more days get 25% off (only the highest applicable step). The discount is a percentage of the gross amount (the unrounded sum of the preceding price lines) and forms the `duration_discount` line.

**Examples.**
- A BRONZE rental of category camera for 3 rental days (Wed 2031-03-05 09:00 UTC to Sat 2031-03-08 09:00 UTC) gets the duration discount of 0% (steps: 4 days 7.5%, 7 days 15%, 14 days 25%); the price is 103.35.
- A BRONZE rental of category camera for 4 rental days (Wed 2031-03-05 09:00 UTC to Sun 2031-03-09 09:00 UTC) gets the duration discount of 7.5% (steps: 4 days 7.5%, 7 days 15%, 14 days 25%); the price is 130.65.
- A BRONZE rental of category camera for 7 rental days (Wed 2031-03-05 09:00 UTC to Wed 2031-03-12 09:00 UTC) gets the duration discount of 15% (steps: 4 days 7.5%, 7 days 15%, 14 days 25%); the price is 210.83.


### Requirement 4: Tier discount
Members get a discount by tier: BRONZE 0%, SILVER 5%, GOLD 8%. The discount applies to the gross amount after the duration or promo discount (unrounded values) and forms the `tier_discount` line.
The tier used is the member's tier at the moment the booking is created (or the quote is made).

**Examples.**
- A SILVER member rents category camera from Tue 2031-02-25 09:00 UTC to Thu 2031-02-27 09:00 UTC. The SILVER tier discount is 5% of the amount after any duration or promo discount; the price is 65.46.
- A GOLD member rents category camera from Tue 2031-02-25 09:00 UTC to Thu 2031-02-27 09:00 UTC. The GOLD tier discount is 8% of the amount after any duration or promo discount; the price is 63.39.


### Requirement 5: Promo codes
The following promo codes exist:

| Code | Kind | Value | Valid from | Valid to | Max uses |
|---|---|---|---|---|---|
| `YUGYP75` | percent | 12% | 2031-01-14T09:00:00+00:00 | 2031-04-14T09:00:00+00:00 | 100 |
| `GQVYB50` | fixed | 11.00 | 2031-01-14T09:00:00+00:00 | 2031-04-14T09:00:00+00:00 | 2 |
| `GXZQB55` | percent | 50% | 2030-11-15T09:00:00+00:00 | 2031-02-12T09:00:00+00:00 | 100 |
| `XNXHJ43` | fixed | 10.00 | 2031-02-23T09:00:00+00:00 | 2031-03-25T09:00:00+00:00 | 100 |

A code is valid at time `now` if `valid_from <= now < valid_to` and it has been used fewer than `max_uses` times. `book`/`quote` with an unknown or invalid code → `PROMO_INVALID`. A percentage code gives that percentage of the gross amount; a fixed code gives the fixed amount, but never more than the gross amount. The discount forms the `promo_discount` line.
A use is counted when a booking with the code is created; `quote` does not count a use; cancelling the booking does not give the use back.
A promo discount is **not combined** with the duration discount: only the larger of the two applies (if both are equal, the duration discount applies).

**Examples.**
- With promo code YUGYP75 (12% off, valid 2031-01-14T09:00:00+00:00 to 2031-04-14T09:00:00+00:00) a BRONZE booking of category camera from Fri 2031-02-14 09:00 UTC to Sun 2031-02-16 09:00 UTC costs 63.66 (the larger of the promo and duration discounts applies).
- With promo code GQVYB50 (a fixed 11.00 off, valid 2031-01-14T09:00:00+00:00 to 2031-04-14T09:00:00+00:00) a BRONZE booking of category camera from Fri 2031-02-14 09:00 UTC to Sun 2031-02-16 09:00 UTC costs 61.34 (the larger of the promo and duration discounts applies).
- Promo code GXZQB55 is valid until 2031-02-12T09:00:00+00:00; at exactly Wed 2031-02-12 09:00 UTC it is no longer valid (the window is half-open), so booking category camera from Wed 2031-02-12 10:00 UTC raises PROMO_INVALID.


### Requirement 6: Deposits
When an item is picked up, a deposit is held from the member: `camera` 440.00, `lens` 150.00, `drone` 380.00. When the item is returned, the deposit is returned to the member (`deposit_refund`).
Charges of the return are first covered by the deposit (see "Settlement with deposit").
A cancelled booking never had a deposit.

**Examples.**
- Category camera has the deposit 440.00. A BRONZE member picks it up at Sun 2031-03-16 09:00 UTC and returns it undamaged at Mon 2031-03-17 09:00 UTC; the deposit refund is 440.00 and the added debt is 0.00.
- Category lens has the deposit 150.00. A BRONZE member picks it up at Mon 2031-03-17 09:00 UTC and returns it undamaged at Tue 2031-03-18 09:00 UTC; the deposit refund is 150.00 and the added debt is 0.00.


### Requirement 7: Late fees
A return is late if it happens after the booking `end` plus the grace period (see "Grace period"). The number of late days is `ceil(lateness / 24h)`. Each late day is charged according to its position (marginal brackets, like tax brackets): days 1–3 cost 11.50 per day, days 4–7 cost 21.00 per day, every day after day 7 costs 32.00. The total is the `late_fee` charge.

**Examples.**
- A BRONZE member returns category camera at Fri 2031-03-28 10:01 UTC, 3 late days after the booking end Wed 2031-03-26 09:00 UTC plus the grace period of 1 h. The marginal late fee is the late_fee charge 34.50.
- A BRONZE member returns category camera at Sat 2031-03-29 10:01 UTC, 4 late days after the booking end Wed 2031-03-26 09:00 UTC plus the grace period of 1 h. The marginal late fee is the late_fee charge 55.50.
- A BRONZE member returns category camera at Wed 2031-04-02 10:01 UTC, 8 late days after the booking end Wed 2031-03-26 09:00 UTC plus the grace period of 1 h. The marginal late fee is the late_fee charge 150.50.


### Requirement 8: Grace period
Late fees start only after a grace period that depends on the member's tier at return time: BRONZE 1 h, SILVER 6 h, GOLD 24 h. Lateness is measured from `end + grace`: a return at `end + grace` or earlier is not late; a return at `end + grace + 1 minute` has 1 late day.
A return within the grace period does not count as a late return for suspensions.
A booking is listed as overdue only when `end + grace < now` (grace of the member's current tier).

**Examples.**
- A SILVER member has a grace period of 6 h. Returning category camera at Sat 2031-04-05 15:00 UTC is exactly at the grace boundary (the booking ends Sat 2031-04-05 09:00 UTC), so the return is not late and no late_fee charge is made.
- A SILVER member has a grace period of 6 h. Returning category camera at Sat 2031-04-05 15:01 UTC, one minute after the grace boundary Sat 2031-04-05 15:00 UTC, is one late day late and the late_fee charge is 11.50.


### Requirement 9: Damage
`return_item(booking_id, damaged=True)` marks the item as damaged. The member is charged 15% of the item value (`damage_fee` charge). The item status becomes `REPAIR`: while in repair the item cannot be booked for any period (`ITEM_UNAVAILABLE`) and bookings of it cannot be picked up (`ITEM_UNAVAILABLE`). Existing bookings of the item stay valid. `complete_repair(item_id)` returns the item to service (item not in repair → `INVALID_STATE`; unknown item → `NOT_FOUND`).

**Examples.**
- Category camera has the value 1000.00 and damage costs 15% of it. A BRONZE member returns it at Tue 2031-04-15 09:00 UTC with damaged=True; the damage_fee charge is 150.00 and the item status becomes REPAIR.
- An item of category camera that was returned damaged is in REPAIR. complete_repair puts it back into service: after the repair completes at Tue 2031-04-15 09:00 UTC the status is AVAILABLE.


### Requirement 10: Fee cap
The total of fines of one booking (`late_fee`, `damage_fee`) never exceeds the item value. If it would, the late fee is reduced first (down to 0), then the damage fee, until the total equals the item value.
The branch fee is not a fine and is not capped.

**Examples.**
- An item of category camera has the value 1000.00. A BRONZE return at Thu 2031-05-29 10:01 UTC is 35 late days late; the uncapped late fee would exceed the item value, so it is reduced to the value and the late_fee charge is 1000.00 (total fines 1000.00).
- The same item (value 1000.00) is returned damaged at Sat 2031-05-24 10:01 UTC after 30 late days. The late fee is reduced first and then the damage fee until the total equals the item value: late_fee 850.00, damage_fee 150.00, total 1000.00.


### Requirement 11: Cancellation refunds
The refund on cancellation depends on the notice `start - now`: at least 72 h → 100% of the price; at least 12 h → 50%; otherwise 0%.

**Examples.**
- A BRONZE booking of category camera from Sun 2031-05-04 09:00 UTC to Tue 2031-05-06 09:00 UTC has the price 72.34. It is cancelled at Thu 2031-05-01 09:00 UTC, a notice of exactly 72 h; the refund is 72.34 (100% of the price).
- A BRONZE booking of category camera from Sun 2031-05-04 09:00 UTC to Tue 2031-05-06 09:00 UTC has the price 72.34. It is cancelled at Sat 2031-05-03 21:00 UTC, a notice of exactly 12 h; the refund is 36.17 (50% of the price).
- A BRONZE booking of category camera from Sun 2031-05-04 09:00 UTC to Tue 2031-05-06 09:00 UTC has the price 72.34. It is cancelled at Sat 2031-05-03 22:00 UTC, a notice of exactly 11 h; the refund is 0.00 (0% of the price).


### Requirement 12: Concurrent booking limits
A member may have at most BRONZE 1, SILVER 4, GOLD 5 active bookings. A booking that would exceed the limit → `LIMIT_EXCEEDED`.
Each item of a bundle booking counts as one booking.

**Examples.**
- A GOLD member may have at most 5 active bookings. Booking 5 different items for the same period Sat 2031-02-15 09:00 UTC to Sun 2031-02-16 09:00 UTC succeeds, and the next booking raises LIMIT_EXCEEDED.
- A GOLD member with the limit of 5 active bookings cancels one of them and can then book the 6th item; cancelling frees a slot.


### Requirement 13: Tier recalculation
A member's **payments** in a window are: booking prices charged in the window, minus refunds made in the window, plus debt payments (`pay_debt`) made in the window. A member's tier at time `now` is the higher of the base tier and the tier earned by payments in the window `(now - 90 days, now]` (a payment made at `now` counts immediately; a payment made exactly 90 days ago no longer counts): SILVER from 350.00, GOLD from 1350.00. The tier is recomputed whenever it is used, so it can go up and down over time. `member_status().tier` shows the current tier.

**Examples.**
- Tiers come from payments in the window: at now Thu 2031-02-13 09:00 UTC a BRONZE member books category camera for 51 rental days (Fri 2031-02-14 09:00 UTC to Sun 2031-04-06 09:00 UTC); the price 1356.47 is at least the GOLD threshold 1350.00 (SILVER starts at 350.00), so the member's tier becomes GOLD.
- The payment is made at Thu 2031-02-13 09:00 UTC and the window is the half-open (90 days before now, now]. At now Wed 2031-05-14 08:59 UTC the payment is still inside the window, so the tier is still GOLD; at Wed 2031-05-14 09:00 UTC it is exactly 90 days old and outside the window, so the tier falls back to BRONZE.
- The base tier is a floor: a SILVER member with no payments in the window stays SILVER at Thu 2031-02-13 09:00 UTC, below the GOLD threshold 1350.00.


### Requirement 14: Suspensions
If a member has 2 late returns within any window of 90 days, the member is suspended for 14 days starting at the return that completed the series. A suspended member cannot book (`MEMBER_SUSPENDED`); existing bookings are not affected. Returns that happened before the end of a previous suspension do not count again for a new one. `member_status()` has the attribute `suspended_until` (datetime or `None` if not suspended now). Event `SUSPENDED`.

**Examples.**
- 2 late returns (each one day after end plus the GOLD grace period) within any 90-day window give a 14-day suspension starting at the return that completed the series (Wed 2031-02-19 09:01 UTC); until Wed 2031-03-05 09:01 UTC booking raises MEMBER_SUSPENDED.
- The suspension period is half-open: after the 2 late returns that suspend the member until Wed 2031-03-05 09:01 UTC, at exactly Wed 2031-03-05 09:01 UTC the member is no longer suspended and can book again.


### Requirement 15: Debt limit
A member whose debt is greater than 20.00 cannot book (`DEBT_LIMIT`).

**Examples.**
- The debt limit is 20.00. An item of category camera with value 9733.33 is returned damaged, so the 15% damage fee is 1460.00, the deposit 440.00 covers part of it, so the added debt is 1020.00; the debt is above the limit, so booking raises DEBT_LIMIT. Paying the debt down to exactly 20.00 allows the booking.
- The limit is strict: a debt of exactly 20.01 (one cent above the limit 20.00) still blocks a booking with DEBT_LIMIT; paying that last cent down to 20.00 allows it.


### Requirement 16: Rescheduling
`reschedule(booking_id, new_start, new_end)` moves a `BOOKED` booking to a new period and returns the price difference (positive: charged extra; negative: refunded). The new period is validated like a new booking (`INVALID_PERIOD`, `ITEM_UNAVAILABLE`), ignoring the booking itself. The new price is computed with the rules valid at `now`, for the same member and item.
The promo code of the booking (if any) is applied again without checking its validity and without counting a new use.
Unknown id → `NOT_FOUND`; status other than `BOOKED` → `INVALID_STATE`.

**Examples.**
- A GOLD member books category camera from Sat 2031-02-15 09:00 UTC to Sun 2031-02-16 09:00 UTC (price 34.86) and reschedules it to Tue 2031-02-18 09:00 UTC to Sat 2031-02-22 09:00 UTC; the new price is 117.26 and the returned difference is 82.40.
- A GOLD member shortens category camera from Sat 2031-02-15 09:00 UTC to Wed 2031-02-19 09:00 UTC (123.13) to Sat 2031-02-15 09:00 UTC to Sun 2031-02-16 09:00 UTC (34.86); the returned difference is negative, -88.27.


### Requirement 17: Maintenance buffer
After every booking the item needs 4 h of service: the occupied interval of every active booking is extended by 4 h after its end. A new booking must also end at least 4 h before the start of the next booking of the item.

**Examples.**
- After every booking the item needs a 4 h buffer. A GOLD member books category camera from Sat 2031-02-15 09:00 UTC to Sun 2031-02-16 09:00 UTC; a booking starting at Sun 2031-02-16 09:00 UTC or at Sun 2031-02-16 12:59 UTC is unavailable, while one starting exactly at Sun 2031-02-16 13:00 UTC is allowed.
- The buffer also applies before the next booking: with a 4 h buffer and an existing booking from Tue 2031-02-18 09:00 UTC to Wed 2031-02-19 09:00 UTC, a booking ending at Tue 2031-02-18 05:01 UTC is unavailable and one ending exactly at Tue 2031-02-18 05:00 UTC is allowed.


### Requirement 18: Bundles
`add_bundle(bundle_id, item_ids)` defines a bundle of at least 2 distinct existing items (otherwise `INVALID_ARGUMENT`; duplicate id → `DUPLICATE_ID`; unknown item → `NOT_FOUND`). `book_bundle(member_id, bundle_id, start, end, promo_code=None)` books all items of the bundle for the same period and returns the list of booking ids in the bundle's item order. Either all items are booked or none (the first failing item's error is raised). Each item is priced separately as a normal booking.
Each item booking of the bundle checks and uses the promo code exactly like a separate booking, in bundle order (so a bundle can exhaust a code and then fail with `PROMO_INVALID`).

**Examples.**
- A bundle [I2, I1] of categories lens and camera is booked from Sat 2031-02-15 09:00 UTC to Mon 2031-02-17 09:00 UTC; the booking ids come in bundle order and each item is priced separately (113.85 and 69.73 for a GOLD member).
- A bundle needs at least two distinct existing items: one item or the same item twice raises INVALID_ARGUMENT.
- A bundle is all-or-nothing: when one of its items is already booked for Sat 2031-02-15 09:00 UTC to Mon 2031-02-17 09:00 UTC, book_bundle raises ITEM_UNAVAILABLE and the member has no new bookings.


### Requirement 19: Waitlist
`join_waitlist(member_id, item_id, start, end)` puts the member in the waitlist for the item and period, and returns the position in the item's queue (1-based). Only allowed if the item is **not** available for that period (otherwise `INVALID_STATE`).
When the item is returned or a booking of it is cancelled, the queue of that item is processed in order: entries whose `start` is already in the past are removed; for each remaining entry, if the item is available for its period and the member may book it, a booking is created automatically (priced and charged as a normal booking at that moment) and the entry is removed. Entries that cannot be served stay in the queue.
A member who is at the concurrent booking limit is skipped.
A suspended member is skipped.
A member whose debt is above the limit is skipped.
A member of another branch than the item's current branch is skipped.
Events: `WAITLIST_JOINED`, and for each automatic booking `BOOKED` (with `data["auto"] = True`) followed by `NOTIFICATION` with `data["kind"] = "waitlist"`.

**Examples.**
- With item I1 busy from Sat 2031-02-15 09:00 UTC to Tue 2031-02-18 09:00 UTC, W1 joins the waitlist for Sun 2031-02-16 09:00 UTC to Mon 2031-02-17 09:00 UTC and gets position 1. Cancelling the holder's booking auto-books W1 at the price 34.86 and records BOOKED (auto) followed by a waitlist NOTIFICATION.
- The waitlist is only for unavailable periods: the item is free from Sun 2031-02-16 09:00 UTC to Mon 2031-02-17 09:00 UTC, so join_waitlist raises INVALID_STATE.


### Requirement 20: Scheduled maintenance
After every 3 returns of an item (counted since it was added or since its last maintenance), the item goes into maintenance for 24 h starting at the return. During maintenance the item is not available and cannot be picked up (`ITEM_UNAVAILABLE`); `item_status()` is `MAINTENANCE`. Active `BOOKED` bookings of the item whose period overlaps the maintenance are cancelled with a full refund (event `CANCELLED` with `data["reason"] = "maintenance"`).

**Examples.**
- After every 3 returns an item goes into maintenance for 24 h. The 3-th cycle ends at Fri 2031-02-21 08:00 UTC; until Sat 2031-02-22 08:00 UTC the item is in MAINTENANCE and booking is unavailable, while at exactly Sat 2031-02-22 08:00 UTC it is AVAILABLE again.
- Maintenance starts only after 3 returns: 2 returns of item I2 leave it AVAILABLE.


### Requirement 21: Invoices
`invoice(booking_id)` returns an object with attributes `lines` (list of objects with `kind` and `amount`, in price line order, followed by return charges in the order `late_fee`, `damage_fee`, `branch_fee`) and `total` (sum of lines). Price lines are those of "Pricing"; charges appear once the booking is returned. Unknown id → `NOT_FOUND`.
The deposit is not an invoice line.

**Examples.**
- The invoice of a SILVER booking of category camera from Fri 2031-02-14 09:00 UTC to Sat 2031-02-22 09:00 UTC lists the price lines in order (rental 275.60 + weekend_surcharge 6.89 + duration_discount -42.37 + tier_discount -12.01) and its total is 228.11.
- An invoice for an unknown booking id raises NOT_FOUND.
- After a return at Wed 2031-02-19 09:00 UTC with the late_fee charge 23.00, the invoice ends with the late_fee line and its total is the price 34.86 plus the charge.


### Requirement 22: Settlement with deposit
On return, the charges are covered by the deposit first: `deposit_refund = max(0, deposit - charges)`. If the charges exceed the deposit, the shortfall is added to the member's debt (`debt_added`).

**Examples.**
- Category camera has the deposit 440.00. A BRONZE return at Thu 2031-05-15 10:01 UTC is 1 late day late, so the charges are 11.50; the deposit refund is 428.50 and the debt added is 0.00.
- Category camera has the deposit 440.00. A BRONZE return at Sun 2031-06-01 10:01 UTC is 18 late days late, so the charges are 470.50; the deposit refund is 0.00 and the debt added is 30.50.
- Category camera has the deposit 440.00. A BRONZE return at Thu 2031-05-15 09:00 UTC produces charges of exactly 440.00, equal to the deposit; the deposit refund is 0.00 and the debt added is 0.00.


### Requirement 23: Credit notes
When a refund is made (cancellation, or cancellation due to maintenance, or a negative reschedule difference), a credit note is issued. `credit_notes(booking_id)` returns the list of credit notes of the booking, each with attributes `booking_id`, `amount` (negative) and `reason` (`"cancellation"`, `"maintenance"`, `"reschedule"`). A refund of 0 issues no credit note.
`invoice(booking_id).total` does not include credit notes.

**Examples.**
- A BRONZE booking of category camera from Sun 2031-02-23 09:00 UTC to Tue 2031-02-25 09:00 UTC (price 72.34) is cancelled at Thu 2031-02-20 09:00 UTC with the refund 72.34; one credit note is issued for the negative amount -72.34.
- A booked but not refunded booking has no credit notes yet: credit_notes returns an empty list.
- A refund of 0 issues no credit note: cancelling at Sat 2031-02-22 22:00 UTC gives less than the 12 h notice, so the refund is 0.00 and credit_notes stays empty.


### Requirement 24: Revenue report
`report("revenue", (year, month))` returns a dict `category → amount` with the revenue of the month (UTC) for every category that has items: booking prices at the time they are charged, plus charges at return time, minus refunds at refund time. Deposits are not revenue.

**Examples.**
- Revenue of 2031-02 groups booking prices by category: a camera booking priced 72.34 and a lens booking priced 56.25 appear under their categories.
- A booking priced 37.89 is revenue in 2031-02; its refund 37.89 at Thu 2031-03-13 09:00 UTC is negative revenue in 2031-03.


### Requirement 25: Utilization report
`report("utilization", (from_, to))` returns a dict `item_id → Decimal` for every item: the fraction of `[from_, to)` during which the item was with a member (from pick-up to return, or to `now` if not yet returned), rounded to 4 decimal places half-even.

**Examples.**
- Utilization of Fri 2031-02-14 09:00 UTC to Sat 2031-02-15 09:00 UTC is the rented fraction: I1 is picked up at Fri 2031-02-14 09:00 UTC and returned at Fri 2031-02-14 21:00 UTC, so its fraction is 0.5000; I2 was never rented, so its fraction is 0.0000.
- An item not yet returned counts from pick-up to now: I1 is picked up at Fri 2031-02-14 09:00 UTC and still out at Fri 2031-02-14 17:00 UTC, so its utilization of Fri 2031-02-14 09:00 UTC to Sat 2031-02-15 09:00 UTC is 0.3333.


### Requirement 26: Top members report
`report("top_members", (from_, to))` returns a list of `(member_id, amount)` tuples for the 3 members with the highest payments in `[from_, to)` (booking prices charged in the interval, minus refunds made in it, plus debt payments made in it), sorted by amount descending and then by `member_id` ascending. Members with zero payments are not listed.

**Examples.**
- The top_members report of Thu 2031-02-13 09:00 UTC to Fri 2031-02-14 09:00 UTC ranks at most 3 members by payments descending and then member id ascending: M2 101.42; M1 69.73; M4 69.73.
- Members with zero payments are not listed: M0 never pays, so the report contains only M1 with 34.86.


### Requirement 27: Overdue report
`report("overdue", None)` returns the list of ids of `PICKED_UP` bookings with `end < now`, sorted by `end` and then by booking id (numeric part).

**Examples.**
- With the GOLD grace period of 24 h, a booking ending at Sat 2031-02-15 09:00 UTC is not overdue at exactly Sun 2031-02-16 09:00 UTC and becomes overdue one minute later.
- The overdue list is sorted by end and then by booking id: at Mon 2031-02-17 09:01 UTC the order is [bid4, bid5, bid3], and returning bid4 removes it.


### Requirement 28: Return reminders
`tick()` processes time-based notifications: for every `PICKED_UP` booking whose `end - 2 h <= now` and that has not been reminded yet, a `NOTIFICATION` event with `data["kind"] = "reminder"` and `data["booking_id"]` is recorded (in booking id order). A booking is reminded at most once.

**Examples.**
- A reminder is due when end - 2 h <= now: for a booking ending at Sun 2031-02-16 09:00 UTC the threshold is Sun 2031-02-16 07:00 UTC; tick before it sends nothing, and at exactly Sun 2031-02-16 07:00 UTC one reminder is sent, at most once.
- Only picked-up bookings are reminded: at Sun 2031-02-16 08:59 UTC the picked-up booking b2 is reminded, while the still BOOKED (not picked up) booking is not.


### Requirement 29: Notification settings
`set_notifications(member_id, kinds)` sets which notification kinds the member receives (a set of strings from `"reminder"`, `"waitlist"`); by default all kinds are enabled. A notification of a disabled kind is not recorded as an event (the underlying action still happens). Unknown kind → `INVALID_ARGUMENT`; unknown member → `NOT_FOUND`. Event `NOTIFICATIONS_SET`.

**Examples.**
- set_notifications stores the kinds and records NOTIFICATIONS_SET with the sorted list: setting ['reminder', 'waitlist'] gives ['reminder', 'waitlist'].
- A disabled notification kind is not recorded: with all kinds disabled, tick sends no NOTIFICATION even though the reminder is due.
- An unknown notification kind raises INVALID_ARGUMENT and an unknown member raises NOT_FOUND.


### Requirement 30: Branches
The shop has branches: `old_town`, `harbor`, `central`. `add_item` and `add_member` take an extra keyword argument `branch_id` (default `"old_town"`; unknown branch → `NOT_FOUND`). A member can only book items of their own branch (`WRONG_BRANCH`). `item_status` is unchanged; `item_branch(item_id)` returns the item's current branch.

**Examples.**
- Items and members have branches. Item I1 and member M1 are in branch harbor, so M1 can book; members from central or from the default branch old_town get WRONG_BRANCH.
- The default branch is old_town; an unknown branch id raises NOT_FOUND.


### Requirement 31: Transfers
`transfer_item(item_id, to_branch)` moves an item to another branch. The transfer takes 24 h from `now`; during that time the item is not available (`ITEM_UNAVAILABLE`) and `item_status()` is `IN_TRANSIT`. Only allowed if the item has no active bookings (`INVALID_STATE`); same branch → `INVALID_ARGUMENT`; unknown branch → `NOT_FOUND`. The item belongs to the new branch immediately. Event `TRANSFER_STARTED`.

**Examples.**
- A transfer to harbor starts at Thu 2031-02-13 09:00 UTC and takes 24 h, so until Fri 2031-02-14 09:00 UTC the item is IN_TRANSIT and unavailable; at exactly Fri 2031-02-14 09:00 UTC it can be booked in the new branch.
- A transfer to the same branch old_town raises INVALID_ARGUMENT, an unknown branch raises NOT_FOUND, and an item with an active booking cannot be transferred (INVALID_STATE).


### Requirement 32: Returns to another branch
`return_item` takes an extra keyword argument `branch_id` (default: the item's branch). Unknown branch → `NOT_FOUND`. If the item is returned to another branch, a `branch_fee` charge of 12.50 is added and the item now belongs to that branch. Existing bookings of the item stay valid.

**Examples.**
- Returning category camera to another branch adds the branch_fee 12.50 and moves the item to central.
- Returning to the item's own branch old_town adds no branch_fee and keeps the item there.
