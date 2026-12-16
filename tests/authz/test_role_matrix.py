"""The role matrix: which role may call which endpoint.

ENDPOINTS lists every endpoint that needs a token, with the roles allowed to call it.
From that one table the tests check the "no" cells of the matrix:

- no token at all: 401 on every endpoint in the table
- a customer on an admin endpoint: 403
- an admin on a customer endpoint: 403

The "yes" cells (a customer or an admin doing what they may do) are covered by the
functional tests in tests/api. Not in the table: the public endpoints (/health, register,
login, refresh), which need no token. Which customer may see which data (the "owner" checks)
is in the other files in this folder.

{account} in a path is an account of the customer under test, so a customer calling an
admin endpoint does it even on their own account. {random} is a random id: the role is
checked before the API looks anything up, so the id does not change the answer.
"""

import uuid

import pytest

from framework.assertions import assert_error

pytestmark = pytest.mark.authz

ANY_USER = "any logged-in user"
CUSTOMER = "customer only"
ADMIN = "admin only"

# (method, path, who may call it, a valid request body)
ENDPOINTS = [
    ("POST", "/auth/logout", ANY_USER, {"refresh_token": "x"}),
    ("GET", "/users/me", ANY_USER, None),
    ("GET", "/accounts/{account}", ANY_USER, None),
    ("GET", "/accounts/{account}/transactions", ANY_USER, None),
    ("GET", "/transfers/{random}", ANY_USER, None),
    ("POST", "/accounts", CUSTOMER, {"currency": "EUR"}),
    ("GET", "/accounts", CUSTOMER, None),
    (
        "POST",
        "/transfers",
        CUSTOMER,
        {"from_account_id": "{account}", "to_account_id": "{random}", "amount": "1.00"},
    ),
    ("GET", "/transfers", CUSTOMER, None),
    ("POST", "/webhooks", CUSTOMER, {"url": "https://example.com/hook"}),
    ("GET", "/webhooks", CUSTOMER, None),
    ("DELETE", "/webhooks/{random}", CUSTOMER, None),
    ("GET", "/admin/users", ADMIN, None),
    ("POST", "/admin/accounts/{account}/deposit", ADMIN, {"amount": "1.00"}),
    ("POST", "/admin/accounts/{account}/freeze", ADMIN, None),
    ("POST", "/admin/accounts/{account}/unfreeze", ADMIN, None),
    ("GET", "/admin/audit-log", ADMIN, None),
]


def endpoints_for(*roles):
    """The (method, path, body) of the endpoints in the table for these roles, as pytest params."""
    return [
        pytest.param(method, path, body, id=f"{method} {path}")
        for method, path, who, body in ENDPOINTS
        if who in roles
    ]


def fill(text, account_id):
    """Put real values in place of {account} and {random}."""
    return text.replace("{account}", str(account_id)).replace("{random}", str(uuid.uuid4()))


def call(client, method, path, body, account_id, token=None):
    """Send the request. Every request has an Idempotency-Key, which POST /transfers needs."""
    if body is not None:
        body = {name: fill(value, account_id) for name, value in body.items()}
    return client.request(
        method,
        fill(path, account_id),
        token=token,
        json=body,
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )


@pytest.mark.parametrize("method, path, body", endpoints_for(ANY_USER, CUSTOMER, ADMIN))
def test_no_token_gets_401(client, method, path, body):
    """Every endpoint in the table returns 401 when the request has no token."""
    response = call(client, method, path, body, account_id=uuid.uuid4())

    assert_error(response, 401, "UNAUTHORIZED")


@pytest.mark.parametrize("method, path, body", endpoints_for(ADMIN))
def test_customer_gets_403_from_admin_endpoints(client, factory, user, method, path, body):
    """A customer gets 403 from every admin endpoint, even on their own account."""
    account = factory.account(user)

    response = call(client, method, path, body, account["id"], token=user.access_token)

    assert_error(response, 403, "FORBIDDEN")


@pytest.mark.parametrize("method, path, body", endpoints_for(CUSTOMER))
def test_admin_gets_403_from_customer_endpoints(client, factory, admin, user, method, path, body):
    """An admin gets 403 from every customer-only endpoint (accounts, transfers, webhooks).

    {account} is a real customer's account, so the admin tries to send that customer's money.
    """
    account = factory.funded_account(user, "10.00")

    response = call(client, method, path, body, account["id"], token=admin.access_token)

    assert_error(response, 403, "FORBIDDEN")
