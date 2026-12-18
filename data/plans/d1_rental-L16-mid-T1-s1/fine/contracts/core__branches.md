# Boundary core__branches (s01-core-seasonal -> s10-branches)

Provider: s01-core-seasonal (registry add_item/add_member, `_validate_booking` with hook `_check_branch`).
Consumer: s10-branches.

## Interface

```python
BRANCHES = ('central', 'station', 'university')

def add_item(self, item_id, category, value, branch_id='central') -> None
def add_member(self, member_id, name, tier='BRONZE', branch_id='central') -> None
    # order: DUPLICATE_ID -> INVALID_ARGUMENT -> NOT_FOUND (unknown branch); events ITEM_ADDED / MEMBER_ADDED unchanged
def item_branch(self, item_id) -> str            # current branch; NOT_FOUND; read-only
def _same_branch(self, member_id, item_id) -> bool   # member.branch_id == item's current branch_id
def _check_branch(self, member, item) -> None    # step 3 -> DomainError('WRONG_BRANCH')
```

Check order in book/quote: NOT_FOUND -> INVALID_PERIOD -> WRONG_BRANCH -> DEBT_LIMIT -> LIMIT_EXCEEDED -> ITEM_UNAVAILABLE.
Not applied to reschedule, pick_up, cancel, return_item.

## Cross-cutting rules at this boundary
- G1_audit_log: failed add_item/add_member/book record no event; item_branch records none.
- G3_atomicity: an add with unknown branch registers nothing (the id stays free).
