# Boundary branches__branch_return (s10-branches -> s11-branch-return)

Provider: s10-branches (BRANCHES, Item.branch_id, `_same_branch`, `_check_branch`, `item_branch`).
Consumer: s11-branch-return (validates branch_id, moves the item).

## Interface

```python
def return_item(self, booking_id, branch_id=None) -> Settlement
    # branch_id None -> item's current branch ; not in BRANCHES -> NOT_FOUND
def _move_item_branch(self, item: Item, target_branch: str) -> None
    # return step 6: item.branch_id = target_branch
    # after step 5 (maintenance), before step 7 (waitlist processing)
def item_branch(self, item_id) -> str     # reflects the move immediately
```

After a move, `_same_branch` / WRONG_BRANCH use the new branch for all later bookings and
waitlist processing. Existing bookings of the item stay valid: they are not cancelled or
re-validated and can still be picked up by their (old-branch) members.

## Cross-cutting rules at this boundary
- G1_audit_log: moving the item emits no extra event.
- G3_atomicity: a failed return (unknown branch) does not move the item.
