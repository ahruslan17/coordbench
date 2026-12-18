"""Fixtures for the visible example tests."""
from datetime import datetime, timedelta

import pytest

T0 = datetime.fromisoformat('2033-02-11T09:00:00+00:00')


class FakeClock:
    def __init__(self, t: datetime):
        self.t = t
        self.calls = 0

    def now(self) -> datetime:
        self.calls += 1
        return self.t

    def set(self, t: datetime) -> None:
        self.t = t

    def advance(self, **kw) -> None:
        self.t = self.t + timedelta(**kw)


@pytest.fixture
def clock():
    return FakeClock(T0)


@pytest.fixture
def svc(clock):
    import rental
    return rental.RentalService(clock)
