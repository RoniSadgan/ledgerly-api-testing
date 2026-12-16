"""Odd input must get a clear 400, never a 500, and no error may show the API's insides.

A 500 means the API did not expect the input: often a missing check that an attacker can
look for. Stack traces, SQL and file paths in an error body help an attacker too.

The cases here are real bugs found in phase 8 (docs/qa/BUGS_FOUND.md): each one was a 500.
"""

import pytest

from framework.assertions import assert_error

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
