"""Who can create, list and delete webhooks: only customers, and only their own webhooks."""

import uuid

import pytest

from framework.assertions import assert_error

pytestmark = pytest.mark.authz


def test_customer_cannot_delete_another_customers_webhook(webhooks_client, user, other_user):
    """Deleting someone else's webhook returns 404, as if it did not exist, and it is kept."""
    webhook = webhooks_client.create(other_user.access_token, "https://example.com/hook").json()

    response = webhooks_client.delete_one(user.access_token, webhook["id"])

    assert_error(response, 404, "NOT_FOUND")
    assert webhooks_client.list(other_user.access_token).json() == [webhook]


def test_webhook_list_does_not_show_other_customers_webhooks(webhooks_client, user, other_user):
    """GET /webhooks never includes another customer's webhooks."""
    own = webhooks_client.create(user.access_token, "https://example.com/mine").json()
    webhooks_client.create(other_user.access_token, "https://example.com/theirs")

    assert webhooks_client.list(user.access_token).json() == [own]


@pytest.mark.parametrize(
    "method, path",
    [("POST", "/webhooks"), ("GET", "/webhooks"), ("DELETE", f"/webhooks/{uuid.uuid4()}")],
    ids=["create", "list", "delete"],
)
def test_admin_cannot_use_webhooks(client, admin, method, path):
    """Webhooks are for customers; an admin gets 403 on create, list and delete."""
    response = client.request(
        method, path, token=admin.access_token, json={"url": "https://example.com/hook"}
    )

    assert_error(response, 403, "FORBIDDEN")


@pytest.mark.parametrize(
    "method, path",
    [("POST", "/webhooks"), ("GET", "/webhooks"), ("DELETE", f"/webhooks/{uuid.uuid4()}")],
    ids=["create", "list", "delete"],
)
def test_webhooks_need_a_token(client, method, path):
    """Create, list and delete without a token return 401."""
    response = client.request(method, path, json={"url": "https://example.com/hook"})

    assert_error(response, 401, "UNAUTHORIZED")
