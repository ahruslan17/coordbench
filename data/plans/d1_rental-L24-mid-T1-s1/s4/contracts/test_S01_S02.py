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


def test_day_rate_is_seasonal_and_unrounded():
    assert pricing.day_rate("camera", T(2036, 1, 19, 9)) == Decimal("61.685")
    assert pricing.day_rate("camera", T(2035, 12, 31, 9)) == Decimal("47.45")


def test_weekend_line_follows_rental_line():
    lines = pricing.price_lines("camera", T(2036, 1, 19, 9), T(2036, 1, 20, 9), "BRONZE")
    assert lines == [("rental", Decimal("61.68")), ("weekend_surcharge", Decimal("15.42"))]
    assert pricing.price_total(lines) == Decimal("77.10")


def test_quote_uses_pipeline():
    svc = rental.RentalService(Clock(T(2036, 1, 19, 8)))
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One")
    p = svc.quote("M1", "I1", T(2036, 1, 19, 9), T(2036, 1, 21, 9))
    assert p == Decimal("154.21")
    assert p.as_tuple().exponent == -2
