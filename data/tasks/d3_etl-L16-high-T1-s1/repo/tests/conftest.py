"""Fixtures for the visible example tests."""
import datetime

import pytest


def _default_now():
    return datetime.datetime(2024, 1, 1, 12, 0, 0, tzinfo=datetime.timezone.utc)


class FakeClock:
    def __init__(self, now=None):
        self._now = now or _default_now()

    def now(self):
        return self._now

    def set(self, value):
        if value.tzinfo is None:
            raise ValueError("the clock must be timezone-aware")
        self._now = value.astimezone(datetime.timezone.utc)

    def advance(self, **delta):
        self._now = self._now + datetime.timedelta(**delta)


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def pkg():
    import freightflow
    return freightflow
