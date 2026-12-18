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
| `camera` | 48.25 | 445.00 |
| `lens` | 54.00 | 195.00 |
| `drone` | 28.15 | 95.00 |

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
4. member suspended → `MEMBER_SUSPENDED`;
5. the item is not available for the period → `ITEM_UNAVAILABLE`.

The item is **available** for `[start, end)` if the period does not overlap the *occupied interval* of any other active booking of the item. The occupied interval of a booking is:
- `[start, end)` for a `BOOKED` booking, and for a `PICKED_UP` booking while `now < end`;
- `[start, +∞)` for a `PICKED_UP` booking that is overdue (`now >= end`): an overdue item blocks all bookings until it is returned.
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

`return_item(booking_id, damaged=False)`: the member returns the item at `now`. Allowed only for a `PICKED_UP` booking; otherwise `INVALID_STATE` (unknown id → `NOT_FOUND`). Returns a **Settlement** with attributes:
- `booking_id`;
- `charges`: dict from charge kind to amount, containing only non-zero charges (kinds: `late_fee`, `damage_fee`);
- `deposit_refund`: amount of deposit returned to the member (`0.00` if none);
- `debt_added`: amount added to the member's debt by this return (`0.00` if none).

**Return processing order.** A successful `return_item` performs these steps in order:
1. booking becomes `RETURNED`;
2. charges are computed;
3. deposit is settled;
4. debt is updated;
5. suspension check;
6. maintenance check;

**Debt.** Every member has a debt (initially `0.00`). `pay_debt(member_id, amount)` reduces the debt by `amount` and returns the remaining debt. `amount` must be positive and not greater than the debt, otherwise `INVALID_ARGUMENT`; unknown member → `NOT_FOUND`.

`member_status(member_id)` returns an object with attributes `member_id`, `tier`, `active_bookings` (number of active bookings), `debt`, `suspended_until`. Unknown member → `NOT_FOUND`.

`item_status(item_id)` returns one of `AVAILABLE`, `RENTED` (a booking of the item is `PICKED_UP`), or `REPAIR`, `MAINTENANCE`, `IN_TRANSIT` as defined below. If several apply, the first of `REPAIR`, `MAINTENANCE`, `IN_TRANSIT`, `RENTED` is returned. Unknown item → `NOT_FOUND`.

## Pricing

The rental is charged per **rental day**. The number of rental days is `ceil((end - start) / 24h)`. Rental day `i` (0-based) covers `[start + i·24h, start + (i+1)·24h)`; a day is identified by its starting instant.

The price is the sum of the following **price lines**. Each line is computed from unrounded values and then rounded once to 2 decimals (ROUND_HALF_EVEN); the price is the sum of the rounded lines.
1. `rental`: sum over rental days of the day rate (the category rate).
2. `duration_discount` (negative): see "Duration discount".
3. `tier_discount` (negative): see "Tier discount".

Lines with amount 0 are omitted. The price is never negative.


**Examples.**
- For a BRONZE member and category camera, quoting from Thu 2031-02-06 09:00 UTC to Sat 2031-02-08 09:00 UTC (2 rental days, no promo code) gives the price 96.50.
- A BRONZE member books category camera from Fri 2031-02-14 09:00 UTC to Sun 2031-02-16 09:00 UTC and cancels it at Thu 2031-02-13 21:00 UTC (notice 12 h); the refund is 96.50.
- A BRONZE member picks up category camera at Sun 2031-02-09 09:00 UTC and returns it exactly at the end Mon 2031-02-10 09:00 UTC without damage; there are no charges, the deposit refund is 445.00 and the added debt is 0.00.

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
| `return_item` | `RETURNED` {booking_id, charges, deposit_refund, debt_added}; then `SUSPENDED` {member_id, until} if the return triggers a suspension; then `MAINTENANCE_STARTED` {item_id, until} and `CANCELLED` for each affected booking, if maintenance starts |
| `pay_debt` | `DEBT_PAID` {member_id, amount} |
| `complete_repair` | `REPAIR_COMPLETED` {item_id} |
| `transfer_item` | `TRANSFER_STARTED` {item_id, to_branch, until} |

## Global rules

These rules apply to every part of the system, including all requirements below.

1. **Audit log.** Every successful call that changes state records exactly the events listed for it in the events table, in the listed order, and nothing else. A call that raises `DomainError` records no events. Read-only calls (`quote`, `booking`, `member_status`, `item_status`, `events`, `credit_notes`, `item_branch`, `report`) never record events. `seq` starts at 1 and increases by exactly 1 per event, with no gaps.
2. **Atomicity.** An operation that raises `DomainError` leaves the service in exactly the state it was in before the call: no booking, debt, promo usage, waitlist entry, counter, item status or event is changed or recorded. This includes multi-step operations (a bundle booking, a return that triggers waitlist processing).
3. **Time.** The service obtains the current time only from the injected clock, and calls it as if time may change between calls (never cache `now`). All periods and windows are half-open `[from, to)`: a booking ending at 10:00 does not overlap one starting at 10:00; a return exactly at `end` is not late; a validity window ending at `t` is no longer valid at `t`; a notice period of exactly the threshold qualifies for that threshold. Naive datetimes are rejected with `INVALID_ARGUMENT`.

