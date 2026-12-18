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
| `tent` | 49.40 | 210.00 |
| `kayak` | 39.75 | 80.00 |
| `sleeping_bag` | 20.85 | 430.00 |

## Core entities

**Items.** `add_item(item_id, category, value)` registers an item. `value` is the replacement value of the item (positive money).
- duplicate `item_id` → `DUPLICATE_ID`;
- unknown category or `value <= 0` → `INVALID_ARGUMENT`.

**Members.** `add_member(member_id, name, tier="BRONZE")` registers a member. `tier` is one of `BRONZE`, `SILVER`, `GOLD`.
- duplicate `member_id` → `DUPLICATE_ID`; unknown tier → `INVALID_ARGUMENT`.

**Bookings.** A booking reserves one item for one member for a period `[start, end)`. Booking ids are strings assigned by the service: `"B1"`, `"B2"`, … in creation order.

Booking statuses: `BOOKED` → `PICKED_UP` → `RETURNED`, and `BOOKED` → `CANCELLED`.

An **active booking** is a booking in status `BOOKED` or `PICKED_UP`.

## Booking rules

`book(member_id, item_id, start, end, promo_code=None)` creates a booking and returns its id. Checks, in this order (the first failing check determines the error):
1. unknown member or item → `NOT_FOUND`;
2. `end <= start` or `start < now` → `INVALID_PERIOD`;
3. promo code checks (see "Promo codes") → `PROMO_INVALID`;
4. branch check (see "Branches") → `WRONG_BRANCH`;
5. member debt above the limit → `DEBT_LIMIT`;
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
- The refund is the full price.

`pick_up(booking_id)`: the member takes the item. Allowed only for a `BOOKED` booking when `start <= now < end`; otherwise `INVALID_STATE` (unknown id → `NOT_FOUND`).
- If the item is currently blocked (repair, maintenance or transfer) → `ITEM_UNAVAILABLE`.
- The deposit is held at this moment (see "Deposits").

`return_item(booking_id)`: the member returns the item at `now`. Allowed only for a `PICKED_UP` booking; otherwise `INVALID_STATE` (unknown id → `NOT_FOUND`). Returns a **Settlement** with attributes:
- `booking_id`;
- `charges`: dict from charge kind to amount, containing only non-zero charges (kinds: `late_fee`);
- `deposit_refund`: amount of deposit returned to the member (`0.00` if none);
- `debt_added`: amount added to the member's debt by this return (`0.00` if none).
All charges of a return are added to the member's debt.

**Return processing order.** A successful `return_item` performs these steps in order:
1. booking becomes `RETURNED`;
2. charges are computed;
3. deposit is settled;
4. debt is updated;
5. maintenance check;

**Debt.** Every member has a debt (initially `0.00`). `pay_debt(member_id, amount)` reduces the debt by `amount` and returns the remaining debt. `amount` must be positive and not greater than the debt, otherwise `INVALID_ARGUMENT`; unknown member → `NOT_FOUND`.

`member_status(member_id)` returns an object with attributes `member_id`, `tier`, `active_bookings` (number of active bookings), `debt`. Unknown member → `NOT_FOUND`.

`item_status(item_id)` returns one of `AVAILABLE`, `RENTED` (a booking of the item is `PICKED_UP`), or `MAINTENANCE`, `IN_TRANSIT` as defined below. If several apply, the first of `MAINTENANCE`, `IN_TRANSIT`, `RENTED` is returned. Unknown item → `NOT_FOUND`.

## Pricing

The rental is charged per **rental day**. The number of rental days is `ceil((end - start) / 24h)`. Rental day `i` (0-based) covers `[start + i·24h, start + (i+1)·24h)`; a day is identified by its starting instant.

The price is the sum of the following **price lines**. Each line is computed from unrounded values and then rounded once to 2 decimals (ROUND_HALF_EVEN); the price is the sum of the rounded lines.
1. `rental`: sum over rental days of the day rate (the category rate).
2. `weekend_surcharge`: see "Weekend surcharge".
3. `promo_discount` (negative): see "Promo codes".
4. `tier_discount` (negative): see "Tier discount".

Lines with amount 0 are omitted. The price is never negative.


