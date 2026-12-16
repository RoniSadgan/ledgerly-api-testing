"""Odd input must get a clear 400, never a 500, and no error may show the API's insides.

A 500 means the API did not expect the input: often a missing check that an attacker can
look for. Stack traces, SQL and file paths in an error body help an attacker too.

The cases here are real bugs found in phase 8 (docs/qa/BUGS_FOUND.md): each one was a 500.
"""

import pytest

from framework.assertions import assert_error
from framework.factories import new_user_data

pytestmark = pytest.mark.security

# Text that would show the API's insides: a Python stack trace, the database driver, SQL,
# or a path in the API container.
INTERNAL_WORDS = ["Traceback", 'File "', "psycopg", "SELECT ", "INSERT ", "/srv/app"]


def assert_no_internals(response):
    for word in INTERNAL_WORDS:
        assert word not in response.text, f"the response shows {word!r}: {response.text}"


@pytest.mark.parametrize(
    "path",
    ["/transfers", "/accounts/{account}/transactions", "/admin/users", "/admin/audit-log"],
    ids=["transfers", "history", "admin-users", "audit-log"],
)
def test_huge_page_number_returns_400(client, factory, admin, user, path):
    """page=10**18 returns 400 on every list. It was a 500: the SQL OFFSET was too big."""
    account = factory.account(user)
    token = admin.access_token if path.startswith("/admin") else user.access_token

    response = client.get(
        path.replace("{account}", account["id"]), token=token, params={"page": 10**18}
    )

    assert_error(response, 400, "VALIDATION_ERROR")
    assert_no_internals(response)


# The NUL character. PostgreSQL cannot store it in text, so it must be refused before any SQL.
NUL = "\x00"


@pytest.mark.parametrize(
    "path, field",
    [
        ("/auth/register", "email"),
        ("/auth/register", "full_name"),
        ("/auth/login", "email"),
    ],
    ids=["register-email", "register-full-name", "login-email"],
)
def test_nul_character_in_auth_text_returns_400(auth_client, db, path, field):
    """A NUL character in the email or name returns 400 (and register creates no user).

    It was a 500: PostgreSQL cannot store NUL in text, and the API sent it to the database.
    """
    data = new_user_data()
    body = {"email": data["email"], "password": data["password"]}
    if path == "/auth/register":
        body["full_name"] = data["full_name"]
    body[field] = f"a{NUL}{body[field]}"

    response = auth_client.post(path, json=body)

    assert_error(response, 400, "VALIDATION_ERROR")
    assert_no_internals(response)
    if path == "/auth/register":
        assert db.get_user_by_email(data["email"]) is None


def test_nul_character_in_transfer_description_returns_400(
    transfers_client, accounts_client, factory, user, other_user
):
    """A NUL character in a transfer description returns 400 and moves no money."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "1.00", description=f"rent{NUL}"
    )

    assert_error(response, 400, "VALIDATION_ERROR")
    assert_no_internals(response)
    assert accounts_client.balance(user.access_token, sender["id"]) == "10.00"


def test_nul_character_in_user_search_returns_400(admin_client, admin):
    """A NUL character in the admin's email search (GET /admin/users?email=) returns 400."""
    response = admin_client.users(admin.access_token, email=f"user{NUL}")

    assert_error(response, 400, "VALIDATION_ERROR")
    assert_no_internals(response)
