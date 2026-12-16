"""Customers see and delete only their own webhooks. Role checks are in test_role_matrix.py."""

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