**Examples.**
- For a BRONZE member and category tent, quoting from Wed 2034-09-20 09:00 UTC to Fri 2034-09-22 09:00 UTC (2 rental days, no promo code) gives the price 98.80.
- A BRONZE member books category tent from Thu 2034-09-28 09:00 UTC to Sat 2034-09-30 09:00 UTC and cancels it at Wed 2034-09-27 09:00 UTC (notice 24 h); the refund is 98.80.
- A BRONZE member picks up category tent at Sat 2034-09-23 09:00 UTC and returns it exactly at the end Sun 2034-09-24 09:00 UTC without damage; there are no charges, the deposit refund is 210.00 and the added debt is 0.00.

## Events

`events(since_seq=0)` returns the list of events with `seq > since_seq` in increasing `seq` order. An event has attributes `seq` (int), `type` (str), `at` (datetime, the clock time when it was recorded) and `data` (dict).

Events recorded by each successful call (in this order):

| Call | Events (data keys) |
|---|---|
| `add_item` | `ITEM_ADDED` {item_id} |
| `add_member` | `MEMBER_ADDED` {member_id} |
| `book` | `BOOKED` {booking_id, member_id, item_id, price, auto: False} |
| `cancel` | `CANCELLED` {booking_id, refund, reason: "member"} |
| `pick_up` | `PICKED_UP` {booking_id} |
| `return_item` | `RETURNED` {booking_id, charges, deposit_refund, debt_added}; then `MAINTENANCE_STARTED` {item_id, until} and `CANCELLED` for each affected booking, if maintenance starts |
| `pay_debt` | `DEBT_PAID` {member_id, amount} |
| `tick` | `NOTIFICATION` {member_id, kind: "reminder", booking_id} per reminded booking |
| `set_notifications` | `NOTIFICATIONS_SET` {member_id, kinds: sorted list} |
| `transfer_item` | `TRANSFER_STARTED` {item_id, to_branch, until} |

## Global rules

These rules apply to every part of the system, including all requirements below.

1. **Audit log.** Every successful call that changes state records exactly the events listed for it in the events table, in the listed order, and nothing else. A call that raises `DomainError` records no events. Read-only calls (`quote`, `booking`, `member_status`, `item_status`, `events`, `invoice`, `credit_notes`, `item_branch`, `report`) never record events. `seq` starts at 1 and increases by exactly 1 per event, with no gaps.
2. **Money.** Every monetary value returned anywhere (prices, refunds, charges, settlements, debts, invoice lines, report figures) is a `Decimal` with exactly two decimal places (exponent −2), never a `float` or `int`. Every amount is computed from unrounded inputs and rounded exactly once, half-even, at the level of its own line; totals are sums of already rounded lines. Never round an intermediate value (a day rate, a percentage, a per-day fee) before the line total.
3. **Atomicity.** An operation that raises `DomainError` leaves the service in exactly the state it was in before the call: no booking, debt, promo usage, waitlist entry, counter, item status or event is changed or recorded. This includes multi-step operations (a bundle booking, a return that triggers waitlist processing).

## Requirements

### Requirement 1: Weekend surcharge
A rental day whose starting instant falls on a Saturday or Sunday (UTC) costs an extra 25% of its day rate. The sum of these extras is the `weekend_surcharge` price line.
Discounts are computed from the sum of the `rental` and `weekend_surcharge` lines (unrounded), i.e. the surcharge is applied before any discount.

**Examples.**
- A BRONZE booking of category tent from Sat 2034-09-23 09:00 UTC to Sun 2034-09-24 09:00 UTC covers 1 rental day, including Saturday; each weekend day costs an extra 25% of its day rate, so the weekend surcharge is 12.35 and the price is 61.75.
- A BRONZE booking of category tent from Sat 2034-09-23 09:00 UTC to Mon 2034-09-25 09:00 UTC covers 2 rental days, including Saturday and Sunday; each weekend day costs an extra 25% of its day rate, so the weekend surcharge is 24.70 and the price is 123.50.


### Requirement 2: Tier discount
Members get a discount by tier: BRONZE 0%, SILVER 3%, GOLD 8%. The discount applies to the gross amount after the duration or promo discount (unrounded values) and forms the `tier_discount` line.

