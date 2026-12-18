# Cedar Ridge Gear Hire: rental service backend

Build a Python package `rental` that implements the back-office logic of an equipment rental shop that rents out outdoor gear.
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
| `tent` | 25.25 | 305.00 |
| `kayak` | 9.00 | 285.00 |
| `sleeping_bag` | 18.60 | 50.00 |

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
3. branch check (see "Branches") → `WRONG_BRANCH`;
4. member debt above the limit → `DEBT_LIMIT`;
5. concurrent booking limit reached → `LIMIT_EXCEEDED`;
6. the item is not available for the period → `ITEM_UNAVAILABLE`.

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

`return_item(booking_id, branch_id=None)`: the member returns the item at `now`. Allowed only for a `PICKED_UP` booking; otherwise `INVALID_STATE` (unknown id → `NOT_FOUND`). Returns a **Settlement** with attributes:
- `booking_id`;
- `charges`: dict from charge kind to amount, containing only non-zero charges (kinds: `late_fee`, `branch_fee`);
- `deposit_refund`: amount of deposit returned to the member (`0.00` if none);
- `debt_added`: amount added to the member's debt by this return (`0.00` if none).
All charges of a return are added to the member's debt.

**Return processing order.** A successful `return_item` performs these steps in order:
1. booking becomes `RETURNED`;
2. charges are computed;
3. deposit is settled;
4. debt is updated;
5. maintenance check;
6. branch change of the item;
7. waitlist processing for the item.

**Debt.** Every member has a debt (initially `0.00`). `pay_debt(member_id, amount)` reduces the debt by `amount` and returns the remaining debt. `amount` must be positive and not greater than the debt, otherwise `INVALID_ARGUMENT`; unknown member → `NOT_FOUND`.

`member_status(member_id)` returns an object with attributes `member_id`, `tier`, `active_bookings` (number of active bookings), `debt`. Unknown member → `NOT_FOUND`.

`item_status(item_id)` returns one of `AVAILABLE`, `RENTED` (a booking of the item is `PICKED_UP`), or `MAINTENANCE` as defined below. If several apply, the first of `MAINTENANCE`, `RENTED` is returned. Unknown item → `NOT_FOUND`.

## Pricing

The rental is charged per **rental day**. The number of rental days is `ceil((end - start) / 24h)`. Rental day `i` (0-based) covers `[start + i·24h, start + (i+1)·24h)`; a day is identified by its starting instant.

The price is the sum of the following **price lines**. Each line is computed from unrounded values and then rounded once to 2 decimals (ROUND_HALF_EVEN); the price is the sum of the rounded lines.
1. `rental`: sum over rental days of the day rate (the category rate, multiplied by the seasonal factor on high-season days).

Lines with amount 0 are omitted. The price is never negative.


**Examples.**
- For a BRONZE member and category tent, quoting from Sat 2031-03-22 09:00 UTC to Mon 2031-03-24 09:00 UTC (2 rental days, no promo code) gives the price 50.50.
- A BRONZE member books category tent from Sun 2031-03-30 09:00 UTC to Tue 2031-04-01 09:00 UTC and cancels it at Sat 2031-03-29 09:00 UTC (notice 24 h); the refund is 25.25.
- A BRONZE member picks up category tent at Tue 2031-03-25 09:00 UTC and returns it exactly at the end Wed 2031-03-26 09:00 UTC without damage; there are no charges, the deposit refund is 305.00 and the added debt is 0.00.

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
| `return_item` | `RETURNED` {booking_id, charges, deposit_refund, debt_added}; then `MAINTENANCE_STARTED` {item_id, until} and `CANCELLED` for each affected booking, if maintenance starts; then waitlist events |
| `pay_debt` | `DEBT_PAID` {member_id, amount} |
| `reschedule` | `RESCHEDULED` {booking_id, delta} |
| `join_waitlist` | `WAITLIST_JOINED` {member_id, item_id, position} |
| (waitlist events) | for each automatic booking: `BOOKED` {…, auto: True}, then `NOTIFICATION` {member_id, kind: "waitlist", booking_id} |

## Global rules

These rules apply to every part of the system, including all requirements below.

1. **Audit log.** Every successful call that changes state records exactly the events listed for it in the events table, in the listed order, and nothing else. A call that raises `DomainError` records no events. Read-only calls (`quote`, `booking`, `member_status`, `item_status`, `events`, `invoice`, `item_branch`, `report`) never record events. `seq` starts at 1 and increases by exactly 1 per event, with no gaps.
2. **Money.** Every monetary value returned anywhere (prices, refunds, charges, settlements, debts, invoice lines, report figures) is a `Decimal` with exactly two decimal places (exponent −2), never a `float` or `int`. Every amount is computed from unrounded inputs and rounded exactly once, half-even, at the level of its own line; totals are sums of already rounded lines. Never round an intermediate value (a day rate, a percentage, a per-day fee) before the line total.
3. **Atomicity.** An operation that raises `DomainError` leaves the service in exactly the state it was in before the call: no booking, debt, promo usage, waitlist entry, counter, item status or event is changed or recorded. This includes multi-step operations (a bundle booking, a return that triggers waitlist processing).

