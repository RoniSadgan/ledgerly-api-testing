"""Register, login, refresh, logout, and GET /users/me."""

import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app import auth, bugs, rate_limit
from app.db import DbText, get_connection
from app.errors import ApiError, error_docs

router = APIRouter()

# Something@something.something, with no spaces and only one @.
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


# --- Request bodies. extra="forbid": an unknown field (such as "role") gives 400. ---


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: DbText = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)
    full_name: DbText = Field(min_length=1, max_length=100)
    # PLANTED BUG B07: the body accepts a "role" field (mass assignment).
    if bugs.B07_REGISTER_ACCEPTS_ROLE:
        role: Literal["customer", "admin"] = "customer"


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: DbText
    password: str


class RefreshTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: str


# --- Response bodies. Only these fields are sent back (never the password hash). ---


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: Literal["customer", "admin"]
    created_at: datetime


class LoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"]
    expires_in: int


class RefreshResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"]
    expires_in: int


# --- Routes ---


@router.post(
    "/auth/register",
    status_code=201,
    response_model=UserResponse,
    responses=error_docs(400, 409),
)
def register(body: RegisterRequest):
    """Create a new customer. Emails are unique, without caring about letter case."""
    email = body.email.lower()
    # fullmatch: the whole text must match (a plain match would allow extra text at the end).
    # PLANTED BUG B06: the email format is not checked.
    if bugs.B06_EMAIL_FORMAT_NOT_CHECKED:
        email_is_valid = True
    else:
        email_is_valid = EMAIL_PATTERN.fullmatch(email) is not None
    if not email_is_valid:
        raise ApiError(400, "VALIDATION_ERROR", "Invalid request: email: not a valid email.")

    has_letter = any(char.isalpha() for char in body.password)
    has_digit = any(char.isdigit() for char in body.password)
    if not (has_letter and has_digit):
        raise ApiError(
            400,
            "VALIDATION_ERROR",
            "Invalid request: password: must contain at least one letter and one digit.",
        )

    # PLANTED BUG B07: the role comes from the request body, so anyone can sign up as admin.
    if bugs.B07_REGISTER_ACCEPTS_ROLE:
        role = body.role
    else:
        role = "customer"

    password_hash = auth.hash_password(body.password)
    with get_connection() as conn:
        # ON CONFLICT DO NOTHING: if the email is taken, no row is returned.
        # This is safe even if two requests register the same email at the same time.
        user = conn.execute(
            """
            INSERT INTO users (email, password_hash, full_name, role)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (email) DO NOTHING
            RETURNING id, email, full_name, role, created_at
            """,
            (email, password_hash, body.full_name, role),
        ).fetchone()
    if user is None:
        raise ApiError(409, "EMAIL_TAKEN", "An account with this email already exists.")
    return user


@router.post("/auth/login", response_model=LoginResponse, responses=error_docs(400, 401, 429))
def login(body: LoginRequest):
    """Check the email and password, and return an access token and a refresh token."""
    email = body.email.lower()
    # First the rate limit, before the password is checked: when the limit is reached,
    # even the right password gets 429, so guessing on gives an attacker no answers.
    # It counts unknown emails too, so a 429 does not tell which emails are registered.
    seconds_to_wait = rate_limit.count_login_attempt(email)
    if seconds_to_wait:
        raise ApiError(
            429,
            "RATE_LIMITED",
            "Too many login attempts for this email. Try again later.",
            headers={"Retry-After": str(seconds_to_wait)},
        )

    with get_connection() as conn:
        user = conn.execute(
            "SELECT id, password_hash FROM users WHERE email = %s", (email,)
        ).fetchone()
        # The same error for an unknown email and a wrong password,
        # so the response does not tell which emails are registered.
        if user is None or not auth.verify_password(body.password, user["password_hash"]):
            raise ApiError(401, "UNAUTHORIZED", "Invalid email or password.")

        refresh_token = auth.new_refresh_token()
        expires_at = datetime.now(UTC) + timedelta(days=auth.REFRESH_TOKEN_DAYS)
        conn.execute(
            "INSERT INTO refresh_tokens (user_id, token_hash, expires_at) VALUES (%s, %s, %s)",
            (user["id"], auth.hash_refresh_token(refresh_token), expires_at),
        )
    return {
        "access_token": auth.create_access_token(user["id"]),
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": auth.ACCESS_TOKEN_MINUTES * 60,
    }


@router.post("/auth/refresh", response_model=RefreshResponse, responses=error_docs(400, 401))
def refresh(body: RefreshTokenRequest):
    """Return a new access token for a refresh token that is not expired or revoked."""
    # PLANTED BUG B08: the query forgets "revoked_at IS NULL", so logout does not stop the token.
    if bugs.B08_REFRESH_WORKS_AFTER_LOGOUT:
        sql = "SELECT user_id FROM refresh_tokens WHERE token_hash = %s AND expires_at > now()"
    else:
        sql = """
            SELECT user_id FROM refresh_tokens
            WHERE token_hash = %s AND revoked_at IS NULL AND expires_at > now()
        """
    with get_connection() as conn:
        row = conn.execute(sql, (auth.hash_refresh_token(body.refresh_token),)).fetchone()
    if row is None:
        raise ApiError(401, "UNAUTHORIZED", "The refresh token is not valid.")
    return {
        "access_token": auth.create_access_token(row["user_id"]),
        "token_type": "bearer",
        "expires_in": auth.ACCESS_TOKEN_MINUTES * 60,
    }


@router.post("/auth/logout", status_code=204, responses=error_docs(400, 401))
def logout(body: RefreshTokenRequest, user: Annotated[dict, Depends(auth.get_current_user)]):
    """Revoke the caller's refresh token. Returns 204 even if there was nothing to revoke.

    Only the caller's own token is revoked: user_id is part of the WHERE.
    """
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE refresh_tokens SET revoked_at = now()
            WHERE token_hash = %s AND user_id = %s AND revoked_at IS NULL
            """,
            (auth.hash_refresh_token(body.refresh_token), user["id"]),
        )


@router.get("/users/me", response_model=UserResponse, responses=error_docs(401))
def me(user: Annotated[dict, Depends(auth.get_current_user)]):
    """Return the caller's own profile."""
    return user
