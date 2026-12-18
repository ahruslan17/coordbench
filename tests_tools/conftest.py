"""Shared pytest configuration for the sandbox tool tests."""

from __future__ import annotations


def pytest_configure(config) -> None:
    config.addinivalue_line(
        "markers",
        "docker: integration test that needs the docker CLI and daemon "
        "(skipped when docker is unavailable)",
    )
