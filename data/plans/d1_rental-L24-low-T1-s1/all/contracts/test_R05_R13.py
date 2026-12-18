"""Boundary R05 -> R13: reschedule re-applies the promo without validity check or new use."""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

import rental


def U(*a):
    return datetime(*a, tzinfo=timezone.utc)


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


@pytest.fixture
def env():
    c = Clock(U(2033, 2, 11, 9))
    s = rental.RentalService(c)
    s.add_item("I1", "city_bike", "100000.00")
    s.add_item("I2", "city_bike", "100000.00")
    s.add_item("I3", "city_bike", "100000.00")
    s.add_member("G", "Gold", "GOLD")
    return s, c


def test_expired_code_still_applied(env):
    s, c = env
    bid = s.book("G", "I1", U(2033, 4, 20, 9), U(2033, 4, 22, 9), promo_code="YFFCK24")
    assert s.booking(bid).price == Decimal("15.88")
    c.t = U(2033, 4, 13, 9)  # YFFCK24 expired at 2033-04-12 09:00
    with pytest.raises(rental.DomainError) as ei:
        s.quote("G", "I2", U(2033, 4, 21, 9), U(2033, 4, 24, 9), promo_code="YFFCK24")
    assert ei.value.code == "PROMO_INVALID"
    delta = s.reschedule(bid, U(2033, 4, 21, 9), U(2033, 4, 24, 9))
    assert delta == Decimal("9.52")
    assert s.booking(bid).price == Decimal("25.40")
    ev = s.events()[-1]
    assert ev.type == "RESCHEDULED"
    assert ev.data == {"booking_id": bid, "delta": Decimal("9.52")}


def test_reschedule_does_not_count_a_use(env):
    s, c = env
    bid = s.book("G", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")
    assert s.booking(bid).price == Decimal("5.76")
    delta = s.reschedule(bid, U(2033, 2, 16, 9), U(2033, 2, 18, 9))
    assert delta == Decimal("-3.73")
    assert s.booking(bid).price == Decimal("2.03")
    s.book("G", "I2", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")  # 2nd use
    with pytest.raises(rental.DomainError) as ei:
        s.book("G", "I3", U(2033, 2, 12, 9), U(2033, 2, 14, 9), promo_code="TJTMH78")
    assert ei.value.code == "PROMO_INVALID"


def test_reschedule_errors(env):
    s, c = env
    bid = s.book("G", "I1", U(2033, 2, 12, 9), U(2033, 2, 14, 9))
    s.book("G", "I2", U(2033, 2, 16, 9), U(2033, 2, 17, 9))
    for args, code in [
        (("B99", U(2033, 2, 12, 9), U(2033, 2, 13, 9)), "NOT_FOUND"),
        ((bid, U(2033, 2, 13, 9), U(2033, 2, 12, 9)), "INVALID_PERIOD"),
        ((bid, U(2033, 2, 10, 9), U(2033, 2, 12, 9)), "INVALID_PERIOD"),
        ((bid, datetime(2033, 2, 12, 9), U(2033, 2, 13, 9)), "INVALID_ARGUMENT"),
    ]:
        with pytest.raises(rental.DomainError) as ei:
            s.reschedule(*args)
        assert ei.value.code == code
    # own period does not block itself
    assert s.reschedule(bid, U(2033, 2, 12, 9), U(2033, 2, 14, 9)) == Decimal("0.00")
    s.cancel(bid)
    with pytest.raises(rental.DomainError) as ei:
        s.reschedule(bid, U(2033, 2, 12, 9), U(2033, 2, 13, 9))
    assert ei.value.code == "INVALID_STATE"