**Examples.**
- A SILVER member rents category tent from Sat 2034-09-30 09:00 UTC to Mon 2034-10-02 09:00 UTC. The SILVER tier discount is 3% of the amount after any duration or promo discount; the price is 119.80.
- A GOLD member rents category tent from Sat 2034-09-30 09:00 UTC to Mon 2034-10-02 09:00 UTC. The GOLD tier discount is 8% of the amount after any duration or promo discount; the price is 113.62.


### Requirement 3: Promo codes
The following promo codes exist:

| Code | Kind | Value | Valid from | Valid to | Max uses |
|---|---|---|---|---|---|
| `PXSCC76` | percent | 25% | 2034-08-19T09:00:00+00:00 | 2034-11-17T09:00:00+00:00 | 100 |
| `GDMEK20` | fixed | 35.50 | 2034-08-19T09:00:00+00:00 | 2034-11-17T09:00:00+00:00 | 2 |
| `DRSBS54` | percent | 40% | 2034-06-20T09:00:00+00:00 | 2034-09-17T09:00:00+00:00 | 100 |
| `URYHT16` | fixed | 27.00 | 2034-09-28T09:00:00+00:00 | 2034-10-28T09:00:00+00:00 | 100 |

A code is valid at time `now` if `valid_from <= now < valid_to` and it has been used fewer than `max_uses` times. `book`/`quote` with an unknown or invalid code → `PROMO_INVALID`. A percentage code gives that percentage of the gross amount; a fixed code gives the fixed amount, but never more than the gross amount. The discount forms the `promo_discount` line.
A use is counted when a booking with the code is created; `quote` does not count a use; cancelling the booking does not give the use back.

**Examples.**
- With promo code PXSCC76 (25% off, valid 2034-08-19T09:00:00+00:00 to 2034-11-17T09:00:00+00:00) a BRONZE booking of category tent from Tue 2034-09-19 09:00 UTC to Thu 2034-09-21 09:00 UTC costs 74.10.
- With promo code GDMEK20 (a fixed 35.50 off, valid 2034-08-19T09:00:00+00:00 to 2034-11-17T09:00:00+00:00) a BRONZE booking of category tent from Tue 2034-09-19 09:00 UTC to Thu 2034-09-21 09:00 UTC costs 63.30.
- Promo code DRSBS54 is valid until 2034-09-17T09:00:00+00:00; at exactly Sun 2034-09-17 09:00 UTC it is no longer valid (the window is half-open), so booking category tent from Sun 2034-09-17 10:00 UTC raises PROMO_INVALID.


### Requirement 4: Deposits
When an item is picked up, a deposit is held from the member: `tent` 210.00, `kayak` 80.00, `sleeping_bag` 430.00. When the item is returned, the deposit is returned to the member (`deposit_refund`).
A cancelled booking never had a deposit.

**Examples.**
- Category tent has the deposit 210.00. A BRONZE member picks it up at Thu 2034-10-19 09:00 UTC and returns it undamaged at Fri 2034-10-20 09:00 UTC; the deposit refund is 210.00 and the added debt is 0.00.
- Category kayak has the deposit 80.00. A BRONZE member picks it up at Fri 2034-10-20 09:00 UTC and returns it undamaged at Sat 2034-10-21 09:00 UTC; the deposit refund is 80.00 and the added debt is 0.00.


### Requirement 5: Late fees
A return is late if it happens after the booking `end`. The number of late days is `ceil(lateness / 24h)`. Each late day is charged according to its position (marginal brackets, like tax brackets): days 1–3 cost 4.50 per day, days 4–5 cost 14.00 per day, every day after day 5 costs 17.50. The total is the `late_fee` charge.

**Examples.**
- A BRONZE member returns category tent at Tue 2034-10-31 09:01 UTC, 3 late days after the booking end Sun 2034-10-29 09:00 UTC plus the grace period of 0 h. The marginal late fee is the late_fee charge 13.50.
- A BRONZE member returns category tent at Wed 2034-11-01 09:01 UTC, 4 late days after the booking end Sun 2034-10-29 09:00 UTC plus the grace period of 0 h. The marginal late fee is the late_fee charge 27.50.
- A BRONZE member returns category tent at Fri 2034-11-03 09:01 UTC, 6 late days after the booking end Sun 2034-10-29 09:00 UTC plus the grace period of 0 h. The marginal late fee is the late_fee charge 59.00.