## Requirements

### Requirement 1: Duration discount
Rentals of 3 or more rental days get 7.5% off, 8 or more days get 12% off, 14 or more days get 25% off (only the highest applicable step). The discount is a percentage of the gross amount (the unrounded sum of the preceding price lines) and forms the `duration_discount` line.

**Examples.**
- A BRONZE rental of category camera for 2 rental days (Mon 2031-02-24 09:00 UTC to Wed 2031-02-26 09:00 UTC) gets the duration discount of 0% (steps: 3 days 7.5%, 8 days 12%, 14 days 25%); the price is 96.50.
- A BRONZE rental of category camera for 3 rental days (Mon 2031-02-24 09:00 UTC to Thu 2031-02-27 09:00 UTC) gets the duration discount of 7.5% (steps: 3 days 7.5%, 8 days 12%, 14 days 25%); the price is 133.89.
- A BRONZE rental of category camera for 8 rental days (Mon 2031-02-24 09:00 UTC to Tue 2031-03-04 09:00 UTC) gets the duration discount of 12% (steps: 3 days 7.5%, 8 days 12%, 14 days 25%); the price is 339.68.


### Requirement 2: Tier discount
Members get a discount by tier: BRONZE 0%, SILVER 3%, GOLD 8%. The discount applies to the gross amount after the duration or promo discount (unrounded values) and forms the `tier_discount` line.
The tier used is the member's tier at the moment the booking is created (or the quote is made).

**Examples.**
- A SILVER member rents category camera from Sun 2031-02-16 09:00 UTC to Tue 2031-02-18 09:00 UTC. The SILVER tier discount is 3% of the amount after any duration or promo discount; the price is 93.60.
- A GOLD member rents category camera from Sun 2031-02-16 09:00 UTC to Tue 2031-02-18 09:00 UTC. The GOLD tier discount is 8% of the amount after any duration or promo discount; the price is 88.78.


### Requirement 3: Deposits
When an item is picked up, a deposit is held from the member: `camera` 445.00, `lens` 195.00, `drone` 95.00. When the item is returned, the deposit is returned to the member (`deposit_refund`).
Charges of the return are first covered by the deposit (see "Settlement with deposit").
A cancelled booking never had a deposit.

**Examples.**
- Category camera has the deposit 445.00. A BRONZE member picks it up at Fri 2031-03-07 09:00 UTC and returns it undamaged at Sat 2031-03-08 09:00 UTC; the deposit refund is 445.00 and the added debt is 0.00.
- Category lens has the deposit 195.00. A BRONZE member picks it up at Sat 2031-03-08 09:00 UTC and returns it undamaged at Sun 2031-03-09 09:00 UTC; the deposit refund is 195.00 and the added debt is 0.00.


### Requirement 4: Late fees
A return is late if it happens after the booking `end` plus the grace period (see "Grace period"). The number of late days is `ceil(lateness / 24h)`. Each late day is charged according to its position (marginal brackets, like tax brackets): days 1–3 cost 5.00 per day, days 4–7 cost 7.00 per day, every day after day 7 costs 11.50. The total is the `late_fee` charge.

**Examples.**
- A BRONZE member returns category camera at Wed 2031-03-19 09:01 UTC, 3 late days after the booking end Mon 2031-03-17 09:00 UTC plus the grace period of 0 h. The marginal late fee is the late_fee charge 15.00.
- A BRONZE member returns category camera at Thu 2031-03-20 09:01 UTC, 4 late days after the booking end Mon 2031-03-17 09:00 UTC plus the grace period of 0 h. The marginal late fee is the late_fee charge 22.00.
- A BRONZE member returns category camera at Mon 2031-03-24 09:01 UTC, 8 late days after the booking end Mon 2031-03-17 09:00 UTC plus the grace period of 0 h. The marginal late fee is the late_fee charge 54.50.


### Requirement 5: Grace period
Late fees start only after a grace period that depends on the member's tier at return time: BRONZE 0 h, SILVER 2 h, GOLD 12 h. Lateness is measured from `end + grace`: a return at `end + grace` or earlier is not late; a return at `end + grace + 1 minute` has 1 late day.
A return within the grace period does not count as a late return for suspensions.

