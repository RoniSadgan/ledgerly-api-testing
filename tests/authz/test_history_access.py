"""Who can read an account's transaction history: the owner and admins. For anyone else,
the account does not exist (404). The full role matrix comes in a later phase."""

import uuid

import pytest

from framework.assertions import assert_error

pytestmark = pytest.mark.authz


def test_customer_cannot_read_another_customers_history(accounts_client, factory, user, other_user):
    """GET /accounts/{id}/transactions for someone else's account returns 404."""
    account = factory.funded_account(other_user, "50.00")

    response = accounts_client.history(user.access_token, account["id"])

    assert_error(response, 404, "NOT_FOUND")


def test_receiver_cannot_read_the_senders_history(
    accounts_client, transfers_client, factory, user, other_user
):
    """Receiving a transfer from an account does not give access to that account's history."""
    sender = factory.funded_account(other_user, "50.00")
    receiver = factory.account(user)
    transfers_client.create(other_user.access_token, sender["id"], receiver["id"], "5.00")

    response = accounts_client.history(user.access_token, sender["id"])

    assert_error(response, 404, "NOT_FOUND")


def test_admin_can_read_any_history(accounts_client, factory, admin, user):
    """An admin can read any customer's history."""
    account = factory.funded_account(user, "50.00")

    response = accounts_client.history(admin.access_token, account["id"])

    assert response.status_code == 200
    assert [item["amount"] for item in response.json()["items"]] == ["50.00"]


def test_unknown_account_history_returns_404(accounts_client, user):
    """The history of an account id that does not exist returns 404."""
    response = accounts_client.history(user.access_token, uuid.uuid4())

    assert_error(response, 404, "NOT_FOUND")


def test_history_with_an_invalid_account_id_returns_400(accounts_client, user):
    """An account id that is not a UUID returns 400, not 404 or 500."""
    response = accounts_client.history(user.access_token, "not-a-uuid")

    assert_error(response, 400, "VALIDATION_ERROR")


def test_history_needs_a_token(client, factory, user):
    """The history without a token returns 401."""
    account = factory.account(user)

    response = client.get(f"/accounts/{account['id']}/transactions")

    assert_error(response, 401, "UNAUTHORIZED")


def test_bad_filter_on_another_customers_account_is_400(accounts_client, factory, user, other_user):
    """The request format is checked first, so a bad filter is 400 for any account.

    Same rule as transfers (DECISIONS entry 36): 400 says nothing about the account.
    """
    account = factory.account(other_user)

    response = accounts_client.history(user.access_token, account["id"], sort="price")

    assert_error(response, 400, "VALIDATION_ERROR")
