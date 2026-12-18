"""Fixtures for the visible example tests."""
import pytest


@pytest.fixture
def pkg():
    import knob
    return knob
