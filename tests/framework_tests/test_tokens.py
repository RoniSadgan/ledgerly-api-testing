"""Self-tests for the token builders in framework/tokens.py.

They need no API: they decode the tokens with PyJWT and check that each builder makes
the token it promises. Otherwise a JWT security test could pass because the builder is
broken, not because the API refused the attack.
"""

import time
import uuid

import jwt
import pytest

from framework import config, tokens

USER_ID = str(uuid.uuid4())


def read(token):
    """Check the signature with the API's key and HS256, like the API does; return the claims."""
    return jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"])


def test_good_token_is_valid_for_the_user():
    """good_token is signed with the API's key and holds the user id and a future exp."""
    token_claims = read(tokens.good_token(USER_ID))

    assert token_claims["sub"] == USER_ID
    assert token_claims["exp"] > time.time()


def test_expired_token_has_a_good_signature_but_a_past_exp():
    """expired_token fails only because of exp: the signature itself is right."""
    token = tokens.expired_token(USER_ID)

    with pytest.raises(jwt.ExpiredSignatureError):
        read(token)
    token_claims = jwt.decode(
        token, config.JWT_SECRET, algorithms=["HS256"], options={"verify_exp": False}
    )
    assert token_claims["exp"] < time.time()


def test_with_payload_changed_keeps_header_and_signature():
    """Only the payload part changes; the header and the old signature stay the same."""
    original = tokens.good_token(USER_ID)
    other_id = str(uuid.uuid4())

    changed = tokens.with_payload_changed(original, sub=other_id)

    assert changed.split(".")[0] == original.split(".")[0]
    assert changed.split(".")[2] == original.split(".")[2]
    assert jwt.decode(changed, options={"verify_signature": False})["sub"] == other_id
    with pytest.raises(jwt.InvalidSignatureError):
        read(changed)


def test_unsigned_token_has_alg_none_and_no_signature():
    """unsigned_token has the given alg in the header and nothing after the last dot."""
    token = tokens.unsigned_token(USER_ID, alg="None")

    assert jwt.get_unverified_header(token)["alg"] == "None"
    assert token.endswith(".")
    assert jwt.decode(token, options={"verify_signature": False})["sub"] == USER_ID