**Examples.**
- A SILVER member has a grace period of 2 h. Returning category camera at Thu 2031-03-27 11:00 UTC is exactly at the grace boundary (the booking ends Thu 2031-03-27 09:00 UTC), so the return is not late and no late_fee charge is made.
- A SILVER member has a grace period of 2 h. Returning category camera at Thu 2031-03-27 11:01 UTC, one minute after the grace boundary Thu 2031-03-27 11:00 UTC, is one late day late and the late_fee charge is 5.00.


### Requirement 6: Damage
`return_item(booking_id, damaged=True)` marks the item as damaged. The member is charged 25% of the item value (`damage_fee` charge). The item status becomes `REPAIR`: while in repair the item cannot be booked for any period (`ITEM_UNAVAILABLE`) and bookings of it cannot be picked up (`ITEM_UNAVAILABLE`). Existing bookings of the item stay valid. `complete_repair(item_id)` returns the item to service (item not in repair → `INVALID_STATE`; unknown item → `NOT_FOUND`).

**Examples.**
- Category camera has the value 1000.00 and damage costs 25% of it. A BRONZE member returns it at Sun 2031-04-06 09:00 UTC with damaged=True; the damage_fee charge is 250.00 and the item status becomes REPAIR.
- An item of category camera that was returned damaged is in REPAIR. complete_repair puts it back into service: after the repair completes at Sun 2031-04-06 09:00 UTC the status is AVAILABLE.


### Requirement 7: Fee cap
The total of fines of one booking (`late_fee`, `damage_fee`) never exceeds the item value. If it would, the late fee is reduced first (down to 0), then the damage fee, until the total equals the item value.

**Examples.**
- An item of category camera has the value 1000.00. A BRONZE return at Tue 2031-07-15 09:01 UTC is 91 late days late; the uncapped late fee would exceed the item value, so it is reduced to the value and the late_fee charge is 1000.00 (total fines 1000.00).
- The same item (value 1000.00) is returned damaged at Mon 2031-06-23 09:01 UTC after 69 late days. The late fee is reduced first and then the damage fee until the total equals the item value: late_fee 750.00, damage_fee 250.00, total 1000.00.


### Requirement 8: Tier recalculation
A member's **payments** in a window are: booking prices charged in the window, minus refunds made in the window, plus debt payments (`pay_debt`) made in the window. A member's tier at time `now` is the higher of the base tier and the tier earned by payments in the window `(now - 60 days, now]` (a payment made at `now` counts immediately; a payment made exactly 60 days ago no longer counts): SILVER from 400.00, GOLD from 850.00. The tier is recomputed whenever it is used, so it can go up and down over time. `member_status().tier` shows the current tier.

**Examples.**
- Tiers come from payments in the window: at now Tue 2031-02-04 09:00 UTC a BRONZE member books category camera for 24 rental days (Wed 2031-02-05 09:00 UTC to Sat 2031-03-01 09:00 UTC); the price 868.50 is at least the GOLD threshold 850.00 (SILVER starts at 400.00), so the member's tier becomes GOLD.
- The payment is made at Tue 2031-02-04 09:00 UTC and the window is the half-open (60 days before now, now]. At now Sat 2031-04-05 08:59 UTC the payment is still inside the window, so the tier is still GOLD; at Sat 2031-04-05 09:00 UTC it is exactly 60 days old and outside the window, so the tier falls back to BRONZE.
- The base tier is a floor: a SILVER member with no payments in the window stays SILVER at Tue 2031-02-04 09:00 UTC, below the GOLD threshold 850.00.


### Requirement 9: Suspensions
If a member has 3 late returns within any window of 180 days, the member is suspended for 30 days starting at the return that completed the series. A suspended member cannot book (`MEMBER_SUSPENDED`); existing bookings are not affected. Returns that happened before the end of a previous suspension do not count again for a new one. `member_status()` has the attribute `suspended_until` (datetime or `None` if not suspended now). Event `SUSPENDED`.

**Examples.**
- 3 late returns (each one day after end plus the GOLD grace period) within any 180-day window give a 30-day suspension starting at the return that completed the series (Wed 2031-02-12 21:01 UTC); until Fri 2031-03-14 21:01 UTC booking raises MEMBER_SUSPENDED.
- The suspension period is half-open: after the 3 late returns that suspend the member until Fri 2031-03-14 21:01 UTC, at exactly Fri 2031-03-14 21:01 UTC the member is no longer suspended and can book again.


### Requirement 10: Scheduled maintenance
After every 3 returns of an item (counted since it was added or since its last maintenance), the item goes into maintenance for 12 h starting at the return. During maintenance the item is not available and cannot be picked up (`ITEM_UNAVAILABLE`); `item_status()` is `MAINTENANCE`. Active `BOOKED` bookings of the item whose period overlaps the maintenance are cancelled with a full refund (event `CANCELLED` with `data["reason"] = "maintenance"`).

