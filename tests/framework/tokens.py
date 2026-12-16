"""Builds access tokens for the JWT security tests: good ones, and bad ones that are each
wrong in exactly one way.

A JWT has three parts, separated by dots: header.payload.signature

- header: the signing algorithm, for example {"alg": "HS256", "typ": "JWT"}
- payload: the claims. Ledgerly uses {"sub": user id, "iat": made at, "exp": expires at},
  with times as Unix seconds.
- signature: HMAC-SHA256 of "header.payload", made with the API's JWT_SECRET.

The header and payload are base64url-encoded JSON, not encrypted: anyone can read and
change them. Only the signature proves that the API made the token.

The tests first check that the API accepts good_token. If it refused even that one, every
"bad token gets 401" test would pass for the wrong reason.
"""

import base64
import json
import time

import jwt

from framework import config


def claims(user_id, expires_in=300):
    """The claims of a normal access token, valid for expires_in seconds.

    iat is one minute in the past, so a small clock difference between this machine and
    the API cannot make the token look like it comes from the future.
    """
    now = int(time.time())
    return {"sub": str(user_id), "iat": now - 60, "exp": now + expires_in}


def sign(token_claims, key=config.JWT_SECRET, algorithm="HS256"):
    """Sign claims the way the API does, or with another key or algorithm."""
    return jwt.encode(token_claims, key, algorithm=algorithm)


def good_token(user_id):
    """A token the API must accept: right claims, right key, HS256."""
    return sign(claims(user_id))


def expired_token(user_id, seconds_ago=30):
    """Correctly signed, but it expired seconds_ago seconds ago.

    30 seconds, not 1: a small clock difference between this machine and the API must not
    decide the result.
    """
    token_claims = claims(user_id)
    token_claims["exp"] = int(time.time()) - seconds_ago
    return sign(token_claims)


def with_payload_changed(token, **changes):
    """Change claims in a real token, but keep its header and signature.

    This is what an attacker can do without the key. The old signature no longer matches
    the new payload, so the API must refuse the token.
    """
    header, payload, signature = token.split(".")
    token_claims = json.loads(base64url_decode(payload))
    token_claims.update(changes)
    return f"{header}.{base64url_encode(token_claims)}.{signature}"


def unsigned_token(user_id, alg="none"):
    """A token with {"alg": "none"} in the header and no signature (nothing after the last dot).

    "none" is a real JWT algorithm meaning "not signed". Some JWT libraries used to accept
    it, which let anyone make a token for any user.
    """
    header = {"alg": alg, "typ": "JWT"}
    return f"{base64url_encode(header)}.{base64url_encode(claims(user_id))}."


def base64url_encode(data):
    """A dict as JWT text: JSON, base64url-encoded, without the "=" padding at the end."""
    raw = json.dumps(data).encode()
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def base64url_decode(part):
    """One part of a JWT back to JSON text. JWTs drop the "=" padding, so add it back first."""
    padding = "=" * (-len(part) % 4)
    return base64.urlsafe_b64decode(part + padding).decode()