## Requirements

### Requirement 1: Seasonal rates
During the high season the day rate is multiplied by 1.2. A rental day is in the high season if its starting instant falls in one of these months (UTC): November, December, January.

**Examples.**
- The high season is November, December, January and its rate factor is 1.2. For a BRONZE member, category tent, a 2-day rental starting Sat 2031-11-01 09:00 UTC and ending Mon 2031-11-03 09:00 UTC costs 60.60.
- The high season is November, December, January. A rental day is seasonal only when its starting instant is in a high-season month: a one-day rental starting Fri 2031-10-31 09:00 UTC (the day before the season) and ending exactly at Sat 2031-11-01 09:00 UTC is not seasonal and costs 25.25 for category tent, BRONZE.


### Requirement 2: Deposits
When an item is picked up, a deposit is held from the member: `tent` 305.00, `kayak` 285.00, `sleeping_bag` 50.00. When the item is returned, the deposit is returned to the member (`deposit_refund`).
A cancelled booking never had a deposit.

**Examples.**
- Category tent has the deposit 305.00. A BRONZE member picks it up at Sun 2031-04-20 09:00 UTC and returns it undamaged at Mon 2031-04-21 09:00 UTC; the deposit refund is 305.00 and the added debt is 0.00.
- Category kayak has the deposit 285.00. A BRONZE member picks it up at Mon 2031-04-21 09:00 UTC and returns it undamaged at Tue 2031-04-22 09:00 UTC; the deposit refund is 285.00 and the added debt is 0.00.


### Requirement 3: Late fees
A return is late if it happens after the booking `end`. The number of late days is `ceil(lateness / 24h)`. Each late day is charged according to its position (marginal brackets, like tax brackets): days 1–2 cost 3.50 per day, days 3–5 cost 7.50 per day, every day after day 5 costs 21.50. The total is the `late_fee` charge.

**Examples.**
- A BRONZE member returns category tent at Thu 2031-05-01 09:01 UTC, 2 late days after the booking end Wed 2031-04-30 09:00 UTC plus the grace period of 0 h. The marginal late fee is the late_fee charge 7.00.
- A BRONZE member returns category tent at Fri 2031-05-02 09:01 UTC, 3 late days after the booking end Wed 2031-04-30 09:00 UTC plus the grace period of 0 h. The marginal late fee is the late_fee charge 14.50.
- A BRONZE member returns category tent at Mon 2031-05-05 09:01 UTC, 6 late days after the booking end Wed 2031-04-30 09:00 UTC plus the grace period of 0 h. The marginal late fee is the late_fee charge 51.00.


### Requirement 4: Cancellation refunds
The refund on cancellation depends on the notice `start - now`: at least 72 h → 100% of the price; at least 24 h → 50%; otherwise 0%.

**Examples.**
- A BRONZE booking of category tent from Sun 2031-06-08 09:00 UTC to Tue 2031-06-10 09:00 UTC has the price 50.50. It is cancelled at Thu 2031-06-05 09:00 UTC, a notice of exactly 72 h; the refund is 50.50 (100% of the price).
- A BRONZE booking of category tent from Sun 2031-06-08 09:00 UTC to Tue 2031-06-10 09:00 UTC has the price 50.50. It is cancelled at Sat 2031-06-07 09:00 UTC, a notice of exactly 24 h; the refund is 25.25 (50% of the price).
- A BRONZE booking of category tent from Sun 2031-06-08 09:00 UTC to Tue 2031-06-10 09:00 UTC has the price 50.50. It is cancelled at Sat 2031-06-07 10:00 UTC, a notice of exactly 23 h; the refund is 0.00 (0% of the price).


### Requirement 5: Concurrent booking limits
A member may have at most BRONZE 2, SILVER 4, GOLD 6 active bookings. A booking that would exceed the limit → `LIMIT_EXCEEDED`.

**Examples.**
- A GOLD member may have at most 6 active bookings. Booking 6 different items for the same period Sat 2031-03-22 09:00 UTC to Sun 2031-03-23 09:00 UTC succeeds, and the next booking raises LIMIT_EXCEEDED.
- A GOLD member with the limit of 6 active bookings cancels one of them and can then book the 7th item; cancelling frees a slot.


