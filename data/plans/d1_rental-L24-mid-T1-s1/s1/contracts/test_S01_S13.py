from datetime import datetime, timezone

import pytest

import rental


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t


def T(*a):
    return datetime(*a, tzinfo=timezone.utc)


def _svc():
    c = Clock(T(2036, 1, 13, 9))
    svc = rental.RentalService(c)
    svc.add_item("I1", "camera", "1000.00")
    svc.add_member("M1", "One", "GOLD")
    svc.add_member("M2", "Two", "GOLD")
    return svc, c


def _code(fn, *a):
    with pytest.raises(rental.DomainError) as ei:
        fn(*a)
    return ei.value.code


def test_buffer_after_end():
    svc, _ = _svc()
    svc.book("M1", "I1", T(2036, 1, 15, 9), T(2036, 1, 16, 9))
    assert _code(svc.quote, "M2", "I1", T(2036, 1, 16, 12, 59), T(2036, 1, 17, 9)) == "ITEM_UNAVAILABLE"
    svc.book("M2", "I1", T(2036, 1, 16, 13), T(2036, 1, 17, 9))


def test_buffer_before_next_start():
    svc, _ = _svc()
    svc.book("M1", "I1", T(2036, 1, 18, 9), T(2036, 1, 19, 9))
    assert _code(svc.book, "M2", "I1", T(2036, 1, 17, 9), T(2036, 1, 18, 5, 1)) == "ITEM_UNAVAILABLE"
    svc.book("M2", "I1", T(2036, 1, 17, 9), T(2036, 1, 18, 5, 0))


def test_overdue_pickup_blocks_forever():
    svc, c = _svc()
    bid = svc.book("M1", "I1", T(2036, 1, 14, 9), T(2036, 1, 15, 9))
    c.t = T(2036, 1, 14, 9)
    svc.pick_up(bid)
    c.t = T(2036, 1, 15, 9)
    assert _code(svc.quote, "M2", "I1", T(2036, 2, 20, 9), T(2036, 2, 21, 9)) == "ITEM_UNAVAILABLE"
