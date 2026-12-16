"""SQL checks of what register, login and logout write to the database."""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from framework.factories import new_user_data

pytestmark = pytest.mark.db


def test_password_is_stored_as_bcrypt_hash(auth_client, db):
    """The users table holds a bcrypt hash, never the password itself."""
    data = new_user_data()
    auth_client.register(data)

    row = db.get_user_by_email(data["email"])

    assert row["password_hash"].startswith("$2b$")
    assert data["password"] not in row["password_hash"]


def test_same_password_gives_different_hashes_for_two_users(auth_client, db):
    """Two users with the same password have different hashes (each hash has its own salt)."""
    first, second = new_user_data(), new_user_data()
    second["password"] = first["password"]
    auth_client.register(first)
    auth_client.register(second)

    first_hash = db.get_user_by_email(first["email"])["password_hash"]
    second_hash = db.get_user_by_email(second["email"])["password_hash"]

    assert first_hash != second_hash


def test_registered_user_row_has_lowercase_email_and_customer_role(auth_client, db):
    """Register writes one row with the email in lowercase and role customer."""
    data = new_user_data()
    data["email"] = data["email"].upper()
    auth_client.register(data)

    row = db.get_user_by_email(data["email"].lower())

    assert row["role"] == "customer"
    assert row["full_name"] == data["full_name"]


def test_refresh_token_is_stored_as_sha256_hash(db, user):
    """The refresh_tokens table holds the SHA-256 of the token, never the token itself."""
    rows = db.get_refresh_tokens(user.id)

    assert len(rows) == 1
    assert rows[0]["token_hash"] == hashlib.sha256(user.refresh_token.encode()).hexdigest()
    assert user.refresh_token not in rows[0]["token_hash"]


def test_refresh_token_expires_in_7_days(db, user):
    """A new refresh token's expires_at is 7 days from now (within a minute)."""
    row = db.get_refresh_token(user.refresh_token)

    expected = datetime.now(UTC) + timedelta(days=7)
    assert abs(row["expires_at"] - expected) < timedelta(minutes=1)
    assert row["revoked_at"] is None


def test_logout_sets_revoked_at(auth_client, db, user):
    """Logout fills in revoked_at on the token's row; the row is kept, not deleted."""
    auth_client.logout(user.access_token, user.refresh_token)

    row = db.get_refresh_token(user.refresh_token)

    assert row["revoked_at"] is not None


def test_failed_register_writes_no_user(auth_client, db):
    """A register request that is rejected (bad password) writes no row."""
    data = {**new_user_data(), "password": "no-digits-here"}
    auth_client.register(data)

    assert db.get_user_by_email(data["email"]) is None


@pytest.mark.parametrize(
    "email, role",
    [("Upper@example.com", "customer"), ("lower@example.com", "superuser")],
    ids=["email-not-lowercase", "unknown-role"],
)
def test_database_rejects_bad_user_rows(db, email, role):
    """The users table's CHECK constraints reject an uppercase email and an unknown role."""
    email = email.replace("@", f"-{uuid.uuid4().hex[:8]}@")

    with pytest.raises(psycopg.errors.CheckViolation):
        db.query_one(
            "INSERT INTO users (email, password_hash, full_name, role) "
            "VALUES (%s, 'x', 'x', %s) RETURNING id",
            (email, role),
        )