### Requirement 6: Tier recalculation
A member's **payments** in a window are: booking prices charged in the window, minus refunds made in the window, plus debt payments (`pay_debt`) made in the window. A member's tier at time `now` is the higher of the base tier and the tier earned by payments in the window `(now - 120 days, now]` (a payment made at `now` counts immediately; a payment made exactly 120 days ago no longer counts): SILVER from 350.00, GOLD from 800.00. The tier is recomputed whenever it is used, so it can go up and down over time. `member_status().tier` shows the current tier.

**Examples.**
- Tiers come from payments in the window: at now Thu 2031-03-20 09:00 UTC a BRONZE member books category tent for 32 rental days (Fri 2031-03-21 09:00 UTC to Tue 2031-04-22 09:00 UTC); the price 808.00 is at least the GOLD threshold 800.00 (SILVER starts at 350.00), so the member's tier becomes GOLD.
- The payment is made at Thu 2031-03-20 09:00 UTC and the window is the half-open (120 days before now, now]. At now Fri 2031-07-18 08:59 UTC the payment is still inside the window, so the tier is still GOLD; at Fri 2031-07-18 09:00 UTC it is exactly 120 days old and outside the window, so the tier falls back to BRONZE.
- The base tier is a floor: a SILVER member with no payments in the window stays SILVER at Thu 2031-03-20 09:00 UTC, below the GOLD threshold 800.00.


### Requirement 7: Debt limit
A member whose debt is greater than 50.00 cannot book (`DEBT_LIMIT`).

**Examples.**
- The debt limit is 50.00. A return at Thu 2031-03-27 09:01 UTC is 6 late days late, so the late fee becomes the debt 51.00, which is above the limit; booking raises DEBT_LIMIT. Paying the debt down to exactly 50.00 allows the booking.
- The limit is strict: a debt of exactly 50.01 (one cent above the limit 50.00) still blocks a booking with DEBT_LIMIT; paying that last cent down to 50.00 allows it.


### Requirement 8: Rescheduling
`reschedule(booking_id, new_start, new_end)` moves a `BOOKED` booking to a new period and returns the price difference (positive: charged extra; negative: refunded). The new period is validated like a new booking (`INVALID_PERIOD`, `ITEM_UNAVAILABLE`), ignoring the booking itself. The new price is computed with the rules valid at `now`, for the same member and item.
Unknown id → `NOT_FOUND`; status other than `BOOKED` → `INVALID_STATE`.

**Examples.**
- A GOLD member books category tent from Sat 2031-03-22 09:00 UTC to Sun 2031-03-23 09:00 UTC (price 25.25) and reschedules it to Tue 2031-03-25 09:00 UTC to Sat 2031-03-29 09:00 UTC; the new price is 101.00 and the returned difference is 75.75.
- A GOLD member shortens category tent from Sat 2031-03-22 09:00 UTC to Wed 2031-03-26 09:00 UTC (101.00) to Sat 2031-03-22 09:00 UTC to Sun 2031-03-23 09:00 UTC (25.25); the returned difference is negative, -75.75.


### Requirement 9: Maintenance buffer
After every booking the item needs 1 h of service: the occupied interval of every active booking is extended by 1 h after its end. A new booking must also end at least 1 h before the start of the next booking of the item.

**Examples.**
- After every booking the item needs a 1 h buffer. A GOLD member books category tent from Sat 2031-03-22 09:00 UTC to Sun 2031-03-23 09:00 UTC; a booking starting at Sun 2031-03-23 09:00 UTC or at Sun 2031-03-23 09:59 UTC is unavailable, while one starting exactly at Sun 2031-03-23 10:00 UTC is allowed.
- The buffer also applies before the next booking: with a 1 h buffer and an existing booking from Tue 2031-03-25 09:00 UTC to Wed 2031-03-26 09:00 UTC, a booking ending at Tue 2031-03-25 08:01 UTC is unavailable and one ending exactly at Tue 2031-03-25 08:00 UTC is allowed.


### Requirement 10: Waitlist
`join_waitlist(member_id, item_id, start, end)` puts the member in the waitlist for the item and period, and returns the position in the item's queue (1-based). Only allowed if the item is **not** available for that period (otherwise `INVALID_STATE`).
When the item is returned or a booking of it is cancelled, the queue of that item is processed in order: entries whose `start` is already in the past are removed; for each remaining entry, if the item is available for its period and the member may book it, a booking is created automatically (priced and charged as a normal booking at that moment) and the entry is removed. Entries that cannot be served stay in the queue.
A member who is at the concurrent booking limit is skipped.
A member whose debt is above the limit is skipped.
A member of another branch than the item's current branch is skipped.
Events: `WAITLIST_JOINED`, and for each automatic booking `BOOKED` (with `data["auto"] = True`) followed by `NOTIFICATION` with `data["kind"] = "waitlist"`.

