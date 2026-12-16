"""SQL checks of the webhooks table after API calls, and its constraints."""

import psycopg
import pytest

pytestmark = pytest.mark.db


def test_webhook_row_has_the_callers_id_and_the_exact_url(webhooks_client, db, user):
    """The saved row belongs to the caller and holds the URL exactly as it was sent."""
    url = "https://Example.com/Hook?b=2&a=1"

    webhook = webhooks_client.create(user.access_token, url).json()

    rows = db.get_webhooks(user.id)
    assert len(rows) == 1
    assert str(rows[0]["id"]) == webhook["id"]
    assert str(rows[0]["user_id"]) == user.id
    assert rows[0]["url"] == url


def test_refused_webhooks_write_no_rows(webhooks_client, db, user):
    """An unsafe URL and a webhook over the limit both leave no extra row in the table."""
    webhooks_client.create(user.access_token, "https://127.0.0.1/")
    assert db.get_webhooks(user.id) == []

    for number in range(5):
        webhooks_client.create(user.access_token, f"https://example.com/{number}")
    webhooks_client.create(user.access_token, "https://example.com/6")

    assert len(db.get_webhooks(user.id)) == 5


def test_delete_removes_the_row(webhooks_client, db, user):
    """DELETE /webhooks/{id} removes the row from the table, not only from the list."""
    webhook = webhooks_client.create(user.access_token, "https://example.com/hook").json()

    webhooks_client.delete_one(user.access_token, webhook["id"])

    assert db.get_webhooks(user.id) == []


@pytest.mark.parametrize("url", ["", "https://example.com/" + "a" * 2029], ids=["empty", "2049"])
def test_webhooks_table_rejects_bad_url_length(db, user, url):
    """The database itself refuses an empty URL or one over 2048 characters."""
    with pytest.raises(psycopg.errors.CheckViolation):
        db.query_one(
            "INSERT INTO webhooks (user_id, url) VALUES (%s, %s) RETURNING id", (user.id, url)
        )
