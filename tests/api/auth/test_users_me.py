import pytest

from framework.assertions import assert_error
from framework.schemas.auth import UserProfile

pytestmark = pytest.mark.api


def test_me_returns_own_profile(auth_client, user):
    """GET /users/me returns the caller's id, email, name and role, and nothing else."""
    response = auth_client.me(user.access_token)

    assert response.status_code == 200
    # UserProfile allows no extra fields, so a leaked password_hash would fail here.
    profile = UserProfile.model_validate(response.json())
    assert str(profile.id) == user.id
    assert profile.email == user.email
    assert profile.full_name == user.full_name
    assert profile.role == "customer"


def test_me_without_token_returns_401(auth_client):
    """GET /users/me without an Authorization header returns 401 UNAUTHORIZED."""
    response = auth_client.get("/users/me")

    assert_error(response, 401, "UNAUTHORIZED")


@pytest.mark.parametrize(
    "header",
    ["Bearer", "Basic dXNlcjpwYXNz", "Bearer not-a-jwt", "Token abc.def.ghi"],
    ids=["no-token", "basic-auth", "not-a-jwt", "wrong-scheme"],
)
def test_me_with_bad_authorization_header_returns_401(auth_client, header):
    """A malformed Authorization header returns 401, not a 500 or a 403."""
    response = auth_client.get("/users/me", headers={"Authorization": header})

    assert_error(response, 401, "UNAUTHORIZED")


def test_me_with_refresh_token_returns_401(auth_client, user):
    """A refresh token cannot be used as an access token."""
    response = auth_client.me(user.refresh_token)

    assert_error(response, 401, "UNAUTHORIZED")