**Examples.**
- With item I1 busy from Sat 2031-03-22 09:00 UTC to Tue 2031-03-25 09:00 UTC, W1 joins the waitlist for Sun 2031-03-23 09:00 UTC to Mon 2031-03-24 09:00 UTC and gets position 1. Cancelling the holder's booking auto-books W1 at the price 25.25 and records BOOKED (auto) followed by a waitlist NOTIFICATION.
- The waitlist is only for unavailable periods: the item is free from Sun 2031-03-23 09:00 UTC to Mon 2031-03-24 09:00 UTC, so join_waitlist raises INVALID_STATE.


### Requirement 11: Scheduled maintenance
After every 5 returns of an item (counted since it was added or since its last maintenance), the item goes into maintenance for 48 h starting at the return. During maintenance the item is not available and cannot be picked up (`ITEM_UNAVAILABLE`); `item_status()` is `MAINTENANCE`. Active `BOOKED` bookings of the item whose period overlaps the maintenance are cancelled with a full refund (event `CANCELLED` with `data["reason"] = "maintenance"`).

**Examples.**
- After every 5 returns an item goes into maintenance for 48 h. The 5-th cycle ends at Thu 2031-04-03 08:00 UTC; until Sat 2031-04-05 08:00 UTC the item is in MAINTENANCE and booking is unavailable, while at exactly Sat 2031-04-05 08:00 UTC it is AVAILABLE again.
- Maintenance starts only after 5 returns: 4 returns of item I2 leave it AVAILABLE.


### Requirement 12: Invoices
`invoice(booking_id)` returns an object with attributes `lines` (list of objects with `kind` and `amount`, in price line order, followed by return charges in the order `late_fee`, `branch_fee`) and `total` (sum of lines). Price lines are those of "Pricing"; charges appear once the booking is returned. Unknown id → `NOT_FOUND`.
The deposit is not an invoice line.

**Examples.**
- The invoice of a SILVER booking of category tent from Fri 2031-03-21 09:00 UTC to Sat 2031-03-29 09:00 UTC lists the price lines in order (rental 202.00) and its total is 202.00.
- An invoice for an unknown booking id raises NOT_FOUND.
- After a return at Tue 2031-03-25 09:00 UTC with the late_fee charge 7.00, the invoice ends with the late_fee line and its total is the price 25.25 plus the charge.


### Requirement 13: Utilization report
`report("utilization", (from_, to))` returns a dict `item_id → Decimal` for every item: the fraction of `[from_, to)` during which the item was with a member (from pick-up to return, or to `now` if not yet returned), rounded to 4 decimal places half-even.

**Examples.**
- Utilization of Fri 2031-03-21 09:00 UTC to Sat 2031-03-22 09:00 UTC is the rented fraction: I1 is picked up at Fri 2031-03-21 09:00 UTC and returned at Fri 2031-03-21 21:00 UTC, so its fraction is 0.5000; I2 was never rented, so its fraction is 0.0000.
- An item not yet returned counts from pick-up to now: I1 is picked up at Fri 2031-03-21 09:00 UTC and still out at Fri 2031-03-21 17:00 UTC, so its utilization of Fri 2031-03-21 09:00 UTC to Sat 2031-03-22 09:00 UTC is 0.3333.


### Requirement 14: Top members report
`report("top_members", (from_, to))` returns a list of `(member_id, amount)` tuples for the 3 members with the highest payments in `[from_, to)` (booking prices charged in the interval, minus refunds made in it, plus debt payments made in it), sorted by amount descending and then by `member_id` ascending. Members with zero payments are not listed.

**Examples.**
- The top_members report of Thu 2031-03-20 09:00 UTC to Fri 2031-03-21 09:00 UTC ranks at most 3 members by payments descending and then member id ascending: M2 75.75; M1 50.50; M4 50.50.
- Members with zero payments are not listed: M0 never pays, so the report contains only M1 with 25.25.


### Requirement 15: Branches
The shop has branches: `central`, `station`, `university`. `add_item` and `add_member` take an extra keyword argument `branch_id` (default `"central"`; unknown branch → `NOT_FOUND`). A member can only book items of their own branch (`WRONG_BRANCH`). `item_status` is unchanged; `item_branch(item_id)` returns the item's current branch.

**Examples.**
- Items and members have branches. Item I1 and member M1 are in branch station, so M1 can book; members from university or from the default branch central get WRONG_BRANCH.
- The default branch is central; an unknown branch id raises NOT_FOUND.


### Requirement 16: Returns to another branch
`return_item` takes an extra keyword argument `branch_id` (default: the item's branch). Unknown branch → `NOT_FOUND`. If the item is returned to another branch, a `branch_fee` charge of 10.00 is added and the item now belongs to that branch. Existing bookings of the item stay valid.

**Examples.**
- Returning category tent to another branch adds the branch_fee 10.00 and moves the item to university.
- Returning to the item's own branch central adds no branch_fee and keeps the item there.
