from datetime import datetime, timezone
from decimal import Decimal

import rental
from rental import pricing


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_tier_line_is_last_and_from_unrounded_amount():
    lines = pricing.price_lines("camera", T(2036, 1, 25, 9), T(2036, 1, 27, 9), "GOLD")
    assert lines == [
        ("rental", Decimal("123.37")),
        ("weekend_surcharge", Decimal("15.42")),
        ("tier_discount", Decimal("-11.10")),
    ]


def test_bronze_has_no_tier_line():
    lines = pricing.price_lines("camera", T(2036, 1, 25, 9), T(2036, 1, 27, 9), "BRONZE")
    assert "tier_discount" not in [k for k, _ in lines]


def test_quote_applies_member_tier():
    svc = rental.RentalService(Clock(T(2036, 1, 25, 8)))
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("S", "Silver", "SILVER")
    svc.add_member("G", "Gold", "GOLD")
    assert svc.quote("S", "I1", T(2036, 1, 25, 9), T(2036, 1, 27, 9)) == Decimal("131.85")
    assert svc.quote("G", "I1", T(2036, 1, 25, 9), T(2036, 1, 27, 9)) == Decimal("127.69")
