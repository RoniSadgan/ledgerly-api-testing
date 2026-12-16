"""Expected bodies of the auth and /users/me responses."""

import uuid
from datetime import datetime
from typing import Literal

from framework.schemas.base import StrictModel


class UserProfile(StrictModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: Literal["customer", "admin"]
    created_at: datetime


class LoginResponse(StrictModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"]
    expires_in: int


class RefreshResponse(StrictModel):
    access_token: str
    token_type: Literal["bearer"]
    expires_in: int
