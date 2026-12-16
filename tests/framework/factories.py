"""Builds test data through the API, the same way a real client would.

Every call makes new data (a new email each time), so tests never share data
and can run in any order.
"""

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


def create_user(auth_client):
    """Register a new customer, log in, and return the user with its tokens."""
    data = new_user_data()
    registered = auth_client.register(data)
    assert registered.status_code == 201, f"register failed: {registered.text}"
    return _login(auth_client, data["email"], data["password"], data["full_name"])


def login_admin(auth_client):
    """Log in as the admin user that the API creates at startup."""
    return _login(auth_client, config.ADMIN_EMAIL, config.ADMIN_PASSWORD, "Admin")


def _login(auth_client, email, password, full_name):
    login = auth_client.login(email, password)
    assert login.status_code == 200, f"login failed: {login.text}"
    tokens = login.json()
    profile = auth_client.me(tokens["access_token"]).json()
    return LoggedInUser(
        id=profile["id"],
        email=profile["email"],
        password=password,
        full_name=full_name,
        access_token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
    )
