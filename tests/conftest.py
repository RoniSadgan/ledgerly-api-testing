"""Shared fixtures for all tests in tests/."""

import logging

import pytest

from framework import factories
from framework.clients.auth_client import AuthClient
from framework.db import DbHelper
from framework.http_client import BaseClient

# httpx logs a short line for every request; BaseClient already logs more, so hide it.
logging.getLogger("httpx").setLevel(logging.WARNING)


@pytest.fixture(scope="session")
def client():
    """An HTTP client with no login, shared by the whole test run."""
    http_client = BaseClient()
    yield http_client
    http_client.close()


@pytest.fixture(scope="session")
def auth_client():
    auth = AuthClient()
    yield auth
    auth.close()


@pytest.fixture(scope="session")
def db():
    """A database connection for SQL checks, shared by the whole test run."""
    helper = DbHelper()
    yield helper
    helper.close()


@pytest.fixture
def user(auth_client):
    """A new customer, registered and logged in, for this test only."""
    return factories.create_user(auth_client)


@pytest.fixture
def other_user(auth_client):
    """A second new customer, for tests where two users must not see each other's data."""
    return factories.create_user(auth_client)


@pytest.fixture(scope="session")
def admin(auth_client):
    """The admin user, logged in once per test run.

    Once, because logins will be rate limited per email. The access token lasts 15 minutes,
    which is longer than a full test run.
    """
    return factories.login_admin(auth_client)
