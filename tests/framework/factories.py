"""Builds test data through the API, the same way a real client would.

Every call makes new data (a new email each time), so tests never share data
and can run in any order. Tests use it through the `factory` fixture:

    user = factory.user()
    account = factory.funded_account(user, "100.00", currency="EUR")
"""

import time
import uuid
from dataclasses import dataclass

from faker import Faker

from framework import config

fake = Faker()


@dataclass
class LoggedInUser:
    id: str
    email: str
    password: str
    full_name: str
    access_token: str
    refresh_token: str


def new_user_data():
    """A valid register body with a new, unique email."""
    return {
        "email": f"user-{uuid.uuid4().hex[:12]}@example.com",
        "password": f"Passw0rd-{uuid.uuid4().hex[:8]}",
        "full_name": fake.name(),
    }


def login(auth_client, email, password, full_name):
    """Log in and return a LoggedInUser with both tokens."""
    response = auth_client.login(email, password)
    return logged_in_user(auth_client, response, password, full_name)


def logged_in_user(auth_client, login_response, password, full_name):
    """Turn a login response into a LoggedInUser (asks GET /users/me for the id and email)."""
    assert login_response.status_code == 200, f"login failed: {login_response.text}"
    tokens = login_response.json()
    profile = auth_client.me(tokens["access_token"]).json()
    return LoggedInUser(
        id=profile["id"],
        email=profile["email"],
        password=password,
        full_name=full_name,
        access_token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
    )


def login_admin(auth_client):
    """Log in as the admin user that the API creates at startup.

    The API allows 5 logins per minute for one email. If this run started just after another
    one, the login gets 429 RATE_LIMITED: wait the Retry-After seconds and try once more.
    """
    response = auth_client.login(config.ADMIN_EMAIL, config.ADMIN_PASSWORD)
    if response.status_code == 429:
        time.sleep(int(response.headers["Retry-After"]))
        response = auth_client.login(config.ADMIN_EMAIL, config.ADMIN_PASSWORD)
    return logged_in_user(auth_client, response, config.ADMIN_PASSWORD, "Admin")


class DataFactory:
    """Makes users and accounts. Each method checks its own API call worked,
    so a broken setup fails with a clear message instead of a confusing one later."""

    def __init__(self, auth_client, accounts_client, admin_client, admin):
        self.auth = auth_client
        self.accounts = accounts_client
        self.admin_client = admin_client
        self.admin = admin

    def user(self):
        """Register a new customer, log in, and return the user with its tokens."""
        data = new_user_data()
        response = self.auth.register(data)
        assert response.status_code == 201, f"register failed: {response.text}"
        return login(self.auth, data["email"], data["password"], data["full_name"])

    def account(self, user, currency="USD"):
        """Open an account for the user. Returns the account as a dict (balance "0.00")."""
        response = self.accounts.create(user.access_token, currency)
        assert response.status_code == 201, f"create account failed: {response.text}"
        return response.json()

    def funded_account(self, user, amount, currency="USD"):
        """Open an account and have the admin deposit `amount` into it.

        Returns the account as a dict, read again after the deposit.
        """
        account = self.account(user, currency)
        response = self.admin_client.deposit(self.admin.access_token, account["id"], amount)
        assert response.status_code == 201, f"deposit failed: {response.text}"
        return self.accounts.get_one(user.access_token, account["id"]).json()