### Requirement 6: Fee cap
The total of fines of one booking (`late_fee`) never exceeds the item value. If it would, the fee is reduced to the item value.

**Examples.**
- An item of category tent has the value 1000.00. A BRONZE return at Fri 2035-01-26 09:01 UTC is 60 late days late; the uncapped late fee would exceed the item value, so it is reduced to the value and the late_fee charge is 1000.00 (total fines 1000.00).
- The same item (value 1000.00) is returned at Thu 2035-01-25 09:01 UTC after 59 late days. The late fee is below the value, so it is charged unchanged: late_fee 986.50 and the total is below 1000.00.


### Requirement 7: Debt limit
A member whose debt is greater than 0.00 cannot book (`DEBT_LIMIT`).

**Examples.**
- The debt limit is 0.00. A return at Wed 2034-09-20 09:01 UTC is 1 late days late, so the late fee becomes the debt 4.50, which is above the limit; booking raises DEBT_LIMIT. Paying the debt down to exactly 0.00 allows the booking.
- The limit is strict: a debt of exactly 0.01 (one cent above the limit 0.00) still blocks a booking with DEBT_LIMIT; paying that last cent down to 0.00 allows it.


### Requirement 8: Maintenance buffer
After every booking the item needs 1 h of service: the occupied interval of every active booking is extended by 1 h after its end. A new booking must also end at least 1 h before the start of the next booking of the item.

**Examples.**
- After every booking the item needs a 1 h buffer. A GOLD member books category tent from Wed 2034-09-20 09:00 UTC to Thu 2034-09-21 09:00 UTC; a booking starting at Thu 2034-09-21 09:00 UTC or at Thu 2034-09-21 09:59 UTC is unavailable, while one starting exactly at Thu 2034-09-21 10:00 UTC is allowed.
- The buffer also applies before the next booking: with a 1 h buffer and an existing booking from Sat 2034-09-23 09:00 UTC to Sun 2034-09-24 09:00 UTC, a booking ending at Sat 2034-09-23 08:01 UTC is unavailable and one ending exactly at Sat 2034-09-23 08:00 UTC is allowed.


### Requirement 9: Scheduled maintenance
After every 3 returns of an item (counted since it was added or since its last maintenance), the item goes into maintenance for 12 h starting at the return. During maintenance the item is not available and cannot be picked up (`ITEM_UNAVAILABLE`); `item_status()` is `MAINTENANCE`. Active `BOOKED` bookings of the item whose period overlaps the maintenance are cancelled with a full refund (event `CANCELLED` with `data["reason"] = "maintenance"`).

**Examples.**
- After every 3 returns an item goes into maintenance for 12 h. The 3-th cycle ends at Tue 2034-09-26 08:00 UTC; until Tue 2034-09-26 20:00 UTC the item is in MAINTENANCE and booking is unavailable, while at exactly Tue 2034-09-26 20:00 UTC it is AVAILABLE again.
- Maintenance starts only after 3 returns: 2 returns of item I2 leave it AVAILABLE.


### Requirement 10: Invoices
`invoice(booking_id)` returns an object with attributes `lines` (list of objects with `kind` and `amount`, in price line order, followed by return charges in the order `late_fee`) and `total` (sum of lines). Price lines are those of "Pricing"; charges appear once the booking is returned. Unknown id → `NOT_FOUND`.
The deposit is not an invoice line.

**Examples.**
- The invoice of a SILVER booking of category tent from Tue 2034-09-19 09:00 UTC to Wed 2034-09-27 09:00 UTC lists the price lines in order (rental 395.20 + weekend_surcharge 24.70 + tier_discount -12.60) and its total is 407.30.
- An invoice for an unknown booking id raises NOT_FOUND.
- After a return at Sat 2034-09-23 09:00 UTC with the late_fee charge 9.00, the invoice ends with the late_fee line and its total is the price 45.45 plus the charge.


### Requirement 11: Credit notes
When a refund is made (cancellation, or cancellation due to maintenance), a credit note is issued. `credit_notes(booking_id)` returns the list of credit notes of the booking, each with attributes `booking_id`, `amount` (negative) and `reason` (`"cancellation"`, `"maintenance"`). A refund of 0 issues no credit note.
`invoice(booking_id).total` does not include credit notes.

