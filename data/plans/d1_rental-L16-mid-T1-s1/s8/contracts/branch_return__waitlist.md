# Boundary branch_return__waitlist (s11-branch-return -> s12-waitlist)

Provider: s11-branch-return (return step 6 `_move_item_branch`, branch_fee) and s10 `_same_branch`.
Consumer: s12-waitlist (return step 7 `_process_waitlist`).

## Interface

```python
def return_item(self, booking_id, branch_id=None) -> Settlement
    # steps: 1 RETURNED status, 2 charges, 3 deposit, 4 debt + RETURNED event,
    #        5 maintenance check, 6 _move_item_branch(item, target), 7 _process_waitlist(item_id, now)
def _same_branch(self, member_id, item_id) -> bool   # compares with the item's branch AFTER step 6
def _process_waitlist(self, item_id, now) -> None
```

Because step 6 runs before step 7, waitlist entries are served for members of the branch the item
was just returned to; members of the old branch are skipped and stay queued.

## Cross-cutting rules at this boundary
- G1_audit_log: RETURNED, then (maintenance events), then BOOKED(auto) + NOTIFICATION per served entry.
- G2_money: the auto-booking price is normal 2-dp pricing; branch_fee 10.00 goes to the returning member's debt only.
- G3_atomicity: the whole return (including waitlist bookings) is one transaction.
