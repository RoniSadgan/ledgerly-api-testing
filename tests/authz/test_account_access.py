"""Who can open and read accounts. The full role matrix comes in a later phase."""

import pytest

from framework.assertions import assert_error

pytestmark = pytest.mark.authz


def test_customer_cannot_read_another_customers_account(accounts_client, factory, user, other_user):
    """GET /accounts/{id} for someone else's account returns 404, as if it did not exist."""
    account = factory.funded_account(other_user, "50.00")

    response = accounts_client.get_one(user.access_token, account["id"])

    assert_error(response, 404, "NOT_FOUND")


def test_account_list_does_not_show_other_customers_accounts(
    accounts_client, factory, user, other_user
):
    """GET /accounts never includes another customer's accounts."""
    own = factory.account(user, "USD")
    factory.account(other_user, "USD")

    accounts = accounts_client.list(user.access_token).json()

    assert [account["id"] for account in accounts] == [own["id"]]


def test_admin_can_read_any_account(accounts_client, factory, admin, user):
    """An admin can read any customer's account."""
    account = factory.account(user)

    response = accounts_client.get_one(admin.access_token, account["id"])

    assert response.status_code == 200
    assert response.json()["id"] == account["id"]


def test_admin_cannot_open_an_account(accounts_client, admin):
    """Only customers open accounts; an admin gets 403 FORBIDDEN."""
    response = accounts_client.create(admin.access_token, "USD")

    assert_error(response, 403, "FORBIDDEN")


def test_admin_cannot_list_accounts(accounts_client, admin):
    """GET /accounts is a customer endpoint; an admin gets 403."""
    response = accounts_client.list(admin.access_token)

    assert_error(response, 403, "FORBIDDEN")
