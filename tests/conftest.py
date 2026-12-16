"""Shared fixtures for all tests in tests/."""

import logging

import pytest

from framework.http_client import BaseClient

# httpx logs a short line for every request; BaseClient already logs more, so hide it.
logging.getLogger("httpx").setLevel(logging.WARNING)


@pytest.fixture(scope="session")
def client():
    """An HTTP client with no login, shared by the whole test run."""
    http_client = BaseClient()
    yield http_client
    http_client.close()
