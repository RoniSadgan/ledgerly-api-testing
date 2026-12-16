"""Forged and broken access tokens. Every one must get 401 UNAUTHORIZED.

The tokens are built in framework/tokens.py, each wrong in exactly one way. GET /users/me
is the endpoint used to try them: it needs any valid token and shows whose token it is.
"""

import uuid

import pytest

from framework import tokens
from framework.assertions import assert_error

pytestmark = pytest.mark.security


def test_good_token_built_by_the_tests_is_accepted(auth_client, user):
    """Control: a token built by the tests with the right key works, and is for that user.

    This proves the builder makes real tokens, so the 401s below come from the one thing
    each test changes.
    """
    response = auth_client.me(tokens.good_token(user.id))

    assert response.status_code == 200
    assert response.json()["id"] == user.id


def test_expired_token_returns_401(auth_client, user):
    """A correctly signed token whose exp is in the past returns 401."""
    response = auth_client.me(tokens.expired_token(user.id))

    assert_error(response, 401, "UNAUTHORIZED")


def test_token_signed_with_another_key_returns_401(auth_client, user):
    """A token signed with a key that is not the API's returns 401."""
    token = tokens.sign(tokens.claims(user.id), key="an-attackers-own-key-that-is-32-chars")

    response = auth_client.me(token)

    assert_error(response, 401, "UNAUTHORIZED")


@pytest.mark.parametrize("alg", ["none", "None", "NONE"])
def test_unsigned_alg_none_token_returns_401(auth_client, user, alg):
    """A token with alg "none" and no signature returns 401, in any letter case.

    Some old JWT libraries refused only the exact text "none", so "None" got through.
    """
    response = auth_client.me(tokens.unsigned_token(user.id, alg=alg))

    assert_error(response, 401, "UNAUTHORIZED")


# PyJWT warns that the key is short for HS512. That does not matter here: the API must
# refuse the token whatever the key length.
@pytest.mark.filterwarnings("ignore:The HMAC key")
def test_token_signed_with_another_algorithm_returns_401(auth_client, user):
    """A token signed with the right key but HS512 returns 401: the API accepts only HS256."""
    token = tokens.sign(tokens.claims(user.id), algorithm="HS512")

    response = auth_client.me(token)

    assert_error(response, 401, "UNAUTHORIZED")


def test_token_with_its_signature_removed_returns_401(auth_client, user):
    """A real token with the signature part cut off ("header.payload.") returns 401."""
    header, payload, _signature = user.access_token.split(".")

    response = auth_client.me(f"{header}.{payload}.")

    assert_error(response, 401, "UNAUTHORIZED")


def test_token_edited_to_another_user_returns_401(auth_client, admin, user):
    """A customer's real token with sub changed to the admin's id returns 401.

    This is the attack "edit the token to become someone else": the old signature no
    longer matches.
    """
    token = tokens.with_payload_changed(user.access_token, sub=admin.id)

    response = auth_client.me(token)

    assert_error(response, 401, "UNAUTHORIZED")


def test_token_with_a_role_claim_added_returns_401(auth_client, user):
    """A customer's real token with "role": "admin" added to the payload returns 401."""
    token = tokens.with_payload_changed(user.access_token, role="admin")

    response = auth_client.me(token)

    assert_error(response, 401, "UNAUTHORIZED")


@pytest.mark.authz
def test_role_claim_in_a_signed_token_is_ignored(admin_client, user):
    """Even a correctly signed token with "role": "admin" gets 403 on an admin endpoint.

    The API reads the role from the database, not from the token. So a token can only say
    who the caller is, never what they may do.
    """
    token_claims = tokens.claims(user.id)
    token_claims["role"] = "admin"

    response = admin_client.users(tokens.sign(token_claims))

    assert_error(response, 403, "FORBIDDEN")


@pytest.mark.parametrize("claim", ["sub", "exp"])
def test_token_without_a_required_claim_returns_401(auth_client, user, claim):
    """A signed token without sub (whose token?) or exp (it would never expire) returns 401."""
    token_claims = tokens.claims(user.id)
    del token_claims[claim]

    response = auth_client.me(tokens.sign(token_claims))

    assert_error(response, 401, "UNAUTHORIZED")


@pytest.mark.parametrize(
    "sub",
    [str(uuid.uuid4()), "not-a-uuid", "' OR '1'='1"],
    ids=["unknown-user", "not-a-uuid", "sql-injection"],
)
def test_signed_token_for_a_user_that_does_not_exist_returns_401(auth_client, sub):
    """A signed token whose sub is not a registered user's id returns 401, not 404 or 500."""
    token_claims = tokens.claims(sub)

    response = auth_client.me(tokens.sign(token_claims))

    assert_error(response, 401, "UNAUTHORIZED")