**Examples.**
- After every 3 returns an item goes into maintenance for 12 h. The 3-th cycle ends at Wed 2031-02-12 08:00 UTC; until Wed 2031-02-12 20:00 UTC the item is in MAINTENANCE and booking is unavailable, while at exactly Wed 2031-02-12 20:00 UTC it is AVAILABLE again.
- Maintenance starts only after 3 returns: 2 returns of item I2 leave it AVAILABLE.


### Requirement 11: Settlement with deposit
On return, the charges are covered by the deposit first: `deposit_refund = max(0, deposit - charges)`. If the charges exceed the deposit, the shortfall is added to the member's debt (`debt_added`).

**Examples.**
- Category camera has the deposit 445.00. A BRONZE return at Tue 2031-05-06 09:01 UTC is 1 late day late, so the charges are 5.00; the deposit refund is 440.00 and the debt added is 0.00.
- Category camera has the deposit 445.00. A BRONZE return at Mon 2031-06-16 09:01 UTC is 42 late days late, so the charges are 445.50; the deposit refund is 0.00 and the debt added is 0.50.
- Category camera has the deposit 445.00. A BRONZE return at Tue 2031-05-06 09:00 UTC produces charges of exactly 445.00, equal to the deposit; the deposit refund is 0.00 and the debt added is 0.00.


### Requirement 12: Credit notes
When a refund is made (cancellation, or cancellation due to maintenance), a credit note is issued. `credit_notes(booking_id)` returns the list of credit notes of the booking, each with attributes `booking_id`, `amount` (negative) and `reason` (`"cancellation"`, `"maintenance"`). A refund of 0 issues no credit note.

**Examples.**
- A BRONZE booking of category camera from Fri 2031-02-14 09:00 UTC to Sun 2031-02-16 09:00 UTC (price 96.50) is cancelled at Fri 2031-02-14 09:00 UTC with the refund 96.50; one credit note is issued for the negative amount -96.50.
- A booked but not refunded booking has no credit notes yet: credit_notes returns an empty list.


### Requirement 13: Revenue report
`report("revenue", (year, month))` returns a dict `category → amount` with the revenue of the month (UTC) for every category that has items: booking prices at the time they are charged, plus charges at return time, minus refunds at refund time. Deposits are not revenue.

**Examples.**
- Revenue of 2031-02 groups booking prices by category: a camera booking priced 96.50 and a lens booking priced 54.00 appear under their categories.
- A booking priced 48.25 is revenue in 2031-02; its refund 48.25 at Thu 2031-03-13 09:00 UTC is negative revenue in 2031-03.


### Requirement 14: Top members report
`report("top_members", (from_, to))` returns a list of `(member_id, amount)` tuples for the 5 members with the highest payments in `[from_, to)` (booking prices charged in the interval, minus refunds made in it, plus debt payments made in it), sorted by amount descending and then by `member_id` ascending. Members with zero payments are not listed.

**Examples.**
- The top_members report of Tue 2031-02-04 09:00 UTC to Wed 2031-02-05 09:00 UTC ranks at most 5 members by payments descending and then member id ascending: M2 123.18; M5 123.18; M1 88.78; M4 88.78; M0 44.39.
- Members with zero payments are not listed: M0 never pays, so the report contains only M1 with 44.39.


### Requirement 15: Branches
The shop has branches: `harbor`, `airport`, `university`. `add_item` and `add_member` take an extra keyword argument `branch_id` (default `"harbor"`; unknown branch → `NOT_FOUND`). A member can only book items of their own branch (`WRONG_BRANCH`). `item_status` is unchanged; `item_branch(item_id)` returns the item's current branch.

**Examples.**
- Items and members have branches. Item I1 and member M1 are in branch airport, so M1 can book; members from university or from the default branch harbor get WRONG_BRANCH.
- The default branch is harbor; an unknown branch id raises NOT_FOUND.


### Requirement 16: Transfers
`transfer_item(item_id, to_branch)` moves an item to another branch. The transfer takes 24 h from `now`; during that time the item is not available (`ITEM_UNAVAILABLE`) and `item_status()` is `IN_TRANSIT`. Only allowed if the item has no active bookings (`INVALID_STATE`); same branch → `INVALID_ARGUMENT`; unknown branch → `NOT_FOUND`. The item belongs to the new branch immediately. Event `TRANSFER_STARTED`.

**Examples.**
- A transfer to airport starts at Tue 2031-02-04 09:00 UTC and takes 24 h, so until Wed 2031-02-05 09:00 UTC the item is IN_TRANSIT and unavailable; at exactly Wed 2031-02-05 09:00 UTC it can be booked in the new branch.
- A transfer to the same branch harbor raises INVALID_ARGUMENT, an unknown branch raises NOT_FOUND, and an item with an active booking cannot be transferred (INVALID_STATE).
