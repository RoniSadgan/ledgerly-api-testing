"""Shared fixtures for all tests in tests/."""

import logging

import pytest

from framework import factories
from framework.clients.accounts_client import AccountsClient
from framework.clients.admin_client import AdminClient
from framework.clients.auth_client import AuthClient
from framework.clients.transfers_client import TransfersClient
from framework.clients.webhooks_client import WebhooksClient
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


@pytest.fixture(scope="session")
def accounts_client():
    accounts = AccountsClient()
    yield accounts
    accounts.close()


@pytest.fixture(scope="session")
def admin_client():
    admin_api = AdminClient()
    yield admin_api
    admin_api.close()


@pytest.fixture(scope="session")
def transfers_client():
    transfers = TransfersClient()
    yield transfers
    transfers.close()


@pytest.fixture(scope="session")
def webhooks_client():
    webhooks = WebhooksClient()
    yield webhooks
    webhooks.close()


@pytest.fixture(scope="session")
def admin(auth_client):
    """The admin user, logged in once per test run (with pytest-xdist: once per worker).

    Once, because the API allows only 5 logins per minute for one email. With -n 4 a run
    uses 4 of them. A second run started within a minute gets RATE_LIMITED here; the login
    then waits the Retry-After seconds and tries once more (see factories.login_admin).
    The access token lasts 15 minutes, longer than a full run.
    """
    return factories.login_admin(auth_client)


@pytest.fixture(scope="session")
def factory(auth_client, accounts_client, admin_client, admin):
    """Makes new users and accounts through the API. See framework/factories.py."""
    return factories.DataFactory(auth_client, accounts_client, admin_client, admin)


@pytest.fixture
def user(factory):
    """A new customer, registered and logged in, for this test only."""
    return factory.user()


@pytest.fixture
def other_user(factory):
    """A second new customer, for tests where two users must not see each other's data."""
    return factory.user()
