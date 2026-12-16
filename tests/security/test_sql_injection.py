"""SQL injection: client text that tries to change the API's SQL.

The API never puts client text into SQL text: values go in as query parameters (%s), and
the sort order is picked from a fixed list. So an injection attempt is either refused
(400, because it is not a valid value) or treated as plain text, which matches nothing
or is saved exactly as sent.
"""

import pytest

from framework.assertions import assert_error
from framework.factories import new_user_data

pytestmark = pytest.mark.security


@pytest.mark.parametrize(
    "params",
    [
        {"sort": "amount; DROP TABLE ledger_entries; --"},
        {"sort": "amount, (SELECT pg_sleep(5))"},
        {"direction": "in' OR '1'='1"},
        {"min_amount": "1 OR 1=1"},
        {"from_date": "2026-01-01' OR '1'='1"},
        {"page": "1; DROP TABLE users"},
    ],
    ids=["sort-drop-table", "sort-subquery", "direction", "min-amount", "from-date", "page"],
)
def test_injection_in_history_parameters_returns_400(accounts_client, factory, user, params):
    """SQL in a history filter, the sort or the page is not a valid value, so it returns 400."""
    account = factory.funded_account(user, "10.00")

    response = accounts_client.history(user.access_token, account["id"], **params)

    assert_error(response, 400, "VALIDATION_ERROR")


def test_injection_in_user_search_matches_nothing(admin_client, admin, user):
    """GET /admin/users?email=' OR '1'='1 returns no users.

    If the text changed the SQL, "OR '1'='1" would make every user match.
    """
    response = admin_client.users(admin.access_token, email="' OR '1'='1")

    assert response.status_code == 200
    assert response.json()["total"] == 0


@pytest.mark.parametrize(
    "params",
    [{"action": "account.deposit' OR '1'='1"}, {"account_id": "' OR '1'='1"}],
    ids=["action", "account-id"],
)
def test_injection_in_audit_log_filters_returns_400(admin_client, admin, params):
    """SQL in the audit log's action or account_id filter is not a valid value: 400."""
    response = admin_client.audit_log(admin.access_token, **params)

    assert_error(response, 400, "VALIDATION_ERROR")


@pytest.mark.parametrize(
    "email_suffix, password",
    [("' --", "anything"), ("", "' OR '1'='1")],
    ids=["comment-out-password-check", "always-true-password"],
)
def test_injection_in_login_does_not_log_in(auth_client, user, email_suffix, password):
    """Classic login bypasses return 401: "user@x' --" with any password, or "' OR '1'='1"."""
    response = auth_client.login(user.email + email_suffix, password)

    assert_error(response, 401, "UNAUTHORIZED")


def test_sql_in_a_name_is_saved_as_plain_text(auth_client, db):
    """A full name that is SQL is saved and returned exactly as sent, and runs nothing."""
    name = "Robert'); DROP TABLE users; --"
    data = {**new_user_data(), "full_name": name}

    response = auth_client.register(data)

    assert response.status_code == 201
    assert response.json()["full_name"] == name
    assert db.get_user_by_email(data["email"])["full_name"] == name


def test_sql_in_a_transfer_description_is_saved_as_plain_text(
    transfers_client, db, factory, user, other_user
):
    """A transfer description that is SQL is saved and returned exactly as sent."""
    description = "'; UPDATE accounts SET balance_cents = 999999999; --"
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "1.00", description=description
    )

    assert response.status_code == 201
    assert response.json()["description"] == description
    assert db.get_transaction(response.json()["id"])["description"] == description
    assert db.get_account(sender["id"])["balance_cents"] == 900
