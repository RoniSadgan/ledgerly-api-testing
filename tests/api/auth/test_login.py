import uuid

import jwt
import pytest

from framework.assertions import assert_error
from framework.factories import new_user_data
from framework.schemas.auth import LoginResponse

pytestmark = pytest.mark.api


def test_login_returns_access_and_refresh_token(auth_client, user):
    """A correct email and password return 200 with both tokens and token_type bearer."""
    response = auth_client.login(user.email, user.password)

    assert response.status_code == 200
    body = LoginResponse.model_validate(response.json())
    assert body.expires_in == 15 * 60
    assert body.access_token != body.refresh_token


def test_access_token_is_for_this_user_and_lasts_15_minutes(auth_client, user):
    """The access token's sub is the user's id and it expires 15 minutes after it was made."""
    token = auth_client.login(user.email, user.password).json()["access_token"]

    # The tests do not know the signing key here; they only read what is inside the token.
    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["sub"] == user.id
    assert claims["exp"] - claims["iat"] == 15 * 60


def test_login_email_is_not_case_sensitive(auth_client, user):
    """Logging in with the email in capital letters works."""
    response = auth_client.login(user.email.upper(), user.password)

    assert response.status_code == 200


def test_login_with_wrong_password_returns_401(auth_client, user):
    """A wrong password returns 401 UNAUTHORIZED."""
    response = auth_client.login(user.email, user.password + "x")

    assert_error(response, 401, "UNAUTHORIZED")


def test_login_password_is_case_sensitive(auth_client, user):
    """The password with its letter case changed returns 401."""
    response = auth_client.login(user.email, user.password.swapcase())

    assert_error(response, 401, "UNAUTHORIZED")


def test_login_with_unknown_email_returns_401(auth_client):
    """An email that was never registered returns 401 UNAUTHORIZED."""
    response = auth_client.login(f"nobody-{uuid.uuid4().hex}@example.com", "Passw0rd-1")

    assert_error(response, 401, "UNAUTHORIZED")


def test_long_password_must_match_after_72_characters(auth_client):
    """Two 100-character passwords that differ only at the end are different passwords.

    bcrypt alone reads only the first 72 bytes; this checks the API does not have that weakness.
    """
    data = new_user_data()
    data["password"] = "a1" * 49 + "XY"
    auth_client.register(data)

    response = auth_client.login(data["email"], "a1" * 49 + "XZ")

    assert_error(response, 401, "UNAUTHORIZED")


def test_each_login_gives_a_new_refresh_token(auth_client, user):
    """Two logins of the same user return two different refresh tokens."""
    first = auth_client.login(user.email, user.password).json()["refresh_token"]
    second = auth_client.login(user.email, user.password).json()["refresh_token"]

    assert first != second


def test_admin_can_log_in(auth_client, admin):
    """The admin user created at startup can log in, and /users/me shows role admin."""
    response = auth_client.me(admin.access_token)

    assert response.status_code == 200
    assert response.json()["role"] == "admin"


@pytest.mark.parametrize(
    "body",
    [{"password": "Passw0rd-1"}, {"email": "a@example.com"}, {}],
    ids=["no-email", "no-password", "empty-body"],
)
def test_login_rejects_missing_fields(auth_client, body):
    """A login request without email or password returns 400."""
    response = auth_client.post("/auth/login", json=body)

    assert_error(response, 400, "VALIDATION_ERROR")
