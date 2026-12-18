"""Fixtures for the visible example tests."""
import pytest


@pytest.fixture
def pkg():
    import tally
    return tally
