import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app import auth, config
from app.errors import ApiError

pytestmark = pytest.mark.unit


def test_password_hash_is_bcrypt_and_not_the_password():
    """hash_password returns a bcrypt hash, not the password itself."""
    password_hash = auth.hash_password("Secret123")

    assert password_hash.startswith("$2b$")
    assert "Secret123" not in password_hash


def test_same_password_gets_a_different_hash_each_time():
    """Two hashes of the same password differ, because each uses a new salt."""
    assert auth.hash_password("Secret123") != auth.hash_password("Secret123")


def test_verify_password_accepts_right_and_rejects_wrong_password():
    """verify_password is True for the right password and False for a wrong one."""
    password_hash = auth.hash_password("Secret123")

    assert auth.verify_password("Secret123", password_hash)
    assert not auth.verify_password("Secret124", password_hash)


def test_long_passwords_that_differ_after_72_bytes_do_not_match():
    """Characters after the 72nd byte still count (plain bcrypt would ignore them)."""
    start = "a1" * 36  # 72 characters
    password_hash = auth.hash_password(start + "X")

    assert not auth.verify_password(start + "Y", password_hash)


def test_access_token_holds_user_id_and_expires_in_15_minutes():
    """A new access token gives back the same user id and expires 15 minutes after it is made."""
    user_id = uuid.uuid4()
    token = auth.create_access_token(user_id)

    claims = jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"])
    assert auth.read_access_token(token) == user_id
    assert claims["exp"] - claims["iat"] == 15 * 60


def make_token(claims, secret=config.JWT_SECRET):
    return jwt.encode(claims, secret, algorithm="HS256")


def in_minutes(minutes):
    return datetime.now(UTC) + timedelta(minutes=minutes)


@pytest.mark.parametrize(
    "token",
    [
        make_token({"sub": str(uuid.uuid4()), "exp": in_minutes(-1)}),
        make_token({"sub": str(uuid.uuid4()), "exp": in_minutes(5)}, secret="x" * 40),
        make_token({"sub": str(uuid.uuid4())}),
        make_token({"exp": in_minutes(5)}),
        make_token({"sub": "not-a-uuid", "exp": in_minutes(5)}),
        jwt.encode({"sub": str(uuid.uuid4()), "exp": in_minutes(5)}, None, algorithm="none"),
        "not-a-jwt",
    ],
    ids=["expired", "wrong-secret", "no-exp", "no-sub", "sub-not-uuid", "alg-none", "garbage"],
)
def test_read_access_token_rejects_bad_tokens(token):
    """read_access_token raises 401 UNAUTHORIZED for every kind of bad token."""
    with pytest.raises(ApiError) as error:
        auth.read_access_token(token)

    assert error.value.status == 401
    assert error.value.code == "UNAUTHORIZED"


def test_refresh_token_hash_is_sha256_hex():
    """hash_refresh_token returns the SHA-256 hex digest, and new tokens are all different."""
    token = auth.new_refresh_token()

    assert len(auth.hash_refresh_token(token)) == 64
    assert auth.hash_refresh_token(token) == auth.hash_refresh_token(token)
    assert auth.new_refresh_token() != token
