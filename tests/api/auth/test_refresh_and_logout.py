import pytest

from framework.assertions import assert_error
from framework.schemas.auth import RefreshResponse

pytestmark = pytest.mark.api


# --- Refresh ---


def test_refresh_returns_a_working_access_token(auth_client, user):
    """A valid refresh token returns 200 and a new access token that works on /users/me."""
    response = auth_client.refresh(user.refresh_token)

    assert response.status_code == 200
    body = RefreshResponse.model_validate(response.json())
    assert body.expires_in == 15 * 60
    me = auth_client.me(body.access_token)
    assert me.status_code == 200
    assert me.json()["id"] == user.id


def test_refresh_token_can_be_used_more_than_once(auth_client, user):
    """A refresh token is not used up: it works again until it expires or is revoked."""
    auth_client.refresh(user.refresh_token)

    response = auth_client.refresh(user.refresh_token)

    assert response.status_code == 200


def test_refresh_with_unknown_token_returns_401(auth_client):
    """A refresh token the API never issued returns 401 UNAUTHORIZED."""
    response = auth_client.refresh("this-token-was-never-issued")

    assert_error(response, 401, "UNAUTHORIZED")


def test_refresh_with_access_token_returns_401(auth_client, user):
    """An access token cannot be used as a refresh token."""
    response = auth_client.refresh(user.access_token)

    assert_error(response, 401, "UNAUTHORIZED")


def test_refresh_with_expired_token_returns_401(auth_client, db, user):
    """A refresh token past its expiry time returns 401."""
    db.force_refresh_token_expired(user.refresh_token)

    response = auth_client.refresh(user.refresh_token)

    assert_error(response, 401, "UNAUTHORIZED")


def test_refresh_rejects_missing_token_field(auth_client):
    """A refresh request without refresh_token returns 400."""
    response = auth_client.post("/auth/refresh", json={})

    assert_error(response, 400, "VALIDATION_ERROR")


# --- Logout ---


def test_logout_returns_204_with_empty_body(auth_client, user):
    """Logout returns 204 No Content and no body."""
    response = auth_client.logout(user.access_token, user.refresh_token)

    assert response.status_code == 204
    assert response.content == b""


def test_refresh_token_fails_after_logout(auth_client, user):
    """After logout, the refresh token returns 401."""
    auth_client.logout(user.access_token, user.refresh_token)

    response = auth_client.refresh(user.refresh_token)

    assert_error(response, 401, "UNAUTHORIZED")


def test_logout_revokes_only_the_given_refresh_token(auth_client, user):
    """Logging out one session (refresh token) leaves the user's other sessions working."""
    second_session = auth_client.login(user.email, user.password).json()["refresh_token"]

    auth_client.logout(user.access_token, user.refresh_token)

    assert auth_client.refresh(second_session).status_code == 200


def test_access_token_still_works_after_logout(auth_client, user):
    """Access tokens are not stored, so they keep working until they expire (max 15 minutes)."""
    auth_client.logout(user.access_token, user.refresh_token)

    response = auth_client.me(user.access_token)

    assert response.status_code == 200


def test_logout_twice_returns_204_both_times(auth_client, user):
    """Logging out with a refresh token that is already revoked still returns 204."""
    auth_client.logout(user.access_token, user.refresh_token)

    response = auth_client.logout(user.access_token, user.refresh_token)

    assert response.status_code == 204


def test_logout_without_access_token_returns_401(auth_client, user):
    """Logout needs an access token; without one it returns 401 and the token stays valid."""
    response = auth_client.post("/auth/logout", json={"refresh_token": user.refresh_token})

    assert_error(response, 401, "UNAUTHORIZED")
    assert auth_client.refresh(user.refresh_token).status_code == 200


@pytest.mark.authz
def test_user_cannot_log_out_another_users_session(auth_client, user, other_user):
    """Sending another user's refresh token to logout does not revoke it."""
    auth_client.logout(user.access_token, other_user.refresh_token)

    assert auth_client.refresh(other_user.refresh_token).status_code == 200
