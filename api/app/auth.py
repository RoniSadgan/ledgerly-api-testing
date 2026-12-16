"""Password hashing, access tokens, refresh tokens, and "who is calling".

- Access token: a JWT signed with JWT_SECRET, valid for 15 minutes. It holds the user id.
  The API does not store it; it checks the signature and the expiry time.
- Refresh token: a long random string, valid for 7 days. Only its SHA-256 hash is stored
  in the refresh_tokens table, so it can be revoked (logout).
"""

import base64
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import bugs, config
from app.db import get_connection
from app.errors import ApiError

ACCESS_TOKEN_MINUTES = 15
REFRESH_TOKEN_DAYS = 7
JWT_ALGORITHM = "HS256"


# --- Passwords ---


def _sha256_for_bcrypt(password):
    # bcrypt only reads the first 72 bytes of a password. SHA-256 first turns any password
    # into 44 characters, so every character of a long password counts.
    # base64 because the raw digest can contain zero bytes, which bcrypt does not accept.
    return base64.b64encode(hashlib.sha256(password.encode()).digest())


def hash_password(password):
    """Return a bcrypt hash of the password. Each call uses a new random salt."""
    return bcrypt.hashpw(_sha256_for_bcrypt(password), bcrypt.gensalt()).decode()


def verify_password(password, password_hash):
    """Return True if the password matches the stored hash."""
    return bcrypt.checkpw(_sha256_for_bcrypt(password), password_hash.encode())


# --- Access tokens (JWT) ---


def create_access_token(user_id):
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_MINUTES),
    }
    return jwt.encode(claims, config.JWT_SECRET, algorithm=JWT_ALGORITHM)


def read_access_token(token):
    """Return the user id from a valid access token. Raise a 401 ApiError if it is not valid.

    Not valid means: bad signature, expired, a different algorithm (such as "none"),
    a missing claim, or a user id that is not a UUID.
    """
    # PLANTED BUG B09: the expiry time is not checked, so expired tokens still work.
    if bugs.B09_EXPIRED_TOKEN_ACCEPTED:
        options = {"require": ["sub", "exp"], "verify_exp": False}
    else:
        options = {"require": ["sub", "exp"]}
    try:
        claims = jwt.decode(token, config.JWT_SECRET, algorithms=[JWT_ALGORITHM], options=options)
        return uuid.UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise ApiError(401, "UNAUTHORIZED", "A valid access token is required.") from None


# --- Refresh tokens ---


def new_refresh_token():
    return secrets.token_urlsafe(32)


def hash_refresh_token(token):
    """The refresh_tokens table stores this hash, never the token itself."""
    return hashlib.sha256(token.encode()).hexdigest()


# --- Who is calling ---

# Reads the "Authorization: Bearer <token>" header. auto_error=False: we build the 401 ourselves,
# in the standard error format.
bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    """Return the calling user (a dict) from the access token. Raise 401 if there is none.

    Use it in a route as a parameter: user: Annotated[dict, Depends(get_current_user)]
    """
    if credentials is None:
        raise ApiError(401, "UNAUTHORIZED", "A valid access token is required.")
    user_id = read_access_token(credentials.credentials)
    with get_connection() as conn:
        user = conn.execute(
            "SELECT id, email, full_name, role, created_at FROM users WHERE id = %s",
            (user_id,),
        ).fetchone()
    if user is None:
        raise ApiError(401, "UNAUTHORIZED", "A valid access token is required.")
    return user


def require_customer(user: Annotated[dict, Depends(get_current_user)]):
    """Like get_current_user, but only customers may call the route (403 for admins)."""
    if user["role"] != "customer":
        raise ApiError(403, "FORBIDDEN", "This action is only for customers.")
    return user


def require_admin(user: Annotated[dict, Depends(get_current_user)]):
    """Like get_current_user, but only admins may call the route (403 for customers)."""
    if user["role"] != "admin":
        raise ApiError(403, "FORBIDDEN", "This action is only for admins.")
    return user


# --- The admin user ---


def create_admin_user():
    """Create the admin user from ADMIN_EMAIL and ADMIN_PASSWORD, if it does not exist yet."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO users (email, password_hash, full_name, role)
            VALUES (%s, %s, 'Admin', 'admin')
            ON CONFLICT (email) DO NOTHING
            """,
            (config.ADMIN_EMAIL.lower(), hash_password(config.ADMIN_PASSWORD)),
        )
