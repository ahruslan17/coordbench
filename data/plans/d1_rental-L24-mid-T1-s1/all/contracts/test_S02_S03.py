from datetime import datetime, timezone
from decimal import Decimal

from rental import pricing


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_three_days_with_weekend_gets_7_5_percent_of_unrounded_gross():
    lines = pricing.price_lines("camera", T(2036, 2, 2, 9), T(2036, 2, 5, 9), "BRONZE")
    assert lines == [
        ("rental", Decimal("185.06")),
        ("weekend_surcharge", Decimal("30.84")),
        ("duration_discount", Decimal("-16.19")),
    ]
    assert pricing.price_total(lines) == Decimal("199.71")


def test_two_days_no_duration_line():
    lines = pricing.price_lines("camera", T(2036, 2, 2, 9), T(2036, 2, 4, 9), "BRONZE")
    assert [k for k, _ in lines] == ["rental", "weekend_surcharge"]
    assert pricing.price_total(lines) == Decimal("154.21")


def test_eight_days_fifteen_percent():
    lines = pricing.price_lines("camera", T(2036, 2, 2, 9), T(2036, 2, 10, 9), "BRONZE")
    assert pricing.price_total(lines) == Decimal("458.78")
