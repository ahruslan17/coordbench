"""Fixtures for the visible example tests."""
import pytest


@pytest.fixture
def pkg():
    import cellar
    return cellar
