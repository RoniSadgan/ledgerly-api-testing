"""Who can make and see transfers. Another customer's transfer looks like it does not exist."""

import pytest

from framework.assertions import assert_error

pytestmark = pytest.mark.authz


def test_customer_cannot_send_from_another_customers_account(
    transfers_client, accounts_client, factory, user, other_user
):
    """Sending from someone else's account returns 404, and their money stays."""
    victim = factory.funded_account(other_user, "100.00")
    thief = factory.account(user)

    response = transfers_client.create(user.access_token, victim["id"], thief["id"], "100.00")

    assert_error(response, 404, "NOT_FOUND")
    assert accounts_client.balance(other_user.access_token, victim["id"]) == "100.00"
    assert accounts_client.balance(user.access_token, thief["id"]) == "0.00"


def test_admin_cannot_make_a_transfer(transfers_client, factory, admin, user, other_user):
    """Admins move money only by deposit; POST /transfers as an admin returns 403."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)

    response = transfers_client.create(admin.access_token, sender["id"], receiver["id"], "1.00")

    assert_error(response, 403, "FORBIDDEN")


@pytest.mark.parametrize("method, path", [("POST", "/transfers"), ("GET", "/transfers")])
def test_transfers_need_a_token(client, method, path):
    """POST and GET /transfers without a token return 401."""
    response = client.request(method, path, json={}, headers={"Idempotency-Key": "k"})

    assert_error(response, 401, "UNAUTHORIZED")


def test_customer_cannot_read_a_transfer_between_two_others(
    transfers_client, factory, user, other_user
):
    """A third customer gets 404 for a transfer between two other customers."""
    sender = factory.funded_account(other_user, "10.00")
    receiver = factory.account(factory.user())
    transfer = transfers_client.create(
        other_user.access_token, sender["id"], receiver["id"], "1.00"
    ).json()

    response = transfers_client.get_one(user.access_token, transfer["id"])

    assert_error(response, 404, "NOT_FOUND")


def test_transfer_list_does_not_show_other_customers_transfers(
    transfers_client, factory, user, other_user
):
    """A transfer between two other customers is not in the list of a third customer."""
    factory.account(user)
    sender = factory.funded_account(other_user, "10.00")
    receiver = factory.account(factory.user())
    transfers_client.create(other_user.access_token, sender["id"], receiver["id"], "1.00")

    page = transfers_client.list(user.access_token).json()

    assert page["items"] == []
    assert page["total"] == 0


def test_admin_can_read_any_transfer(transfers_client, factory, admin, user, other_user):
    """An admin can read a transfer between two customers."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    transfer = transfers_client.create(user.access_token, sender["id"], receiver["id"], "1.00")

    response = transfers_client.get_one(admin.access_token, transfer.json()["id"])

    assert response.status_code == 200
    assert response.json() == transfer.json()


def test_admin_cannot_list_transfers(transfers_client, admin):
    """GET /transfers is a customer list ("my transfers"); an admin gets 403."""
    response = transfers_client.list(admin.access_token)

    assert_error(response, 403, "FORBIDDEN")