**Examples.**
- A BRONZE booking of category tent from Thu 2034-09-28 09:00 UTC to Sat 2034-09-30 09:00 UTC (price 98.80) is cancelled at Thu 2034-09-28 09:00 UTC with the refund 98.80; one credit note is issued for the negative amount -98.80.
- A booked but not refunded booking has no credit notes yet: credit_notes returns an empty list.


### Requirement 12: Overdue report
`report("overdue", None)` returns the list of ids of `PICKED_UP` bookings with `end < now`, sorted by `end` and then by booking id (numeric part).

**Examples.**
- With the GOLD grace period of 0 h, a booking ending at Wed 2034-09-20 09:00 UTC is not overdue at exactly Wed 2034-09-20 09:00 UTC and becomes overdue one minute later.
- The overdue list is sorted by end and then by booking id: at Thu 2034-09-21 09:01 UTC the order is [bid4, bid5, bid3], and returning bid4 removes it.


### Requirement 13: Return reminders
`tick()` processes time-based notifications: for every `PICKED_UP` booking whose `end - 12 h <= now` and that has not been reminded yet, a `NOTIFICATION` event with `data["kind"] = "reminder"` and `data["booking_id"]` is recorded (in booking id order). A booking is reminded at most once.

**Examples.**
- A reminder is due when end - 12 h <= now: for a booking ending at Thu 2034-09-21 09:00 UTC the threshold is Wed 2034-09-20 21:00 UTC; tick before it sends nothing, and at exactly Wed 2034-09-20 21:00 UTC one reminder is sent, at most once.
- Only picked-up bookings are reminded: at Thu 2034-09-21 08:59 UTC the picked-up booking b2 is reminded, while the still BOOKED (not picked up) booking is not.


### Requirement 14: Notification settings
`set_notifications(member_id, kinds)` sets which notification kinds the member receives (a set of strings from `"reminder"`); by default all kinds are enabled. A notification of a disabled kind is not recorded as an event (the underlying action still happens). Unknown kind → `INVALID_ARGUMENT`; unknown member → `NOT_FOUND`. Event `NOTIFICATIONS_SET`.

**Examples.**
- set_notifications stores the kinds and records NOTIFICATIONS_SET with the sorted list: setting ['reminder'] gives ['reminder'].
- A disabled notification kind is not recorded: with all kinds disabled, tick sends no NOTIFICATION even though the reminder is due.
- An unknown notification kind raises INVALID_ARGUMENT and an unknown member raises NOT_FOUND.


### Requirement 15: Branches
The shop has branches: `harbor`, `old_town`, `airport`. `add_item` and `add_member` take an extra keyword argument `branch_id` (default `"harbor"`; unknown branch → `NOT_FOUND`). A member can only book items of their own branch (`WRONG_BRANCH`). `item_status` is unchanged; `item_branch(item_id)` returns the item's current branch.

**Examples.**
- Items and members have branches. Item I1 and member M1 are in branch old_town, so M1 can book; members from airport or from the default branch harbor get WRONG_BRANCH.
- The default branch is harbor; an unknown branch id raises NOT_FOUND.


### Requirement 16: Transfers
`transfer_item(item_id, to_branch)` moves an item to another branch. The transfer takes 24 h from `now`; during that time the item is not available (`ITEM_UNAVAILABLE`) and `item_status()` is `IN_TRANSIT`. Only allowed if the item has no active bookings (`INVALID_STATE`); same branch → `INVALID_ARGUMENT`; unknown branch → `NOT_FOUND`. The item belongs to the new branch immediately. Event `TRANSFER_STARTED`.

**Examples.**
- A transfer to old_town starts at Mon 2034-09-18 09:00 UTC and takes 24 h, so until Tue 2034-09-19 09:00 UTC the item is IN_TRANSIT and unavailable; at exactly Tue 2034-09-19 09:00 UTC it can be booked in the new branch.
- A transfer to the same branch harbor raises INVALID_ARGUMENT, an unknown branch raises NOT_FOUND, and an item with an active booking cannot be transferred (INVALID_STATE).
